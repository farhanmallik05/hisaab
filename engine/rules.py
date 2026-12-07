from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from engine.money import fmt_inr, r2, to_decimal
from engine.schemas import RuleLine, Settlement


@dataclass(frozen=True)
class FeeSpec:
    rule_id: str
    label_en: str
    label_hi: str
    kind: str
    value: Decimal
    payer: str


@dataclass(frozen=True)
class RulesConfig:
    version: str
    crop: str
    quintal_kg: Decimal
    moisture_ok_max_pct: Decimal
    moisture_cut_max_pct: Decimal
    moisture_cut_pct_per_pct: Decimal
    fees: list[FeeSpec]
    interest_pct_per_month: Decimal
    slip_arithmetic_kg: int
    voice_vs_slip_weight_pct: Decimal


@dataclass(frozen=True)
class AdvanceRow:
    advance_id: str
    farmer_id: str
    date: date
    principal_inr: Decimal
    status: str
    note: str


def load_rules(path: Path = Path("config/rules.yaml")) -> RulesConfig:
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    moist = raw["quality"]["moisture"]
    adv = raw["advances"]
    tol = raw["tolerances"]
    fees = [
        FeeSpec(
            rule_id=f["rule_id"],
            label_en=f["label_en"],
            label_hi=f["label_hi"],
            kind=f["kind"],
            value=to_decimal(str(f["value"])),
            payer=f["payer"],
        )
        for f in raw["fees"]
    ]
    return RulesConfig(
        version=str(raw["version"]),
        crop=str(raw["crop"]),
        quintal_kg=to_decimal(str(raw["quintal_kg"])),
        moisture_ok_max_pct=to_decimal(str(moist["ok_max_pct"])),
        moisture_cut_max_pct=to_decimal(str(moist["cut_max_pct"])),
        moisture_cut_pct_per_pct=to_decimal(str(moist["cut_pct_of_value_per_pct"])),
        fees=fees,
        interest_pct_per_month=to_decimal(str(adv["interest_pct_per_month"])),
        slip_arithmetic_kg=int(tol["slip_arithmetic_kg"]),
        voice_vs_slip_weight_pct=to_decimal(str(tol["voice_vs_slip_weight_pct"])),
    )


def load_apmc_presets(path: Path = Path("config/apmc_presets.yaml")) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    presets = raw.get("presets") or {}
    return [dict(v) for v in presets.values()]


def load_open_advances(farmer_id: str, path: Path = Path("data/ledger/advances.csv")) -> list[AdvanceRow]:
    if not path.exists():
        return []
    out: list[AdvanceRow] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["farmer_id"].strip() == farmer_id and row["status"].strip().lower() == "open":
                out.append(
                    AdvanceRow(
                        advance_id=row["advance_id"].strip(),
                        farmer_id=row["farmer_id"].strip(),
                        date=date.fromisoformat(row["date"].strip()),
                        principal_inr=r2(to_decimal(row["principal_inr"].strip())),
                        status="open",
                        note=row.get("note", "").strip(),
                    )
                )
    return out


