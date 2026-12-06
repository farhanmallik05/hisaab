from __future__ import annotations

import csv
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from engine.match import load_aliases, load_farmers
from engine.money import fmt_inr, r2, to_decimal
from engine.rates import RateSheet
from engine.rules import AdvanceRow, RulesConfig, compute_settlement, load_open_advances
from engine.schemas import (
    CaseOutput,
    Check,
    Decision,
    ManualOverride,
    Match,
    Message,
    Settlement,
    SlipFields,
    Status,
    VoiceFacts,
)
from engine.messages import extract_settlement_number_sets, format_lines_block, render_message
from engine.voice import extract_slip_no_mention


def effective_slip(
    slip: SlipFields | None,
    overrides: ManualOverride | None,
    *,
    adjust_gross_for_override: bool = False,
    arithmetic_tol_kg: int = 1,
) -> SlipFields | None:
    """Compute an ephemeral overlay of ManualOverride onto immutable OCR SlipFields."""
    if slip is None and overrides is None:
        return None
    eff = slip.model_copy(deep=True) if slip is not None else SlipFields()
    if overrides is None:
        return eff
    if overrides.gross_kg is not None:
        eff.gross_kg = overrides.gross_kg
    if overrides.tare_kg is not None:
        eff.tare_kg = overrides.tare_kg
    if overrides.net_kg is not None:
        eff.net_kg = overrides.net_kg
        if (
            adjust_gross_for_override
            and eff.gross_kg is not None
            and eff.tare_kg is not None
            and abs((eff.gross_kg - eff.tare_kg) - overrides.net_kg) > arithmetic_tol_kg
        ):
            eff.gross_kg = eff.tare_kg + overrides.net_kg
    if overrides.variety_code is not None:
        eff.commodity_text = overrides.variety_code
    elif overrides.commodity_text is not None:
        eff.commodity_text = overrides.commodity_text
    if overrides.moisture_pct is not None:
        eff.moisture_pct = overrides.moisture_pct
    return eff


def get_settle_date(received_at: str | None = None) -> date:
    if received_at:
        try:
            return date.fromisoformat(received_at[:10])
        except ValueError:
            pass
    return date.fromisoformat(os.getenv("SETTLE_DATE", "2026-12-03"))


def _farmer_display(farmer_id: str | None, lang: str) -> str:
    if not farmer_id:
        return "किसान" if lang == "hi" else "Farmer"
    for f in load_farmers():
        if f.farmer_id == farmer_id:
            return f.name_hi if lang == "hi" else f.name_en
    return farmer_id


def _variety_names(variety_code: str) -> tuple[str, str]:
    aliases = load_aliases()
    entry = aliases.get(variety_code, {})
    return entry.get("variety_en", variety_code), entry.get("variety_hi", variety_code)


def _load_advances_by_ids(adv_ids: list[str], path: Path = Path("data/ledger/advances.csv")) -> list[AdvanceRow]:
    if not adv_ids or not path.exists():
        return []
    wanted = set(adv_ids)
    out: list[AdvanceRow] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            aid = row["advance_id"].strip()
            if aid in wanted:
                out.append(
                    AdvanceRow(
                        advance_id=aid,
                        farmer_id=row["farmer_id"].strip(),
                        date=date.fromisoformat(row["date"].strip()),
                        principal_inr=to_decimal(row["principal_inr"].strip()),
                        status=row["status"].strip(),
                        note=row.get("note", "").strip(),
                    )
                )
    return out


