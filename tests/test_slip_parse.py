from datetime import date
from decimal import Decimal

from engine.slip import parse_slip_markdown, repair_numeric_token, validate_slip


def test_clean_slip_parse():
    md = """
    | Field | Value |
    | --- | --- |
    | Slip No | KT-20413 |
    | Date | 2026-12-03 |
    | Vehicle No | MP-37-GA-4412 |
    | Commodity | WHT SHARBATI FAQ |
    | Gross Wt | 9340 kg |
    | Tare Wt | 5160 kg |
    | Net Wt | 4180 kg |
    | Moisture | 11.6 % |
    """
    slip = parse_slip_markdown(md)
    assert slip.slip_no == "KT-20413"
    assert slip.date == date(2026, 12, 3)
    assert slip.commodity_text == "WHT SHARBATI FAQ"
    assert slip.gross_kg == 9340
    assert slip.tare_kg == 5160
    assert slip.net_kg == 4180
    assert slip.moisture_pct == Decimal("11.6")
    checks = {c.id: c for c in validate_slip(slip)}
    assert checks["CHK_SLIP_FIELDS"].ok
    assert checks["CHK_SLIP_ARITHMETIC"].ok
    assert checks["CHK_MOISTURE_RANGE"].ok


def test_ocr_digit_repair_numeric_only():
    # Commodity stays intact while numeric fields repair O->0, l/I->1, S->5, B->8, Devanagari
    assert repair_numeric_token("934O") == "9340"
    assert repair_numeric_token("Il.6") == "11.6"
    assert repair_numeric_token("B5O") == "850"
    md = """
    Slip No: KT-20414
    Date: 03/12/2026
    Commodity: WHT LOKVAN FAQ
    Gross: 72OO kg
    Tare: 42OO kg
    Net: 3OOO kg
    Moisture: l3.O%
    """
    slip = parse_slip_markdown(md)
    assert slip.commodity_text == "WHT LOKVAN FAQ"
    assert slip.gross_kg == 7200
    assert slip.tare_kg == 4200
    assert slip.net_kg == 3000
    assert slip.moisture_pct == Decimal("13.0")
    checks = {c.id: c for c in validate_slip(slip)}
    assert checks["CHK_SLIP_FIELDS"].ok
    assert checks["CHK_SLIP_ARITHMETIC"].ok


def test_smudged_net_weight_fails_arithmetic():
    md = """
    Slip No: KT-20415
    Date: 2026-12-03
    Commodity: WHT SHARBATI FAQ
    Gross Wt: 8640 kg
    Tare Wt: 4460 kg
    Net Wt: 4120 kg
    Moisture: 11.8%
    """
    slip = parse_slip_markdown(md)
    checks = {c.id: c for c in validate_slip(slip)}
    assert checks["CHK_SLIP_FIELDS"].ok
    assert not checks["CHK_SLIP_ARITHMETIC"].ok
    assert slip.gross_kg - slip.tare_kg == 4180
    assert slip.net_kg == 4120


def test_missing_fields_fails_validation():
    md = "Slip No: KT-20416\nCommodity: WHT DARA FAQ\nGross: 5000 kg"
    slip = parse_slip_markdown(md)
    checks = {c.id: c for c in validate_slip(slip)}
    assert not checks["CHK_SLIP_FIELDS"].ok
    assert not checks["CHK_SLIP_ARITHMETIC"].ok
    assert not checks["CHK_MOISTURE_RANGE"].ok


def test_multivendor_indian_weighbridge_formats():
    md = """
    SHREE GANESH DHARAM KANTA / धरम कोटा परवी
    Kanta Slip: KA-88102
    RST Date: 03-12-2026
    Truck No: MP-09-HH-9021
    Item: SHARBATI GEHUN FAQ
    Laden Wt: 8,250 kg
    Empty Wt: 4,050 kg
    Net Weight: 4,200 kg
    Moist %: 12.2 %
    """
    slip = parse_slip_markdown(md)
    assert slip.slip_no == "KA-88102"
    assert slip.date == date(2026, 12, 3)
    assert slip.vehicle_no == "MP-09-HH-9021"
    assert slip.commodity_text == "SHARBATI GEHUN FAQ"
    assert slip.gross_kg == 8250
    assert slip.tare_kg == 4050
    assert slip.net_kg == 4200
    assert slip.moisture_pct == Decimal("12.2")
    checks = {c.id: c for c in validate_slip(slip)}
    assert checks["CHK_SLIP_FIELDS"].ok
    assert checks["CHK_SLIP_ARITHMETIC"].ok
    assert checks["CHK_MOISTURE_RANGE"].ok

