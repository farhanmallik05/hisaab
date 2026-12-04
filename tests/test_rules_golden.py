from datetime import date
from decimal import Decimal

import pytest

from engine.money import fmt_inr
from engine.rates import DEFAULT_RATE_ROWS
from engine.rules import AdvanceRow, compute_settlement, load_rules


def _rate(code: str) -> Decimal:
    for r_code, _v, _g, rate in DEFAULT_RATE_ROWS:
        if r_code == code:
            return Decimal(rate)
    raise KeyError(code)


def test_golden_case_a():
    # Sharbati 3150/qtl, net 4180 kg, moisture 11.6%, advance 10000 on 2026-09-03, settle 2026-12-03 (91 days)
    adv = [
        AdvanceRow(
            advance_id="A-0912",
            farmer_id="F017",
            date=date(2026, 9, 3),
            principal_inr=Decimal("10000.00"),
            status="open",
            note="Rabi sowing advance",
        )
    ]
    s = compute_settlement(
        rate_row_id="W-SHA-A",
        rate_per_qtl=_rate("W-SHA-A"),
        net_kg=4180,
        moisture_pct=Decimal("11.6"),
        settle_date=date(2026, 12, 3),
        open_advances=adv,
    )
    assert s.gross_value == Decimal("131670.00")
    by_id = {line.rule_id: line for line in s.lines}
    assert "Q_MOISTURE_CUT" not in by_id
    assert by_id["FEE_COMMISSION"].amount == Decimal("2633.40")
    assert by_id["FEE_HAMALI"].amount == Decimal("167.20")
    assert by_id["FEE_TULAI"].amount == Decimal("62.70")
    assert by_id["FEE_MARKET"].amount == Decimal("1316.70")
    assert by_id["FEE_MARKET"].sign == "info"
    assert by_id["ADV_INTEREST_A-0912"].amount == Decimal("455.00")
    assert s.net_payable == Decimal("118351.70")


def test_golden_case_b():
    # Lokwan 2720/qtl, net 3000 kg, moisture 13.0%, no advance
    s = compute_settlement(
        rate_row_id="W-LOK-A",
        rate_per_qtl=_rate("W-LOK-A"),
        net_kg=3000,
        moisture_pct=Decimal("13.0"),
        settle_date=date(2026, 12, 3),
        open_advances=[],
    )
    assert s.gross_value == Decimal("81600.00")
    by_id = {line.rule_id: line for line in s.lines}
    assert by_id["Q_MOISTURE_CUT"].amount == Decimal("816.00")
    assert by_id["FEE_COMMISSION"].amount == Decimal("1615.68")
    assert by_id["FEE_HAMALI"].amount == Decimal("120.00")
    assert by_id["FEE_TULAI"].amount == Decimal("45.00")
    assert s.net_payable == Decimal("79003.32")


def test_golden_case_c_negative_net():
    # Mill Quality 2640/qtl, net 500 kg, moisture 12.0%, advance 20000 on 2026-10-04 (60 days)
    adv = [
        AdvanceRow(
            advance_id="A-0905",
            farmer_id="F011",
            date=date(2026, 10, 4),
            principal_inr=Decimal("20000.00"),
            status="open",
            note="Heavy advance",
        )
    ]
    s = compute_settlement(
        rate_row_id="W-MIL-A",
        rate_per_qtl=_rate("W-MIL-A"),
        net_kg=500,
        moisture_pct=Decimal("12.0"),
        settle_date=date(2026, 12, 3),
        open_advances=adv,
    )
    assert s.gross_value == Decimal("13200.00")
    by_id = {line.rule_id: line for line in s.lines}
    assert by_id["FEE_COMMISSION"].amount == Decimal("264.00")
    assert by_id["FEE_HAMALI"].amount == Decimal("20.00")
    assert by_id["FEE_TULAI"].amount == Decimal("7.50")
    assert by_id["ADV_INTEREST_A-0905"].amount == Decimal("600.00")
    assert s.net_payable == Decimal("-7691.50")


def test_golden_case_d_high_moisture_rejected():
    cfg = load_rules()
    assert Decimal("15.2") > cfg.moisture_cut_max_pct
    with pytest.raises(ValueError, match="exceeds rejection threshold"):
        compute_settlement(
            rate_row_id="W-SHA-A",
            rate_per_qtl=_rate("W-SHA-A"),
            net_kg=4000,
            moisture_pct=Decimal("15.2"),
            settle_date=date(2026, 12, 3),
            open_advances=[],
        )


def test_golden_case_e_fmt_inr():
    assert fmt_inr(Decimal("118351.70")) == "1,18,351.70"
    assert fmt_inr(131670) == "1,31,670.00"
    assert fmt_inr("999.5") == "999.50"
    assert fmt_inr("-7691.5") == "-7,691.50"
    assert fmt_inr("1234567.8") == "12,34,567.80"