def pre_check(
    *,
    voice: VoiceFacts,
    slip: SlipFields | None,
    checks: list[Check],
    farmer: Match,
    variety: Match,
    rate_sheet: RateSheet | None,
    rules: RulesConfig,
    settle_date: date,
) -> tuple[str, Decision, list[Check], dict[str, Any]]:
    """Stage 1 acyclic pre_check (first match wins)."""
    updated_checks = list(checks)
    check_map = {c.id: c for c in updated_checks}

    # Gate 0: Dispute / settlement query -> EXPLAIN handler
    if voice.intent in {"dispute_deduction", "settlement_query"}:
        return "explain", Decision(action="EXPLAIN", message_kind="EXPLAIN", reasons=[voice.intent]), updated_checks, {}

    # Gate 0b: Advance request -> ADVANCE_STATUS handler
    if voice.intent == "advance_request":
        return "advance", Decision(action="HOLD", message_kind="ADVANCE_STATUS", reasons=["ADVANCE_REQUEST_QUEUED"]), updated_checks, {}

    # Gate 1: Missing slip
    if slip is None:
        return "compose", Decision(action="ASK", message_kind="ASK_SLIP", reasons=["NO_SLIP_ATTACHED"]), updated_checks, {}

    # Gate 2: Slip fields check
    if not check_map.get("CHK_SLIP_FIELDS", Check(id="CHK_SLIP_FIELDS", ok=False, detail="")).ok:
        missing_detail = check_map.get("CHK_SLIP_FIELDS", Check(id="", ok=False, detail="fields")).detail
        return (
            "compose",
            Decision(action="ASK", message_kind="ASK_SLIP_FIELD", reasons=["CHK_SLIP_FIELDS"]),
            updated_checks,
            {"missing_fields": missing_detail},
        )

    # Gate 3: Slip weight arithmetic check
    if not check_map.get("CHK_SLIP_ARITHMETIC", Check(id="CHK_SLIP_ARITHMETIC", ok=False, detail="")).ok:
        computed_net = (slip.gross_kg or 0) - (slip.tare_kg or 0)
        return (
            "compose",
            Decision(action="ASK", message_kind="ASK_WEIGHT", reasons=["CHK_SLIP_ARITHMETIC"]),
            updated_checks,
            {"computed_net_kg": computed_net, "ocr_net_kg": slip.net_kg or 0},
        )

    # Gate 4: Farmer match check
    if farmer.outcome in {"ambiguous", "no_match"}:
        return (
            "compose",
            Decision(action="ASK", message_kind="ASK_IDENTITY", reasons=[f"FARMER_{farmer.outcome.upper()}"]),
            updated_checks,
            {},
        )

    # Gate 5: Variety ambiguous
    if variety.outcome == "ambiguous":
        c1 = variety.candidates[0].label if len(variety.candidates) > 0 else "Option 1"
        c2 = variety.candidates[1].label if len(variety.candidates) > 1 else "Option 2"
        return (
            "compose",
            Decision(action="ASK", message_kind="ASK_VARIETY", reasons=["VARIETY_AMBIGUOUS"]),
            updated_checks,
            {"cand_1": c1, "cand_2": c2},
        )

    # Gate 6: Variety no_match or rate date/row invalid
    rate_row = rate_sheet.rows.get(variety.chosen_id or "") if (rate_sheet and variety.chosen_id) else None
    rate_date_ok = bool(rate_sheet is not None and slip.date is not None and slip.date == rate_sheet.rate_date)
    updated_checks.append(
        Check(
            id="CHK_RATE_DATE_VALID",
            ok=rate_date_ok and rate_row is not None,
            detail=(
                f"slip_date={slip.date} vs rate_date={rate_sheet.rate_date if rate_sheet else None}, "
                f"row={variety.chosen_id}"
            ),
        )
    )
    if variety.outcome == "no_match" or rate_row is None or not rate_date_ok:
        reason = (
            "Variety could not be matched to daily rate sheet"
            if variety.outcome == "no_match" or rate_row is None
            else f"Slip date {slip.date} does not match rate sheet date {rate_sheet.rate_date if rate_sheet else 'missing'}"
        )
        return (
            "compose",
            Decision(action="HOLD", message_kind="HOLD_NO_RATE", reasons=["NO_VALID_RATE"]),
            updated_checks,
            {"reason": reason},
        )

    # Gate 7: Spoken weight vs slip net weight tolerance (> 1%)
    if voice.qty_qtl_claimed is not None and slip.net_kg is not None and slip.net_kg > 0:
        slip_qtl = to_decimal(slip.net_kg) / rules.quintal_kg
        diff_pct = (abs(voice.qty_qtl_claimed - slip_qtl) / slip_qtl) * Decimal("100")
        ok_wt = diff_pct <= rules.voice_vs_slip_weight_pct
        updated_checks.append(
            Check(
                id="CHK_VOICE_SLIP_WEIGHT",
                ok=ok_wt,
                detail=f"voice={voice.qty_qtl_claimed} qtl vs slip={slip_qtl} qtl (diff={diff_pct:.2f}%)",
            )
        )
        if not ok_wt:
            return (
                "compose",
                Decision(action="ASK", message_kind="ASK_SLIP_MISMATCH", reasons=["VOICE_SLIP_WEIGHT_MISMATCH"]),
                updated_checks,
                {"claimed_qtl": voice.qty_qtl_claimed, "slip_qtl": slip_qtl, "net_kg": slip.net_kg},
            )

    # Gate 8: Moisture > 14.0% -> HOLD (skip compute)
    assert slip.moisture_pct is not None
    if slip.moisture_pct > rules.moisture_cut_max_pct:
        updated_checks.append(
            Check(
                id="CHK_MOISTURE_LIMIT",
                ok=False,
                detail=f"moisture={slip.moisture_pct}% > {rules.moisture_cut_max_pct}%",
            )
        )
        return (
            "compose",
            Decision(
                action="HOLD",
                message_kind="HOLD_MOISTURE",
                reasons=["Q_MOISTURE_REJECT"],
                rules_fired=["Q_MOISTURE_REJECT"],
            ),
            updated_checks,
            {
                "slip_no": slip.slip_no,
                "moisture_pct": slip.moisture_pct,
                "cut_max_pct": rules.moisture_cut_max_pct,
            },
        )

    updated_checks.append(
        Check(
            id="CHK_MOISTURE_LIMIT",
            ok=True,
            detail=f"moisture={slip.moisture_pct}% <= {rules.moisture_cut_max_pct}%",
        )
    )

    # Gate 9: All gates pass -> compute
    return "compute", Decision(action="DRAFT_SETTLEMENT", message_kind="SETTLEMENT"), updated_checks, {}


