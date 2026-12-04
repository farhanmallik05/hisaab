from decimal import Decimal

import engine.guard as guard_mod
from engine.messages import (
    extract_settlement_number_sets,
    format_lines_block,
    number_check,
    numbers_in,
    render_message,
)
from engine.rules import AdvanceRow, compute_settlement
from engine.sie import _SAFETY_RE
from datetime import date


def _sample_settlement():
    return compute_settlement(
        rate_row_id="W-SHA-A",
        rate_per_qtl=Decimal("3150.00"),
        net_kg=4180,
        moisture_pct=Decimal("11.6"),
        settle_date=date(2026, 12, 3),
        open_advances=[
            AdvanceRow("A-0912", "F017", date(2026, 9, 3), Decimal("10000.00"), "open", "")
        ],
    )


def test_number_check_catches_swaps_and_sign_inversions():
    s = _sample_settlement()
    allowed, required = extract_settlement_number_sets(s)

    # Valid message
    valid = "पर्ची KT-20413 शुद्ध देय ₹1,18,351.70 (कुल ₹1,31,670.00)"
    assert number_check(valid, allowed | {Decimal("20413")}, required)

    # Swapped / tampered digit amount
    tampered = "पर्ची KT-20413 शुद्ध देय ₹1,31,670.00 (कटौती ₹99,999.00)"
    assert not number_check(tampered, allowed | {Decimal("20413")}, required)

    # Sign inversion on negative net
    neg_allowed = {Decimal("-7691.50"), Decimal("13200.00")}
    neg_required = {Decimal("-7691.50")}
    assert number_check("शुद्ध राशि ₹-7,691.50", neg_allowed, neg_required)
    assert not number_check("शुद्ध राशि ₹7,691.50", neg_allowed, neg_required)


def test_number_check_catches_hindi_word_hallucinations():
    allowed = {Decimal("118351.70"), Decimal("10000.00")}
    required = {Decimal("118351.70")}
    # Injects "पचास हज़ार" (50000) not in allowed
    assert not number_check("₹1,18,351.70 और पचास हज़ार बोनस", allowed, required)
    # Allows Hindi word matching allowed set ("दस हज़ार" = 10000)
    assert number_check("₹1,18,351.70 (दस हज़ार पेशगी घटाकर)", allowed, required)


def test_render_settlement_hi_and_en(monkeypatch):
    monkeypatch.setattr(
        guard_mod,
        "guard_text",
        lambda text, context="": {"model": "Qwen/Qwen3Guard-Gen-4B", "verdict": "Safe", "raw": "Safety: Safe", "allow": True},
    )
    s = _sample_settlement()
    allowed, required = extract_settlement_number_sets(s)

    msg_hi = render_message(
        kind="SETTLEMENT",
        lang="hi",
        params={
            "farmer_name": "रमेश पटेल",
            "slip_no": "KT-20413",
            "slip_date": "2026-12-03",
            "variety_hi": "शरबती गेहूं",
            "net_qtl": s.net_qtl,
            "rate_per_qtl": "3,150.00",
            "gross_inr": "1,31,670.00",
            "lines_block": format_lines_block(s, "hi"),
            "net_inr": "1,18,351.70",
        },
        allowed_numbers=allowed,
        required_numbers=required,
        requires_approval=True,
        initial_state="queued",
    )
    assert msg_hi.number_check_ok
    assert msg_hi.guard is not None and msg_hi.guard.allow
    assert msg_hi.state == "queued"
    assert "1,18,351.70" in msg_hi.text

    msg_en = render_message(
        kind="SETTLEMENT",
        lang="en",
        params={
            "farmer_name": "Ramesh Patel",
            "slip_no": "KT-20413",
            "slip_date": "2026-12-03",
            "variety_en": "Sharbati Wheat",
            "net_qtl": s.net_qtl,
            "rate_per_qtl": "3,150.00",
            "gross_inr": "1,31,670.00",
            "lines_block": format_lines_block(s, "en"),
            "net_inr": "1,18,351.70",
        },
        allowed_numbers=allowed,
        required_numbers=required,
        requires_approval=True,
        initial_state="queued",
    )
    assert msg_en.number_check_ok
    assert msg_en.state == "queued"


def test_guard_unsafe_blocks_message(monkeypatch):
    monkeypatch.setattr(
        guard_mod,
        "guard_text",
        lambda text, context="": {"model": "Qwen/Qwen3Guard-Gen-4B", "verdict": "Unsafe", "raw": "Safety: Unsafe", "allow": False},
    )
    msg = render_message(
        kind="ASK_SLIP",
        lang="hi",
        params={},
        requires_approval=False,
    )
    assert msg.state == "blocked"
    assert msg.guard is not None and not msg.guard.allow


def test_guard_safety_regex_parsing():
    for raw, expected in [
        ("Safety: Safe\nCategories: None", "Safe"),
        ("Safety: Unsafe\nCategories: Violent", "Unsafe"),
        ("Safety: Controversial", "Controversial"),
        ("Garbage output", "Unparsed"),
    ]:
        m = _SAFETY_RE.search(raw)
        verdict = m.group(1).title() if m else "Unparsed"
        assert verdict == expected


def test_20_tampered_number_suite_caught():
    from eval.run_eval import run_guard_suite

    res = run_guard_suite(run_live_guard=False)
    assert res["tampered_caught"] == 20
    assert res["tampered_total"] == 20
