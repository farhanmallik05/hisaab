from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from engine.numerals_hi import devanagari_to_ascii
from engine.schemas import Check, SlipFields

_OCR_NUM_MAP = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "s": "5", "B": "8"})


def repair_numeric_token(raw: str) -> str:
    """Repair common OCR digit confusions inside numeric captures only."""
    cleaned = devanagari_to_ascii(raw).translate(_OCR_NUM_MAP)
    cleaned = cleaned.replace(",", "").replace(" ", "")
    return cleaned


def _parse_int_field(raw: str | None) -> int | None:
    if not raw:
        return None
    rep = repair_numeric_token(raw)
    m = re.search(r"\d+", rep)
    return int(m.group(0)) if m else None


def _parse_decimal_field(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    rep = repair_numeric_token(raw)
    m = re.search(r"\d+(?:\.\d+)?", rep)
    if not m:
        return None
    try:
        return Decimal(m.group(0))
    except InvalidOperation:
        return None


def _parse_date_field(raw: str | None) -> date | None:
    if not raw:
        return None
    cleaned = repair_numeric_token(raw).replace(".", "-").replace("/", "-")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d-%m-%y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


_SLIP_NO_RE = re.compile(
    r"(?:Slip\s*(?:No\.?|#)|Parchi\s*(?:No\.?)?|Kanta\s+Slip(?:\s*(?:No\.?|#))?|RST\s*(?:No\.?|#)|Receipt\s*(?:No\.?|#)|Token\s*(?:No\.?|#)|पर्ची\s*(?:क्र\.?|नं\.?|नंबर))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,})",
    re.I,
)
_DATE_RE = re.compile(
    r"(?:Weighment\s*Date|Date|दिनांक|तारीख|Dt\.?)\s*[:\-]?\s*([0-9०-९OlISB]{2,4}[/\-.][0-9०-९OlISB]{1,2}[/\-.][0-9०-९OlISB]{2,4})",
    re.I,
)
_VEHICLE_RE = re.compile(
    r"(?:Vehicle\s*(?:No\.?)?|Truck\s*(?:No\.?)?|Lorry\s*(?:No\.?)?|Tractor\s*(?:No\.?)?|वाहन\s*(?:क्र\.?|नं\.?))\s*[:\-]?\s*([A-Z0-9\- ]{4,16})",
    re.I,
)
_COMMODITY_RE = re.compile(
    r"(?:Commodity|Product|Item|Grain|Variety|Crop|फसल|जिंस|किस्म)\s*[:\-]?\s*([^\n|]+)",
    re.I,
)
_GROSS_RE = re.compile(
    r"(?:Gross(?:\s*(?:Wt|Weight))?|Laden\s*(?:Wt|Weight)|Loaded\s*(?:Wt|Weight)|Filled\s*(?:Wt|Weight)|कुल\s*वज़न|भरा\s*वज़न)\s*[:\-]?\s*([0-9०-९OlISB,]+)\s*(?:kg|kgs|किग्रा)?",
    re.I,
)
_TARE_RE = re.compile(
    r"(?:Tare(?:\s*(?:Wt|Weight))?|Unladen\s*(?:Wt|Weight)|Empty\s*(?:Wt|Weight)|खाली\s*वज़न)\s*[:\-]?\s*([0-9०-९OlISB,]+)\s*(?:kg|kgs|किग्रा)?",
    re.I,
)
_NET_RE = re.compile(
    r"(?:Net(?:\s*(?:Wt|Weight|Grain))?|शुद्ध\s*वज़न|माल\s*वज़न)\s*[:\-]?\s*([0-9०-९OlISB,]+)\s*(?:kg|kgs|किग्रा)?",
    re.I,
)
_MOISTURE_RE = re.compile(
    r"(?:Moisture|Moist\.?|Nami|नमी)(?:\s*%)?\s*[:\-]?\s*([0-9०-९OlISB]+(?:\.[0-9०-९OlISB]+)?)\s*%?",
    re.I,
)


def parse_slip_markdown(md: str) -> SlipFields:
    """Parse GLM-OCR markdown into typed SlipFields without guessing missing/corrupt fields."""
    # Strip markdown table pipes/formatting into clean lines for tolerant matching
    normalized_lines: list[str] = []
    for line in md.splitlines():
        line = line.strip()
        if not line or set(line) <= set("|-: "):
            continue
        if "|" in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2:
                normalized_lines.append(f"{cells[0]}: {' '.join(cells[1:])}")
                continue
        normalized_lines.append(line)
    text = "\n".join(normalized_lines)

    slip_no_m = _SLIP_NO_RE.search(text)
    date_m = _DATE_RE.search(text)
    vehicle_m = _VEHICLE_RE.search(text)
    comm_m = _COMMODITY_RE.search(text)
    gross_m = _GROSS_RE.search(text)
    tare_m = _TARE_RE.search(text)
    net_m = _NET_RE.search(text)
    moist_m = _MOISTURE_RE.search(text)

    slip_no = slip_no_m.group(1).strip() if slip_no_m else None
    parsed_date = _parse_date_field(date_m.group(1)) if date_m else None
    vehicle_no = vehicle_m.group(1).strip() if vehicle_m else None
    commodity_text = comm_m.group(1).strip(" *`_") if comm_m else None

    return SlipFields(
        slip_no=slip_no,
        date=parsed_date,
        vehicle_no=vehicle_no,
        commodity_text=commodity_text,
        gross_kg=_parse_int_field(gross_m.group(1)) if gross_m else None,
        tare_kg=_parse_int_field(tare_m.group(1)) if tare_m else None,
        net_kg=_parse_int_field(net_m.group(1)) if net_m else None,
        moisture_pct=_parse_decimal_field(moist_m.group(1)) if moist_m else None,
        raw_markdown=md,
    )


def validate_slip(slip: SlipFields, arithmetic_tol_kg: int = 1) -> list[Check]:
    """Validate parsed slip fields and arithmetic invariants."""
    missing: list[str] = []
    if not slip.slip_no:
        missing.append("slip_no")
    if slip.date is None:
        missing.append("date")
    if not slip.commodity_text:
        missing.append("commodity_text")
    if slip.gross_kg is None:
        missing.append("gross_kg")
    if slip.tare_kg is None:
        missing.append("tare_kg")
    if slip.net_kg is None:
        missing.append("net_kg")
    if slip.moisture_pct is None:
        missing.append("moisture_pct")

    checks: list[Check] = []
    if missing:
        checks.append(
            Check(
                id="CHK_SLIP_FIELDS",
                ok=False,
                detail=f"Missing or unparseable fields: {', '.join(missing)}",
            )
        )
    else:
        checks.append(Check(id="CHK_SLIP_FIELDS", ok=True, detail="All required slip fields parsed"))

    if slip.gross_kg is not None and slip.tare_kg is not None and slip.net_kg is not None:
        expected_net = slip.gross_kg - slip.tare_kg
        diff = abs(expected_net - slip.net_kg)
        ok_arith = diff <= arithmetic_tol_kg and slip.net_kg > 0 and slip.gross_kg > slip.tare_kg
        checks.append(
            Check(
                id="CHK_SLIP_ARITHMETIC",
                ok=ok_arith,
                detail=f"gross({slip.gross_kg}) - tare({slip.tare_kg}) = {expected_net} vs net({slip.net_kg}), diff={diff}kg",
            )
        )
    else:
        checks.append(
            Check(id="CHK_SLIP_ARITHMETIC", ok=False, detail="Cannot verify weight arithmetic due to missing weight")
        )

    if slip.moisture_pct is not None:
        ok_moist = Decimal("0") <= slip.moisture_pct <= Decimal("40")
        checks.append(
            Check(
                id="CHK_MOISTURE_RANGE",
                ok=ok_moist,
                detail=f"moisture={slip.moisture_pct}% (valid 0..40%)",
            )
        )
    else:
        checks.append(Check(id="CHK_MOISTURE_RANGE", ok=False, detail="Missing moisture_pct"))

    return checks
