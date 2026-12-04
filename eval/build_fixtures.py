from __future__ import annotations

import json
from pathlib import Path

from eval.make_voice import synthesize_ogg
from eval.render_slips import render_kanta_parchi


def build_locked_fixtures() -> None:
    base = Path("data/fixtures")

    # C1: Clean draft + approve (Ramesh Patel F017)
    c1 = base / "c1"
    c1.mkdir(parents=True, exist_ok=True)
    render_kanta_parchi(
        c1 / "slip.jpg",
        slip_no="KT-20413",
        slip_date="2026-12-03",
        vehicle_no="MP-37-GA-4412",
        commodity="WHT SHARBATI FAQ",
        gross_kg=9340,
        tare_kg=5160,
        net_kg=4180,
        moisture_pct="11.6",
        clean=True,
    )
    c1_voice_text = "नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ।"
    synthesize_ogg(c1_voice_text, c1 / "voice.ogg", voice="hi-IN-MadhurNeural")
    (c1 / "meta.json").write_text(
        json.dumps(
            {
                "id": "c1",
                "title": "C1: Clean Draft + Approve (Ramesh Patel)",
                "sender_phone": "9826012345",
                "received_at": "2026-12-03",
                "voice_transcript": c1_voice_text,
                "expected_status": "PENDING_APPROVAL",
                "expected_net_payable": "118351.70",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # C2: Messy variety + moisture cut (Lokesh Parmar F018)
    c2 = base / "c2"
    c2.mkdir(parents=True, exist_ok=True)
    render_kanta_parchi(
        c2 / "slip.jpg",
        slip_no="KT-20414",
        slip_date="2026-12-03",
        vehicle_no="MP-09-KC-7721",
        commodity="WHT LOKVAN FAQ",
        gross_kg=7200,
        tare_kg=4200,
        net_kg=3000,
        moisture_pct="13.0",
        seed=12,
        clean=False,
    )
    c2_voice_text = "लोकवन गेहूं है, तीस क्विंटल।"
    synthesize_ogg(c2_voice_text, c2 / "voice.ogg", voice="hi-IN-MadhurNeural")
    (c2 / "meta.json").write_text(
        json.dumps(
            {
                "id": "c2",
                "title": "C2: Messy Variety + Moisture Cut (Lokesh Parmar)",
                "sender_phone": "9826011018",
                "received_at": "2026-12-03",
                "voice_transcript": c2_voice_text,
                "expected_status": "PENDING_APPROVAL",
                "expected_net_payable": "79003.32",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # C3: Smudged weight ASK (Harishankar Patidar F013)
    c3 = base / "c3"
    c3.mkdir(parents=True, exist_ok=True)
    render_kanta_parchi(
        c3 / "slip.jpg",
        slip_no="KT-20415",
        slip_date="2026-12-03",
        vehicle_no="MP-37-BB-1904",
        commodity="WHT SHARBATI FAQ",
        gross_kg=8640,
        tare_kg=4460,
        net_kg=4120,
        moisture_pct="11.8",
        seed=33,
        smudge_net=True,
        clean=False,
    )
    (c3 / "meta.json").write_text(
        json.dumps(
            {
                "id": "c3",
                "title": "C3: Smudged Net Weight ASK (Harishankar Patidar)",
                "sender_phone": "9826011013",
                "received_at": "2026-12-03",
                "text": "parchi bhej raha hoon",
                "expected_status": "NEEDS_INFO",
                "expected_message_kind": "ASK_WEIGHT",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # C4: High moisture HOLD (Devendra Kushwah F014)
    c4 = base / "c4"
    c4.mkdir(parents=True, exist_ok=True)
    render_kanta_parchi(
        c4 / "slip.jpg",
        slip_no="KT-20416",
        slip_date="2026-12-03",
        vehicle_no="MP-40-AA-3308",
        commodity="Sharbati FAQ",
        gross_kg=7500,
        tare_kg=3500,
        net_kg=4000,
        moisture_pct="15.2",
        seed=44,
        clean=False,
    )
    c4_voice_text = "माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।"
    synthesize_ogg(c4_voice_text, c4 / "voice.ogg", voice="hi-IN-SwaraNeural")
    (c4 / "meta.json").write_text(
        json.dumps(
            {
                "id": "c4",
                "title": "C4: High Moisture HOLD (Devendra Kushwah)",
                "sender_phone": "9826011014",
                "received_at": "2026-12-03",
                "voice_transcript": c4_voice_text,
                "expected_status": "HELD",
                "expected_message_kind": "HOLD_MOISTURE",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # C5: Hinglish dispute EXPLAIN (F017 Ramesh Patel after C1 approved)
    c5 = base / "c5"
    c5.mkdir(parents=True, exist_ok=True)
    (c5 / "meta.json").write_text(
        json.dumps(
            {
                "id": "c5",
                "title": "C5: Hinglish Deduction Dispute EXPLAIN (Ramesh Patel)",
                "sender_phone": "9826012345",
                "received_at": "2026-12-03",
                "text": "katauti zyada kaati hai, kya kya kata?",
                "expected_status": "EXPLAINED",
                "expected_message_kind": "EXPLAIN",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    build_locked_fixtures()
    print("Built locked fixtures C1-C5 under data/fixtures/")
