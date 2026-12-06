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
    handle_advance_request,
    handle_explain,
    post_decide,
    pre_check,
)
from engine.match import build_farmer_docs, build_variety_docs, match_farmer, match_variety
from engine.messages import extract_settlement_number_sets, format_lines_block, render_message
from engine.money import fmt_inr, to_decimal
from engine.numerals_hi import devanagari_to_ascii, extract_numbers
from engine.rates import RateSheet, load_rate_sheet
from engine.rules import RulesConfig, compute_settlement, load_open_advances, load_rules
from engine.schemas import (
    Candidate,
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
from engine.sie import ocr_image, transcribe
from engine.slip import parse_slip_markdown, repair_numeric_token, validate_slip
from engine.store import ConflictError, NotFoundError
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
    store = state.get("store")
    advances = (
        store.list_open_advances(farmer.chosen_id)
        if store is not None and hasattr(store, "list_open_advances")
        else load_open_advances(farmer.chosen_id)
    )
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


def _advance_node(state: GraphState) -> GraphState:
    status, decision, msg_params = handle_advance_request(
        voice=state["voice"],
        farmer=state["farmer"],
        store=state.get("store"),
    )
    events = list(state.get("events", []))
    events.append(
        (
            "advance",
            "ADVANCE_STATUS_DECIDED",
            {"status": status.value, "message_kind": decision.message_kind},
        )
    )
    return {"status": status, "decision": decision, "msg_params": msg_params, "events": events}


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
    elif kind == "ADVANCE_STATUS":
        op = Decimal(str(params.get("open_principal_val", 0)))
        req = Decimal(str(params.get("requested_val", 0)))
        allowed = {op, req}
        required = {op}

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
    builder.add_node("advance", _advance_node)
    builder.add_node("compose", _compose_node)

    builder.set_entry_point("perceive")
    builder.add_edge("perceive", "match")
    builder.add_edge("match", "pre_check")
    builder.add_conditional_edges(
        "pre_check",
        _route_after_pre_check,
        {"compute": "compute", "explain": "explain", "advance": "advance", "compose": "compose"},
    )
    builder.add_edge("compute", "post_decide")
    builder.add_edge("post_decide", "compose")
    builder.add_edge("explain", "compose")
    builder.add_edge("advance", "compose")
    builder.add_edge("compose", END)
    return builder.compile()


_COMPILED_GRAPH = build_graph()


def _build_post_perceive_graph():
    builder = StateGraph(GraphState)
    builder.add_node("match", _match_node)
    builder.add_node("pre_check", _pre_check_node)
    builder.add_node("compute", _compute_node)
    builder.add_node("post_decide", _post_decide_node)
    builder.add_node("explain", _explain_node)
    builder.add_node("advance", _advance_node)
    builder.add_node("compose", _compose_node)

    builder.set_entry_point("match")
    builder.add_edge("match", "pre_check")
    builder.add_conditional_edges(
        "pre_check",
        _route_after_pre_check,
        {"compute": "compute", "explain": "explain", "advance": "advance", "compose": "compose"},
    )
    builder.add_edge("compute", "post_decide")
    builder.add_edge("post_decide", "compose")
    builder.add_edge("explain", "compose")
    builder.add_edge("advance", "compose")
    builder.add_edge("compose", END)
    return builder.compile()


_POST_PERCEIVE_GRAPH = _build_post_perceive_graph()


def _extract_first_int(text: str) -> int | None:
    cleaned = devanagari_to_ascii(text).replace(",", "")
    nums = extract_numbers(cleaned)
    for val, unit, _span in nums:
        if unit == "qtl":
            return int(val * Decimal("100"))
        return int(val)
    import re
    m = re.search(r"\b(\d{2,6})\b", cleaned)
    return int(m.group(1)) if m else None


def _finalize_updated_case(
    *,
    existing: CaseOutput,
    final_state: GraphState,
    rules: RulesConfig,
    slip_image_url: str | None,
    store: Any,
    extra_event: tuple[str, str, dict[str, Any]] | None = None,
) -> CaseOutput:
    updated = CaseOutput(
        case_id=existing.case_id,
        status=final_state["status"],
        sender_phone=existing.sender_phone,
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
        store.save_case(updated)
        if extra_event is not None:
            store.append_event(existing.case_id, *extra_event)
        for node, kind, data in final_state.get("events", []):
            store.append_event(existing.case_id, node, kind, data)
    return updated


def reply_to_case(
    *,
    case_id: str,
    store: Any,
    text: str | None = None,
    slip_bytes: bytes | None = None,
    slip_ext: str | None = None,
    slip_image_url: str | None = None,
    voice_bytes: bytes | None = None,
    voice_ext: str | None = None,
    received_at: str | None = None,
) -> CaseOutput:
    """Apply a farmer's clarification reply to an open NEEDS_INFO case and re-run the DAG."""
    existing = store.get_case(case_id)
    if existing is None:
        raise NotFoundError(case_id)
    if existing.status != Status.NEEDS_INFO:
        raise ConflictError(f"Case {case_id} is in status {existing.status.value}, expected NEEDS_INFO")

    rules = load_rules()
    settle_date = get_settle_date(received_at)
    rate_sheet = load_rate_sheet()

    reply_text = (text or "").strip()
    if voice_bytes:
        spoken = transcribe(voice_bytes, fmt=voice_ext or "ogg").strip()
        reply_text = f"{spoken} {reply_text}".strip()

    voice = (
        existing.voice.model_copy(deep=True)
        if existing.voice
        else VoiceFacts(transcript=reply_text, source="text", detected_lang="hi", intent="submit_lot")
    )
    if reply_text:
        voice.transcript = f"{voice.transcript} | Reply: {reply_text}".strip(" |")

    slip = existing.slip.model_copy(deep=True) if existing.slip else None
    checks = list(existing.checks)
    img_url = slip_image_url or existing.slip_image_url

    if slip_bytes:
        md = ocr_image(slip_bytes, fmt=slip_ext or "jpeg")
        slip = parse_slip_markdown(md)
        checks = validate_slip(slip, arithmetic_tol_kg=rules.slip_arithmetic_kg)

    kind = existing.decision.message_kind if existing.decision else ""
    if kind == "ASK_WEIGHT" and slip is not None and reply_text:
        val_kg = _extract_first_int(reply_text)
        if val_kg is not None:
            slip.net_kg = val_kg
            checks = validate_slip(slip, arithmetic_tol_kg=rules.slip_arithmetic_kg)
    elif kind == "ASK_VARIETY" and reply_text:
        if slip is not None:
            slip.commodity_text = reply_text
        voice.variety_mention = reply_text
    elif kind == "ASK_IDENTITY" and reply_text:
        voice.farmer_mention = reply_text
    elif kind == "ASK_SLIP_MISMATCH" and slip is not None and reply_text:
        if "slip" in reply_text.lower() or "पर्ची" in reply_text:
            voice.qty_qtl_claimed = to_decimal(slip.net_kg or 0) / rules.quintal_kg
        else:
            val_kg = _extract_first_int(reply_text)
            if val_kg is not None:
                slip.net_kg = val_kg
                voice.qty_qtl_claimed = to_decimal(val_kg) / rules.quintal_kg
                checks = validate_slip(slip, arithmetic_tol_kg=rules.slip_arithmetic_kg)

    final_state: GraphState = _POST_PERCEIVE_GRAPH.invoke(
        {
            "case_id": existing.case_id,
            "sender_phone": existing.sender_phone,
            "slip_image_url": img_url,
            "settle_date": settle_date,
            "rules": rules,
            "store": store,
            "rate_sheet": rate_sheet,
            "voice": voice,
            "slip": slip,
            "checks": checks,
            "events": [],
        }
    )

    return _finalize_updated_case(
        existing=existing,
        final_state=final_state,
        rules=rules,
        slip_image_url=img_url,
        store=store,
        extra_event=("reply", "FARMER_REPLY_RECEIVED", {"prior_kind": kind, "reply_text": reply_text}),
    )


def resolve_case(
    *,
    case_id: str,
    store: Any,
    decided_by: str,
    note: str = "",
    net_kg: int | None = None,
    variety_code: str | None = None,
    moisture_pct: Decimal | None = None,
    farmer_id: str | None = None,
    received_at: str | None = None,
) -> CaseOutput:
    """Munim manual resolution for NEEDS_INFO or HELD cases; recomputes via deterministic rules."""
    existing = store.get_case(case_id)
    if existing is None:
        raise NotFoundError(case_id)
    if existing.status in {Status.PAID, Status.REJECTED}:
        raise ConflictError(f"Case {case_id} is already finalized ({existing.status.value})")

    rules = load_rules()
    settle_date = get_settle_date(received_at)
    rate_sheet = load_rate_sheet()

    voice = (
        existing.voice.model_copy(deep=True)
        if existing.voice
        else VoiceFacts(transcript="", source="text", detected_lang="hi", intent="submit_lot")
    )
    voice.intent = "submit_lot"

    slip = existing.slip.model_copy(deep=True) if existing.slip else SlipFields(date=settle_date)
    if net_kg is not None:
        slip.net_kg = net_kg
        if slip.gross_kg is not None and slip.tare_kg is not None:
            # Align arithmetic check with munim-verified net_kg when gross-tare was smudged
            if abs((slip.gross_kg - slip.tare_kg) - net_kg) > rules.slip_arithmetic_kg:
                slip.gross_kg = slip.tare_kg + net_kg
        voice.qty_qtl_claimed = to_decimal(net_kg) / rules.quintal_kg
    if moisture_pct is not None:
        slip.moisture_pct = moisture_pct
    if variety_code is not None:
        slip.commodity_text = variety_code
        voice.variety_mention = variety_code

    checks = validate_slip(slip, arithmetic_tol_kg=rules.slip_arithmetic_kg)

    farmer = existing.farmer
    if farmer_id is not None:
        f_docs, f_labels = build_farmer_docs()
        if farmer_id not in f_docs:
            raise ValueError(f"Unknown farmer_id: {farmer_id}")
        farmer = Match(
            kind="farmer",
            chosen_id=farmer_id,
            confidence=1.0,
            method="phone",
            outcome="accepted",
            candidates=[Candidate(id=farmer_id, label=f_labels[farmer_id], dense=1.0, rerank=1.0)],
        )
    elif farmer is None or farmer.outcome != "accepted":
        farmer = match_farmer(existing.sender_phone, voice.farmer_mention)

    variety = existing.variety
    if variety_code is not None:
        v_docs, v_labels = build_variety_docs()
        if variety_code not in v_docs:
            raise ValueError(f"Unknown variety_code: {variety_code}")
        variety = Match(
            kind="variety",
            chosen_id=variety_code,
            confidence=1.0,
            method="dense+rerank",
            outcome="accepted",
            candidates=[Candidate(id=variety_code, label=v_labels[variety_code], dense=1.0, rerank=1.0)],
        )
    elif variety is None or variety.outcome != "accepted":
        variety = match_variety(slip.commodity_text, voice.variety_mention)

    route, decision, checks, msg_params = pre_check(
        voice=voice,
        slip=slip,
        checks=checks,
        farmer=farmer,
        variety=variety,
        rate_sheet=rate_sheet,
        rules=rules,
        settle_date=settle_date,
    )

    state: GraphState = {
        "case_id": existing.case_id,
        "sender_phone": existing.sender_phone,
        "slip_image_url": existing.slip_image_url,
        "settle_date": settle_date,
        "rules": rules,
        "store": store,
        "rate_sheet": rate_sheet,
        "voice": voice,
        "slip": slip,
        "checks": checks,
        "farmer": farmer,
        "variety": variety,
        "decision": decision,
        "msg_params": msg_params,
        "status": Status.NEEDS_INFO if decision.action == "ASK" else Status.HELD,
        "events": [],
    }
    if route == "compute":
        state.update(_compute_node(state))
        state.update(_post_decide_node(state))
    state.update(_compose_node(state))

    return _finalize_updated_case(
        existing=existing,
        final_state=state,
        rules=rules,
        slip_image_url=existing.slip_image_url,
        store=store,
        extra_event=(
            "munim_resolve",
            "MUNIM_RESOLVED",
            {
                "decided_by": decided_by,
                "note": note,
                "net_kg": net_kg,
                "variety_code": variety_code,
                "moisture_pct": str(moisture_pct) if moisture_pct is not None else None,
                "farmer_id": farmer_id,
            },
        ),
    )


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