def post_decide(settlement: Settlement) -> Decision:
    """Stage 3 post_decide after deterministic computation."""
    rules_fired = [line.rule_id for line in settlement.lines]
    if settlement.net_payable < Decimal("0"):
        return Decision(
            action="HOLD",
            message_kind="HOLD_CARRY_FORWARD",
            reasons=["NET_NEGATIVE_CARRY_FORWARD"],
            rules_fired=rules_fired + ["NET_NEGATIVE_CARRY_FORWARD"],
        )
    return Decision(
        action="DRAFT_SETTLEMENT",
        message_kind="SETTLEMENT",
        reasons=["ALL_CHECKS_PASSED"],
        rules_fired=rules_fired,
    )


def handle_explain(
    *,
    voice: VoiceFacts,
    farmer: Match,
    store: Any,
    rules: RulesConfig,
    settle_date: date,
) -> tuple[Status, Decision, Settlement | None, dict[str, Any]]:
    """Multi-lot safe EXPLAIN handler for settlement_query / dispute_deduction."""
    if farmer.outcome != "accepted" or not farmer.chosen_id:
        return (
            Status.NEEDS_INFO,
            Decision(action="ASK", message_kind="ASK_IDENTITY", reasons=["FARMER_UNIDENTIFIED"]),
            None,
            {},
        )

    if store is None:
        return (
            Status.NEEDS_INFO,
            Decision(action="ASK", message_kind="ASK_SLIP", reasons=["NO_PRIOR_CASES"]),
            None,
            {},
        )

    cases: list[CaseOutput] = store.list_farmer_cases(farmer.chosen_id, ("PAID", "PENDING_APPROVAL"))
    if not cases:
        return (
            Status.NEEDS_INFO,
            Decision(action="ASK", message_kind="ASK_SLIP", reasons=["NO_PRIOR_LOTS"]),
            None,
            {},
        )

    paid_cases = [c for c in cases if c.status == Status.PAID and c.settlement is not None and c.slip is not None]
    pending_cases = [c for c in cases if c.status == Status.PENDING_APPROVAL and c.settlement is not None and c.slip is not None]

    if not paid_cases and pending_cases:
        target = pending_cases[0]
        assert target.settlement is not None and target.slip is not None
        return (
            Status.EXPLAINED,
            Decision(
                action="EXPLAIN",
                message_kind="STATUS_PENDING",
                reasons=["LOT_PENDING_APPROVAL"],
                rules_fired=[l.rule_id for l in target.settlement.lines],
            ),
            target.settlement,
            {
                "slip_no": target.slip.slip_no or target.case_id,
                "slip_date": target.slip.date.isoformat() if target.slip.date else settle_date.isoformat(),
                "net_inr": fmt_inr(target.settlement.net_payable),
                "target_case_id": target.case_id,
            },
        )

    if not paid_cases:
        return (
            Status.NEEDS_INFO,
            Decision(action="ASK", message_kind="ASK_SLIP", reasons=["NO_SETTLED_LOTS"]),
            None,
            {},
        )

    mentioned_slip = extract_slip_no_mention(voice.transcript)
    target: CaseOutput | None = None
    if mentioned_slip:
        for c in paid_cases:
            if c.slip and c.slip.slip_no and c.slip.slip_no.upper() == mentioned_slip:
                target = c
                break

    if target is None and len(paid_cases) >= 2:
        d0 = paid_cases[0].slip.date if paid_cases[0].slip else None
        d1 = paid_cases[1].slip.date if paid_cases[1].slip else None
        if d0 and d1 and abs((d0 - d1).days) <= 7:
            summary = ", ".join(
                f"{c.slip.slip_no} ({c.slip.date})" for c in paid_cases[:3] if c.slip
            )
            return (
                Status.NEEDS_INFO,
                Decision(action="ASK", message_kind="ASK_LOT", reasons=["MULTIPLE_RECENT_PAID_LOTS"]),
                None,
                {"lots_summary": summary},
            )

    if target is None:
        target = paid_cases[0]

    assert target.settlement is not None and target.slip is not None
    stored_s = target.settlement
    # Recompute deterministically from stored lot inputs and advance IDs
    adv_ids = [
        line.rule_id.replace("ADV_PRINCIPAL_", "")
        for line in stored_s.lines
        if line.rule_id.startswith("ADV_PRINCIPAL_")
    ]
    if adv_ids:
        advances = store.get_advances_by_ids(adv_ids) if hasattr(store, "get_advances_by_ids") else _load_advances_by_ids(adv_ids)
    else:
        advances = []
    eff_slip = effective_slip(target.slip, target.resolved_overrides) or target.slip
    assert eff_slip is not None
    target_settle_date = eff_slip.date or settle_date
    recomputed = compute_settlement(
        rate_row_id=stored_s.rate_row_id,
        rate_per_qtl=stored_s.rate_per_qtl,
        net_kg=eff_slip.net_kg or 0,
        moisture_pct=eff_slip.moisture_pct or Decimal("0"),
        settle_date=target_settle_date,
        open_advances=advances,
        rules=rules,
    )

    if recomputed.net_payable != stored_s.net_payable:
        return (
            Status.HELD,
            Decision(action="HOLD", message_kind="MUNIM_FLAG", reasons=["EXPLAIN_RECOMPUTE_MISMATCH"]),
            recomputed,
            {
                "farmer_id": farmer.chosen_id,
                "slip_no": target.slip.slip_no or target.case_id,
                "reason": f"stored={stored_s.net_payable} != recomputed={recomputed.net_payable}",
            },
        )

    v_en, v_hi = _variety_names(recomputed.rate_row_id)
    return (
        Status.EXPLAINED,
        Decision(
            action="EXPLAIN",
            message_kind="EXPLAIN",
            reasons=["RECOMPUTE_VERIFIED"],
            rules_fired=[l.rule_id for l in recomputed.lines],
        ),
        recomputed,
        {
            "slip_no": target.slip.slip_no or target.case_id,
            "slip_date": target_settle_date.isoformat(),
            "variety_en": v_en,
            "variety_hi": v_hi,
            "net_qtl": recomputed.net_qtl,
            "rate_per_qtl": fmt_inr(recomputed.rate_per_qtl),
            "gross_inr": fmt_inr(recomputed.gross_value),
            "net_inr": fmt_inr(recomputed.net_payable),
            "target_case_id": target.case_id,
        },
    )