def compute_settlement(
    *,
    rate_row_id: str,
    rate_per_qtl: Decimal,
    net_kg: int,
    moisture_pct: Decimal,
    settle_date: date,
    open_advances: list[AdvanceRow],
    rules: RulesConfig | None = None,
    max_advance_recovery_inr: Decimal | None = None,
) -> Settlement:
    """Deterministic Decimal settlement calculation matching Section 8.2 (with optional partial advance cap)."""
    cfg = rules or load_rules()
    if moisture_pct > cfg.moisture_cut_max_pct:
        raise ValueError(f"Moisture {moisture_pct}% exceeds rejection threshold {cfg.moisture_cut_max_pct}%")

    rate_d = r2(to_decimal(rate_per_qtl))
    moist_d = to_decimal(moisture_pct)
    qtl = to_decimal(net_kg) / cfg.quintal_kg
    gross = r2(qtl * rate_d)

    lines: list[RuleLine] = []
    if moist_d <= cfg.moisture_ok_max_pct:
        moisture_cut = Decimal("0.00")
    else:
        excess = moist_d - cfg.moisture_ok_max_pct
        moisture_cut = r2(gross * excess * cfg.moisture_cut_pct_per_pct / Decimal("100"))
        lines.append(
            RuleLine(
                rule_id="Q_MOISTURE_CUT",
                label_en=f"Moisture cut ({moist_d}% vs {cfg.moisture_ok_max_pct}%)",
                label_hi=f"नमी कटौती ({moist_d}% बनाम {cfg.moisture_ok_max_pct}%)",
                basis=f"₹{fmt_inr(gross)} × {excess}% × {cfg.moisture_cut_pct_per_pct}%",
                amount=moisture_cut,
                sign="-",
            )
        )

    adjusted = gross - moisture_cut

    seller_fee_total = Decimal("0.00")
    for fee in cfg.fees:
        if fee.kind == "pct_of_adjusted_value":
            amt = r2(adjusted * fee.value / Decimal("100"))
            basis = f"{fee.value}% of ₹{fmt_inr(adjusted)}"
        elif fee.kind == "per_qtl":
            amt = r2(qtl * fee.value)
            basis = f"{qtl} qtl × ₹{fmt_inr(fee.value)}/qtl"
        else:
            raise ValueError(f"Unsupported fee kind: {fee.kind}")

        if fee.payer == "seller":
            sign = "-"
            seller_fee_total += amt
        else:
            sign = "info"

        lines.append(
            RuleLine(
                rule_id=fee.rule_id,
                label_en=fee.label_en,
                label_hi=fee.label_hi,
                basis=basis,
                amount=amt,
                sign=sign,
            )
        )

    principal_total = Decimal("0.00")
    interest_total = Decimal("0.00")
    remaining_cap = r2(to_decimal(max_advance_recovery_inr)) if max_advance_recovery_inr is not None else None
    if remaining_cap is not None and remaining_cap < Decimal("0.00"):
        raise ValueError("max_advance_recovery_inr must be non-negative")

    for adv in sorted(open_advances, key=lambda a: (a.date, a.advance_id)):
        days = max(0, (settle_date - adv.date).days)
        orig_principal = r2(adv.principal_inr)
        orig_interest = r2(
            orig_principal * cfg.interest_pct_per_month / Decimal("100") * Decimal(days) / Decimal("30")
        )

        if remaining_cap is None:
            rec_interest = orig_interest
            rec_principal = orig_principal
            rollover_principal = Decimal("0.00")
        else:
            rec_interest = min(orig_interest, remaining_cap)
            remaining_cap = r2(remaining_cap - rec_interest)
            rec_principal = min(orig_principal, remaining_cap)
            remaining_cap = r2(remaining_cap - rec_principal)
            rollover_principal = r2(orig_principal - rec_principal)

        principal_total += rec_principal
        interest_total += rec_interest

        if rec_principal > Decimal("0.00") or remaining_cap is None:
            lines.append(
                RuleLine(
                    rule_id=f"ADV_PRINCIPAL_{adv.advance_id}",
                    label_en=f"Advance recovery ({adv.advance_id})",
                    label_hi=f"पेशगी वसूली ({adv.advance_id})",
                    basis=(
                        f"Dated {adv.date.isoformat()} · Partial recovery of ₹{fmt_inr(orig_principal)}"
                        if remaining_cap is not None and rec_principal < orig_principal
                        else f"Dated {adv.date.isoformat()}"
                    ),
                    amount=rec_principal,
                    sign="-",
                )
            )
        if rec_interest > Decimal("0.00") or remaining_cap is None:
            lines.append(
                RuleLine(
                    rule_id=f"ADV_INTEREST_{adv.advance_id}",
                    label_en=f"Advance interest ({adv.advance_id}, {days}d)",
                    label_hi=f"पेशगी ब्याज ({adv.advance_id}, {days} दिन)",
                    basis=f"₹{fmt_inr(orig_principal)} × {cfg.interest_pct_per_month}%/mo × {days}/30",
                    amount=rec_interest,
                    sign="-",
                )
            )
        if rollover_principal > Decimal("0.00"):
            lines.append(
                RuleLine(
                    rule_id=f"ADV_ROLLOVER_{adv.advance_id}",
                    label_en=f"Advance rollover balance ({adv.advance_id})",
                    label_hi=f"शेष पेशगी आगे ले जाई गई ({adv.advance_id})",
                    basis=f"Remaining of ₹{fmt_inr(orig_principal)} kept open",
                    amount=rollover_principal,
                    sign="info",
                )
            )

    net_payable = r2(adjusted - seller_fee_total - principal_total - interest_total)

    return Settlement(
        rate_row_id=rate_row_id,
        rate_per_qtl=rate_d,
        net_qtl=qtl,
        gross_value=gross,
        lines=lines,
        net_payable=net_payable,
    )
