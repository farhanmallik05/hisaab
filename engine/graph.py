from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from engine.decide import (
    build_farmer_name,
    build_variety_names,
    get_settle_date,
    handle_explain,
    post_decide,
    pre_check,
)
from engine.match import match_farmer, match_variety
from engine.messages import extract_settlement_number_sets, format_lines_block, render_message
from engine.money import fmt_inr
from engine.rates import RateSheet, load_rate_sheet
from engine.rules import RulesConfig, compute_settlement, load_open_advances, load_rules
from engine.schemas import (
    CaseOutput,
    Check,
    Decision,
    Match,
    Message,
    Settlement,
    SlipFields,
    Status,
    VoiceFacts,
)
from engine.sie import ocr_image
from engine.slip import parse_slip_markdown, validate_slip
from engine.voice import extract_voice_facts


class GraphState(TypedDict, total=False):
    case_id: str
    sender_phone: str
    slip_image_url: str | None
    slip_bytes: bytes | None
    slip_ext: str | None
    voice_bytes: bytes | None
    voice_ext: str | None
    text: str | None
    settle_date: date
    rules: RulesConfig
    store: Any
    rate_sheet: RateSheet | None
    voice: VoiceFacts
    slip: SlipFields | None
    checks: list[Check]
    farmer: Match
    variety: Match
    route: str
    decision: Decision
    settlement: Settlement | None
    msg_params: dict[str, Any]
    status: Status
    messages: list[Message]
    events: list[tuple[str, str, dict[str, Any]]]


def _perceive_node(state: GraphState) -> GraphState:
    slip_bytes = state.get("slip_bytes")
    slip_ext = state.get("slip_ext") or "jpeg"
    voice_bytes = state.get("voice_bytes")
    voice_ext = state.get("voice_ext") or "ogg"
    text = state.get("text")
    rules = state["rules"]

    def _run_voice() -> VoiceFacts:
        return extract_voice_facts(audio_bytes=voice_bytes, audio_fmt=voice_ext, text=text)

    def _run_slip() -> tuple[SlipFields | None, list[Check]]:
        if not slip_bytes:
            return None, []
        md = ocr_image(slip_bytes, fmt=slip_ext)
        parsed = parse_slip_markdown(md)
        chks = validate_slip(parsed, arithmetic_tol_kg=rules.slip_arithmetic_kg)
        return parsed, chks

    def _run_rates() -> RateSheet | None:
        return load_rate_sheet()

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_voice = pool.submit(_run_voice)
        f_slip = pool.submit(_run_slip)
        f_rates = pool.submit(_run_rates)

        voice = f_voice.result()
        slip, checks = f_slip.result()
        rate_sheet = f_rates.result()

    events = list(state.get("events", []))
    events.append(
        (
            "perceive",
            "PERCEPTION_DONE",
            {
                "intent": voice.intent,
                "lang": voice.detected_lang,
                "has_slip": slip is not None,
                "checks_ok": all(c.ok for c in checks) if checks else False,
            },
        )
    )
    return {
        "voice": voice,
        "slip": slip,
        "checks": checks,
        "rate_sheet": rate_sheet,
        "events": events,
    }


def _match_node(state: GraphState) -> GraphState:
    voice = state["voice"]
    slip = state.get("slip")
    farmer = match_farmer(state["sender_phone"], voice.farmer_mention)
    variety = match_variety(slip.commodity_text if slip else None, voice.variety_mention)

    events = list(state.get("events", []))
    events.append(
        (
            "match",
            "MATCH_DONE",
            {
                "farmer_outcome": farmer.outcome,
                "farmer_id": farmer.chosen_id,
                "variety_outcome": variety.outcome,
                "variety_id": variety.chosen_id,
            },
        )
    )
    return {"farmer": farmer, "variety": variety, "events": events}


def _pre_check_node(state: GraphState) -> GraphState:
    route, decision, checks, msg_params = pre_check(
        voice=state["voice"],
        slip=state.get("slip"),
        checks=state.get("checks", []),
        farmer=state["farmer"],
        variety=state["variety"],
        rate_sheet=state.get("rate_sheet"),
        rules=state["rules"],
        settle_date=state["settle_date"],
    )
    status = Status.NEW
    if route == "compose":
        status = Status.NEEDS_INFO if decision.action == "ASK" else Status.HELD

    events = list(state.get("events", []))
    events.append(
        (
            "pre_check",
            "PRE_CHECK_DONE",
            {"route": route, "action": decision.action, "message_kind": decision.message_kind, "reasons": decision.reasons},
        )
    )
    return {
        "route": route,
        "decision": decision,
        "checks": checks,
        "msg_params": msg_params,
        "status": status,
        "events": events,
    }


