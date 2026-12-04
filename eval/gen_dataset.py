from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from engine.match import load_aliases, load_farmers
from engine.rates import DEFAULT_RATE_ROWS
from engine.rules import AdvanceRow, compute_settlement, load_open_advances
from eval.render_slips import render_kanta_parchi

CATEGORIES = (
    [("clean_draft_dry", 45)]
    + [("clean_draft_moist", 10)]
    + [("messy_ref_draft", 15)]
    + [("ask_weight", 5)]
    + [("ask_grade", 5)]
    + [("hold_moisture", 10)]
    + [("hold_negative", 5)]
    + [("explain", 5)]
)


def generate_dataset(out_dir: Path = Path("data/synthetic"), seed: int = 7, render_images: bool = True) -> dict:
    rng = random.Random(seed)
    farmers = load_farmers()
    aliases = load_aliases()
    rates = {code: Decimal(rate) for code, _v, _g, rate in DEFAULT_RATE_ROWS}
    codes = list(rates.keys())

    # Farmers with and without open advances
    adv_by_farmer: dict[str, list[AdvanceRow]] = {}
    for f in farmers:
        advs = load_open_advances(f.farmer_id)
        if advs:
            adv_by_farmer[f.farmer_id] = advs

    no_adv_farmers = [f for f in farmers if f.farmer_id not in adv_by_farmer]
    with_adv_farmers = [f for f in farmers if f.farmer_id in adv_by_farmer]

    lots: list[dict] = []
    lot_idx = 1

    for cat, count in CATEGORIES:
        for i in range(count):
            lot_id = f"LOT-{lot_idx:03d}"
            slip_no = f"KT-{30000 + lot_idx}"
            split = "dev" if (lot_idx % 10 < 3) else "test"  # 30 dev / 70 test
            code = rng.choice(codes)
            farmer = rng.choice(with_adv_farmers if cat == "hold_negative" else no_adv_farmers if cat != "clean_draft_dry" or i % 2 == 0 else farmers)

            tare_kg = rng.randint(3200, 5400)
            if cat == "hold_negative":
                # Small lot with heavy open advance -> negative net payable
                farmer = [f for f in farmers if f.farmer_id == "F011"][0]  # ₹20,000 advance
                code = "W-MIL-A"
                net_kg = rng.randint(400, 620)
                moisture = Decimal("11.8")
            elif cat == "hold_moisture":
                net_kg = rng.randint(2000, 4800)
                moisture = Decimal(f"{rng.uniform(14.3, 17.5):.1f}")
            elif cat == "clean_draft_moist":
                net_kg = rng.randint(2200, 4600)
                moisture = Decimal(f"{rng.uniform(12.2, 13.9):.1f}")
            else:
                net_kg = rng.randint(2000, 4800)
                moisture = Decimal(f"{rng.uniform(10.2, 11.9):.1f}")

            entry = aliases[code]

            gross_kg = tare_kg + net_kg
            printed_net = net_kg - rng.choice([40, 60, 80]) if cat == "ask_weight" else net_kg

            if cat == "messy_ref_draft":
                commodity_text = rng.choice(entry["aliases"])
            elif cat == "ask_grade":
                commodity_text = "Wheat"  # Intentionally underspecified/ambiguous
            else:
                commodity_text = f"WHT {entry['variety_en'].split()[0].upper()} {entry['grade'].upper()}"

            # Voice / text utterance
            qtl = Decimal(net_kg) / Decimal(100)
            if cat == "explain":
                text = rng.choice([
                    "katauti zyada kaati hai, kya kya kata?",
                    "मेरा हिसाब कितना बना? कटौती का विवरण दें।",
                    "Why were my deductions so high? Explain every fee.",
                ])
                expected_status = "EXPLAINED"
                expected_net = None
            elif cat == "ask_weight":
                text = "parchi bhej raha hoon"
                expected_status = "NEEDS_INFO"
                expected_net = None
            elif cat == "ask_grade":
                text = f"गेहूं की पर्ची भेज रहा हूँ, करीब {int(round(float(qtl)))} क्विंटल"
                expected_status = "NEEDS_INFO"
                expected_net = None
            elif cat == "hold_moisture":
                text = "माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।"
                expected_status = "HELD"
                expected_net = None
            else:
                qtl_str = f"{qtl:.1f}" if abs(Decimal(f"{qtl:.1f}") - qtl) / qtl <= Decimal("0.008") else f"{qtl:.2f}"
                text = rng.choice([
                    f"नमस्ते, मैं {farmer.name_hi}। आज का गेहूं तुल गया है, करीब {qtl_str} क्विंटल। पर्ची भेज रहा हूँ।",
                    f"{entry['variety_hi']} है, {qtl_str} क्विंटल।",
                    f"Sending wheat slip for {qtl_str} qtl.",
                ])
                open_advs = adv_by_farmer.get(farmer.farmer_id, [])
                s = compute_settlement(
                    rate_row_id=code,
                    rate_per_qtl=rates[code],
                    net_kg=net_kg,
                    moisture_pct=moisture,
                    settle_date=date(2026, 12, 3),
                    open_advances=open_advs,
                )
                expected_net = str(s.net_payable)
                expected_status = "HELD" if s.net_payable < 0 else "PENDING_APPROVAL"

            slip_rel = None
            if cat != "explain":
                slip_rel = f"slips/{lot_id}.jpg"
                if render_images:
                    render_kanta_parchi(
                        out_dir / slip_rel,
                        slip_no=slip_no,
                        slip_date="2026-12-03",
                        vehicle_no=f"MP-37-GA-{1000 + lot_idx}",
                        commodity=commodity_text,
                        gross_kg=gross_kg,
                        tare_kg=tare_kg,
                        net_kg=printed_net,
                        moisture_pct=str(moisture),
                        seed=seed + lot_idx,
                        smudge_net=(cat == "ask_weight"),
                        clean=(cat == "clean_draft_dry" and i % 3 == 0),
                    )

            lots.append(
                {
                    "lot_id": lot_id,
                    "split": split,
                    "category": cat,
                    "slip_no": slip_no,
                    "slip_path": str(out_dir / slip_rel) if slip_rel else None,
                    "sender_phone": farmer.phone,
                    "farmer_id": farmer.farmer_id,
                    "variety_code": code,
                    "commodity_text": commodity_text,
                    "gross_kg": gross_kg,
                    "tare_kg": tare_kg,
                    "net_kg": printed_net,
                    "moisture_pct": str(moisture),
                    "text": text,
                    "expected_status": expected_status,
                    "expected_net_payable": expected_net,
                }
            )
            lot_idx += 1

    # Rebalance exact 30 dev / 70 test stratified per category
    by_cat: dict[str, list[dict]] = {}
    for lot in lots:
        by_cat.setdefault(lot["category"], []).append(lot)
    dev_lots: list[dict] = []
    test_lots: list[dict] = []
    for cat, items in by_cat.items():
        n_dev = max(1, round(len(items) * 0.3))
        for j, it in enumerate(items):
            it["split"] = "dev" if j < n_dev else "test"
            (dev_lots if j < n_dev else test_lots).append(it)
    # Trim/adjust to exact 30 / 70
    while len(dev_lots) > 30:
        moved = dev_lots.pop()
        moved["split"] = "test"
        test_lots.append(moved)
    while len(dev_lots) < 30:
        moved = test_lots.pop()
        moved["split"] = "dev"
        dev_lots.append(moved)

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"seed": seed, "total": len(lots), "dev": len(dev_lots), "test": len(test_lots), "lots": lots}
    (out_dir / "dataset.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    m = generate_dataset(render_images=True)
    print(f"Generated {m['total']} lots (dev={m['dev']}, test={m['test']}) under data/synthetic/")
