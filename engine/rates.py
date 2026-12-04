from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

from engine.money import to_decimal
from engine.sie import pdf_to_markdown

DEFAULT_RATE_ROWS = [
    ("W-SHA-A", "Sharbati Wheat", "FAQ", "3150.00"),
    ("W-SHA-B", "Sharbati Wheat", "Grade B", "2980.00"),
    ("W-LOK-A", "Lokwan Wheat", "FAQ", "2720.00"),
    ("W-LOK-B", "Lokwan Wheat", "Grade B", "2560.00"),
    ("W-MIL-A", "Mill Quality Wheat", "FAQ", "2640.00"),
    ("W-MAL-A", "Malavraj Wheat", "FAQ", "2890.00"),
    ("W-DUR-A", "Durum Wheat", "FAQ", "3010.00"),
    ("W-DAR-A", "Dara Wheat", "FAQ", "2610.00"),
]


class RateRow(BaseModel):
    code: str
    variety_en: str
    grade: str
    rate_per_qtl: Decimal


class RateSheet(BaseModel):
    rate_date: date
    rows: dict[str, RateRow]


_RATE_CACHE: dict[str, RateSheet] = {}


def generate_rate_pdf(
    out_path: Path = Path("data/rates/rates_2026-12-03.pdf"),
    rate_date: str = "2026-12-03",
    rows: list[tuple[str, str, str, str]] = DEFAULT_RATE_ROWS,
) -> Path:
    """Generate synthetic daily wheat rate sheet PDF using ReportLab."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("KRISHI UPAJ MANDI SAMITI — SEHORE (M.P.)", styles["Title"]),
        Paragraph(f"Daily Wheat Auction Rate Sheet (Synthetic Schedule) | Rate date: {rate_date}", styles["Normal"]),
        Spacer(1, 8 * mm),
    ]
    data = [["Code", "Variety", "Grade", "Rate (INR / Quintal)"]]
    for code, variety, grade, rate in rows:
        data.append([code, variety, grade, f"Rs. {rate}"])
    table = Table(data, colWidths=[30 * mm, 65 * mm, 35 * mm, 45 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return out_path


def ensure_default_rate_pdf() -> Path:
    path = Path("data/rates/rates_2026-12-03.pdf")
    if not path.exists():
        generate_rate_pdf(path)
    return path


_DATE_RE = re.compile(r"Rate date:\s*(\d{4}-\d{2}-\d{2})", re.I)
_ROW_RE = re.compile(
    r"\|\s*(W-[A-Z]{3}-[A-Z])\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(?:Rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*\|"
)


def parse_rate_markdown(markdown: str) -> RateSheet:
    m_date = _DATE_RE.search(markdown)
    if not m_date:
        raise ValueError("Could not find 'Rate date: YYYY-MM-DD' in rate sheet markdown")
    rate_date = date.fromisoformat(m_date.group(1))
    rows: dict[str, RateRow] = {}
    for m in _ROW_RE.finditer(markdown):
        code = m.group(1).strip()
        variety_en = m.group(2).strip()
        grade = m.group(3).strip()
        rate_str = m.group(4).replace(",", "").strip()
        rows[code] = RateRow(
            code=code,
            variety_en=variety_en,
            grade=grade,
            rate_per_qtl=to_decimal(rate_str),
        )
    if not rows:
        raise ValueError("No wheat rate rows parsed from Docling markdown")
    return RateSheet(rate_date=rate_date, rows=rows)


def load_rate_sheet(pdf_path: Path | None = None) -> RateSheet:
    path = pdf_path or ensure_default_rate_pdf()
    pdf_bytes = path.read_bytes()
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    if digest in _RATE_CACHE:
        return _RATE_CACHE[digest]
    md = pdf_to_markdown(pdf_bytes)
    sheet = parse_rate_markdown(md)
    _RATE_CACHE[digest] = sheet
    return sheet