def _compute_node(state: GraphState) -> GraphState:
    slip = state["slip"]
    farmer = state["farmer"]
    variety = state["variety"]
    rate_sheet = state["rate_sheet"]
    assert slip is not None and farmer.chosen_id and variety.chosen_id and rate_sheet is not None

    rate_row = rate_sheet.rows[variety.chosen_id]
    advances = load_open_advances(farmer.chosen_id)
    settlement = compute_settlement(
        rate_row_id=rate_row.code,
        rate_per_qtl=rate_row.rate_per_qtl,
        net_kg=slip.net_kg or 0,
        moisture_pct=slip.moisture_pct or Decimal("0"),
        settle_date=state["settle_date"],
        open_advances=advances,
        rules=state["rules"],
    )

    events = list(state.get("events", []))
    events.append(
        (
            "compute",
            "SETTLEMENT_COMPUTED",
            {"gross": str(settlement.gross_value), "net_payable": str(settlement.net_payable)},
        )
    )
    return {"settlement": settlement, "events": events}


def _post_decide_node(state: GraphState) -> GraphState:
    settlement = state["settlement"]
    slip = state["slip"]
    farmer = state["farmer"]
    assert settlement is not None and slip is not None
    decision = post_decide(settlement)
    status = Status.HELD if decision.action == "HOLD" else Status.PENDING_APPROVAL

    v_en, v_hi = build_variety_names(settlement.rate_row_id)
    msg_params: dict[str, Any] = {
        "slip_no": slip.slip_no or state["case_id"],
        "slip_date": slip.date.isoformat() if slip.date else state["settle_date"].isoformat(),
        "variety_en": v_en,
        "variety_hi": v_hi,
        "net_qtl": settlement.net_qtl,
        "rate_per_qtl": fmt_inr(settlement.rate_per_qtl),
        "gross_inr": fmt_inr(settlement.gross_value),
        "net_inr": fmt_inr(settlement.net_payable),
    }

    events = list(state.get("events", []))
    events.append(
        (
            "post_decide",
            "POST_DECIDE_DONE",
            {"action": decision.action, "status": status.value, "reasons": decision.reasons},
        )
    )
    return {"decision": decision, "status": status, "msg_params": msg_params, "events": events}


def _explain_node(state: GraphState) -> GraphState:
    status, decision, settlement, msg_params = handle_explain(
        voice=state["voice"],
        farmer=state["farmer"],
        store=state.get("store"),
        rules=state["rules"],
        settle_date=state["settle_date"],
    )
    events = list(state.get("events", []))
    events.append(
        (
            "explain",
            "EXPLAIN_DECIDED",
            {"status": status.value, "message_kind": decision.message_kind, "reasons": decision.reasons},
        )
    )
    return {
        "status": status,
        "decision": decision,
        "settlement": settlement,
        "msg_params": msg_params,
        "events": events,
    }