def handle_advance_request(
    *,
    voice: VoiceFacts,
    farmer: Match,
    store: Any,
) -> tuple[Status, Decision, dict[str, Any]]:
    """Report current open advance balance and queue advance request for munim review."""
    if farmer.outcome != "accepted" or not farmer.chosen_id:
        return (
            Status.NEEDS_INFO,
            Decision(action="ASK", message_kind="ASK_IDENTITY", reasons=["FARMER_UNIDENTIFIED"]),
            {},
        )
    open_advs = (
        store.list_open_advances(farmer.chosen_id)
        if store is not None and hasattr(store, "list_open_advances")
        else load_open_advances(farmer.chosen_id)
    )
    total_open = sum((a.principal_inr for a in open_advs), Decimal("0.00"))
    req_amt = voice.advance_claimed if voice.advance_claimed is not None else Decimal("0.00")
    return (
        Status.HELD,
        Decision(action="HOLD", message_kind="ADVANCE_STATUS", reasons=["ADVANCE_REQUEST_QUEUED"]),
        {
            "open_principal_inr": fmt_inr(total_open),
            "requested_inr": f"₹{fmt_inr(req_amt)}" if voice.advance_claimed is not None else "unspecified",
            "open_principal_val": str(total_open),
            "requested_val": str(req_amt),
        },
    )