def _compose_node(state: GraphState) -> GraphState:
    decision = state["decision"]
    voice = state["voice"]
    farmer = state["farmer"]
    settlement = state.get("settlement")
    lang = voice.detected_lang
    kind = decision.message_kind
    params = dict(state.get("msg_params", {}))
    params.setdefault("farmer_name", build_farmer_name(farmer.chosen_id, lang))

    allowed: set[Decimal] | None = None
    required: set[Decimal] | None = None
    requires_approval = decision.action == "DRAFT_SETTLEMENT"
    initial_state = "queued" if requires_approval else "sent"

    if settlement is not None and kind in {"SETTLEMENT", "EXPLAIN", "HOLD_CARRY_FORWARD"}:
        params["lines_block"] = format_lines_block(settlement, lang)
        allowed, required = extract_settlement_number_sets(settlement)
    elif kind == "STATUS_PENDING" and settlement is not None:
        allowed = {settlement.net_payable}
        required = {settlement.net_payable}
    elif kind == "HOLD_MOISTURE" and state.get("slip") and state["slip"].moisture_pct is not None:
        moist = state["slip"].moisture_pct
        cut_max = state["rules"].moisture_cut_max_pct
        allowed = {moist, cut_max}
        required = {moist}
    elif kind == "ASK_WEIGHT":
        c_net = Decimal(str(params.get("computed_net_kg", 0)))
        o_net = Decimal(str(params.get("ocr_net_kg", 0)))
        allowed = {c_net, o_net}
        required = {c_net, o_net}
    elif kind == "ASK_SLIP_MISMATCH":
        c_qtl = Decimal(str(params.get("claimed_qtl", 0)))
        s_qtl = Decimal(str(params.get("slip_qtl", 0)))
        n_kg = Decimal(str(params.get("net_kg", 0)))
        allowed = {c_qtl, s_qtl, n_kg}
        required = {s_qtl}

    messages: list[Message] = []
    status = state["status"]

    if kind == "MUNIM_FLAG":
        flag_msg = render_message(
            kind="MUNIM_FLAG",
            lang=lang,
            params=params,
            requires_approval=False,
            run_guard=False,
            initial_state="sent",
        )
        messages.append(flag_msg)
    else:
        msg = render_message(
            kind=kind,
            lang=lang,
            params=params,
            allowed_numbers=allowed,
            required_numbers=required,
            requires_approval=requires_approval,
            run_guard=True,
            initial_state=initial_state,
        )
        messages.append(msg)
        if msg.state == "blocked":
            status = Status.HELD
            flag_msg = render_message(
                kind="MUNIM_FLAG",
                lang=lang,
                params={
                    "farmer_id": farmer.chosen_id or "UNKNOWN",
                    "slip_no": params.get("slip_no", state["case_id"]),
                    "reason": f"number_check={msg.number_check_ok}, guard={msg.guard.verdict if msg.guard else 'none'}",
                },
                requires_approval=False,
                run_guard=False,
                initial_state="sent",
            )
            messages.append(flag_msg)

    events = list(state.get("events", []))
    events.append(
        (
            "compose",
            "MESSAGES_COMPOSED",
            {
                "count": len(messages),
                "kinds": [m.kind for m in messages],
                "states": [m.state for m in messages],
                "final_status": status.value,
            },
        )
    )
    return {"messages": messages, "status": status, "events": events}


def _route_after_pre_check(state: GraphState) -> str:
    return state["route"]


def build_graph():
    builder = StateGraph(GraphState)
    builder.add_node("perceive", _perceive_node)
    builder.add_node("match", _match_node)
    builder.add_node("pre_check", _pre_check_node)
    builder.add_node("compute", _compute_node)
    builder.add_node("post_decide", _post_decide_node)
    builder.add_node("explain", _explain_node)
    builder.add_node("compose", _compose_node)

    builder.set_entry_point("perceive")
    builder.add_edge("perceive", "match")
    builder.add_edge("match", "pre_check")
    builder.add_conditional_edges(
        "pre_check",
        _route_after_pre_check,
        {"compute": "compute", "explain": "explain", "compose": "compose"},
    )
    builder.add_edge("compute", "post_decide")
    builder.add_edge("post_decide", "compose")
    builder.add_edge("explain", "compose")
    builder.add_edge("compose", END)
    return builder.compile()


_COMPILED_GRAPH = build_graph()


def process_case(
    *,
    case_id: str,
    sender_phone: str,
    text: str | None = None,
    slip_bytes: bytes | None = None,
    slip_ext: str | None = None,
    slip_image_url: str | None = None,
    voice_bytes: bytes | None = None,
    voice_ext: str | None = None,
    received_at: str | None = None,
    store: Any = None,
) -> CaseOutput:
    rules = load_rules()
    settle_date = get_settle_date(received_at)

    final_state: GraphState = _COMPILED_GRAPH.invoke(
        {
            "case_id": case_id,
            "sender_phone": sender_phone,
            "slip_image_url": slip_image_url,
            "slip_bytes": slip_bytes,
            "slip_ext": slip_ext,
            "voice_bytes": voice_bytes,
            "voice_ext": voice_ext,
            "text": text,
            "settle_date": settle_date,
            "rules": rules,
            "store": store,
            "events": [],
        }
    )

    case = CaseOutput(
        case_id=case_id,
        status=final_state["status"],
        sender_phone=sender_phone,
        rules_version=rules.version,
        slip_image_url=slip_image_url,
        voice=final_state["voice"],
        slip=final_state.get("slip"),
        farmer=final_state["farmer"],
        variety=final_state["variety"],
        checks=final_state.get("checks", []),
        decision=final_state.get("decision"),
        settlement=final_state.get("settlement"),
        messages=final_state.get("messages", []),
        approval=None,
    )

    if store is not None:
        store.save_case(case)
        for node, kind, data in final_state.get("events", []):
            store.append_event(case_id, node, kind, data)

    return case