def build_paid_message(case: CaseOutput, tx_id: str) -> Message:
    """Render and guard the PAID confirmation message in the farmer's language."""
    lang = case.voice.detected_lang if case.voice else "hi"
    farmer_id = case.farmer.chosen_id if case.farmer else None
    farmer_name = _farmer_display(farmer_id, lang)
    slip_no = case.slip.slip_no if case.slip and case.slip.slip_no else case.case_id
    net_val = case.settlement.net_payable if case.settlement else Decimal("0.00")

    allowed = {net_val}
    required = {net_val}
    return render_message(
        kind="PAID",
        lang=lang,
        params={
            "farmer_name": farmer_name,
            "slip_no": slip_no,
            "net_inr": fmt_inr(net_val),
            "tx_id": tx_id,
        },
        allowed_numbers=allowed,
        required_numbers=required,
        requires_approval=False,
        run_guard=True,
        initial_state="sent",
    )


def build_advance_issued_message(
    case: CaseOutput,
    adv: AdvanceRow,
    amount_inr: Decimal,
    open_total_inr: Decimal,
    tx_id: str,
) -> Message:
    """Render and guard the ADVANCE_ISSUED confirmation message in the farmer's language."""
    lang = case.voice.detected_lang if case.voice else "hi"
    farmer_id = case.farmer.chosen_id if case.farmer else None
    farmer_name = _farmer_display(farmer_id, lang)
    amt_r2 = r2(amount_inr)
    tot_r2 = r2(open_total_inr)

    allowed = {amt_r2, tot_r2}
    required = {amt_r2, tot_r2}
    return render_message(
        kind="ADVANCE_ISSUED",
        lang=lang,
        params={
            "farmer_name": farmer_name,
            "advance_id": adv.advance_id,
            "amount_inr": fmt_inr(amt_r2),
            "open_total_inr": fmt_inr(tot_r2),
            "tx_id": tx_id,
            "slip_no": adv.advance_id,
        },
        allowed_numbers=allowed,
        required_numbers=required,
        requires_approval=False,
        run_guard=True,
        initial_state="sent",
    )


def build_farmer_name(farmer_id: str | None, lang: str) -> str:
    return _farmer_display(farmer_id, lang)


def build_variety_names(code: str) -> tuple[str, str]:
    return _variety_names(code)
