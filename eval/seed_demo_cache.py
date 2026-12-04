from __future__ import annotations

import json
import math
import os
import tempfile
from pathlib import Path

import engine.sie as sie_mod
from engine.decide import build_paid_message
from engine.graph import process_case
from engine.match import build_farmer_docs, build_variety_docs
from engine.payments import pay, reset_payments
from engine.rates import DEFAULT_RATE_ROWS, ensure_default_rate_pdf
from engine.store import SQLiteStore
from engine.voice import load_intents


def _fake_vec(text: str, dim: int = 32) -> list[float]:
    t = text.lower()
    vec = [0.0] * dim
    keywords = [
        ("sharbati", 0), ("शरबती", 0), ("shrbt", 0), ("w-sha-a", 0),
        ("lokwan", 1), ("lokvan", 1), ("लोकवन", 1), ("w-lok-a", 1),
        ("mill", 2), ("मिल", 2), ("w-mil-a", 2),
        ("malavraj", 3), ("मालवराज", 3),
        ("durum", 4), ("दुरम", 4),
        ("dara", 5), ("दारा", 5),
        ("faq", 6), ("grade b", 7), ("बी", 7),
        ("tul", 8), ("तुल", 8), ("parchi", 8), ("पर्ची", 8), ("slip", 8), ("गीला", 8),
        ("katauti", 9), ("कटौती", 9), ("hisaab", 9), ("हिसाब", 9), ("explain", 9), ("deduction", 9), ("kya", 9),
        ("advance", 10), ("पेशगी", 10),
        ("ramesh", 11), ("रमेश", 11), ("patel", 11), ("पटेल", 11),
        ("lokesh", 12), ("लोकेश", 12),
        ("harishankar", 13), ("हरिशंकर", 13),
        ("devendra", 14), ("देवेंद्र", 14),
    ]
    for kw, idx in keywords:
        if kw in t:
            vec[idx] += 2.0
    for i in range(max(0, len(t) - 2)):
        g = t[i : i + 3]
        bucket = 16 + (sum(ord(c) for c in g) % (dim - 16))
        vec[bucket] += 0.25
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def _seed(cache_dir: Path, tag: str, model: str, fp: bytes, payload: object) -> None:
    key = sie_mod.cache_key(tag, model, fp)
    path = cache_dir / f"{key}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def seed_demo_cache(cache_dir: Path = Path(".cache/sie")) -> int:
    """Seed deterministic offline SIE cache entries for C1-C5 demo fixtures."""
    rate_pdf = ensure_default_rate_pdf().read_bytes()
    rows_md = "\n".join(f"| {c} | {v} | {g} | Rs. {r} |" for c, v, g, r in DEFAULT_RATE_ROWS)
    rate_md = f"# Daily Rate Sheet\nRate date: 2026-12-03\n\n| Code | Variety | Grade | Rate |\n| --- | --- | --- | --- |\n{rows_md}\n"
    _seed(cache_dir, "pdf", "docling", b"\x00|" + rate_pdf, rate_md)

    intents = load_intents()
    proto_texts = [ex for exs in intents.values() for ex in exs]
    _seed(cache_dir, "emb", "bge-m3", json.dumps([proto_texts, False], ensure_ascii=False).encode(), [_fake_vec(t) for t in proto_texts])

    v_docs, _ = build_variety_docs()
    v_texts = [v_docs[k] for k in v_docs]
    _seed(cache_dir, "emb", "bge-m3", json.dumps([v_texts, False], ensure_ascii=False).encode(), [_fake_vec(t) for t in v_texts])

    f_docs, _ = build_farmer_docs()
    f_texts = [f_docs[k] for k in f_docs]
    _seed(cache_dir, "emb", "bge-m3", json.dumps([f_texts, False], ensure_ascii=False).encode(), [_fake_vec(t) for t in f_texts])

    fixtures = {
        "c1": {
            "asr": "नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ।",
            "ocr": "Slip No: KT-20413\nDate: 2026-12-03\nVehicle: MP-37-GA-4412\nCommodity: WHT SHARBATI FAQ\nGross Wt: 9340 kg\nTare Wt: 5160 kg\nNet Wt: 4180 kg\nMoisture: 11.6 %",
            "variety_q": "WHT SHARBATI FAQ",
            "top_variety": "W-SHA-A",
            "ner_text": "नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब 42 qtl। पर्ची भेज रहा हूँ।",
            "ner_ents": [{"text": "रमेश पटेल", "label": "person", "score": 0.96}, {"text": "शरबती गेहूं", "label": "wheat_variety", "score": 0.92}],
            "farmer_q": "रमेश पटेल",
            "top_farmer": "F017",
        },
        "c2": {
            "asr": "लोकवन गेहूं है, तीस क्विंटल।",
            "ocr": "Slip No: KT-20414\nDate: 2026-12-03\nVehicle: MP-09-KC-7721\nCommodity: WHT LOKVAN FAQ\nGross Wt: 7200 kg\nTare Wt: 4200 kg\nNet Wt: 3000 kg\nMoisture: 13.0 %",
            "variety_q": "WHT LOKVAN FAQ",
            "top_variety": "W-LOK-A",
            "ner_text": "लोकवन गेहूं है, 30 qtl।",
            "ner_ents": [{"text": "लोकवन गेहूं", "label": "wheat_variety", "score": 0.93}],
        },
        "c3": {
            "text": "parchi bhej raha hoon",
            "ocr": "Slip No: KT-20415\nDate: 2026-12-03\nVehicle: MP-37-BB-1904\nCommodity: WHT SHARBATI FAQ\nGross Wt: 8640 kg\nTare Wt: 4460 kg\nNet Wt: 4120 kg\nMoisture: 11.8 %",
            "variety_q": "WHT SHARBATI FAQ",
            "top_variety": "W-SHA-A",
            "ner_text": "parchi bhej raha hoon",
            "ner_ents": [],
        },
        "c4": {
            "asr": "माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।",
            "ocr": "Slip No: KT-20416\nDate: 2026-12-03\nVehicle: MP-40-AA-3308\nCommodity: Sharbati FAQ\nGross Wt: 7500 kg\nTare Wt: 3500 kg\nNet Wt: 4000 kg\nMoisture: 15.2 %",
            "variety_q": "Sharbati FAQ",
            "top_variety": "W-SHA-A",
            "ner_text": "माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।",
            "ner_ents": [],
        },
        "c5": {
            "text": "katauti zyada kaati hai, kya kya kata?",
            "ner_text": "katauti zyada kaati hai, kya kya kata?",
            "ner_ents": [],
        },
    }

    for cid, spec in fixtures.items():
        fdir = Path("data/fixtures") / cid
        if (fdir / "voice.ogg").exists():
            vb = (fdir / "voice.ogg").read_bytes()
            _seed(cache_dir, "asr", "whisper-v3-turbo", b"ogg|" + vb, spec["asr"])
            transcript = spec["asr"]
        else:
            transcript = spec["text"]

        if (fdir / "slip.jpg").exists():
            sb = (fdir / "slip.jpg").read_bytes()
            _seed(cache_dir, "ocr", "glm-ocr", b"jpeg|" + sb, spec["ocr"])

        _seed(cache_dir, "emb", "bge-m3", json.dumps([[transcript], True], ensure_ascii=False).encode(), [_fake_vec(transcript)])
        _seed(cache_dir, "ner", "gliner-multi", json.dumps([spec["ner_text"], ["person", "wheat_variety", "quantity", "money"]], ensure_ascii=False).encode(), spec["ner_ents"])

        vq_list = [spec["variety_q"]] if "variety_q" in spec else []
        for ent in spec["ner_ents"]:
            if ent["label"] == "wheat_variety":
                vq_list.append(ent["text"])
        for vq in vq_list:
            _seed(cache_dir, "emb", "bge-m3", json.dumps([[vq], True], ensure_ascii=False).encode(), [_fake_vec(vq)])
            qv = _fake_vec(vq)
            sims = sorted(((sum(a * b for a, b in zip(qv, _fake_vec(doc))), k) for k, doc in v_docs.items()), reverse=True)
            top5 = {k: v_docs[k] for _s, k in sims[:5]}
            top_id = spec["top_variety"]
            scores = []
            rank = 0
            if top_id in top5:
                scores.append({"item_id": top_id, "score": 0.94, "rank": rank})
                rank += 1
            for k in top5:
                if k != top_id:
                    scores.append({"item_id": k, "score": max(0.05, 0.35 - 0.05 * rank), "rank": rank})
                    rank += 1
            _seed(cache_dir, "rerank", "bge-reranker-v2-m3", json.dumps([vq, sorted(top5.items())], ensure_ascii=False).encode(), scores)

        if "farmer_q" in spec:
            fq = spec["farmer_q"]
            _seed(cache_dir, "emb", "bge-m3", json.dumps([[fq], True], ensure_ascii=False).encode(), [_fake_vec(fq)])
            qv = _fake_vec(fq)
            sims = sorted(((sum(a * b for a, b in zip(qv, _fake_vec(doc))), k) for k, doc in f_docs.items()), reverse=True)
            top5 = {k: f_docs[k] for _s, k in sims[:5]}
            top_id = spec["top_farmer"]
            scores = [{"item_id": top_id, "score": 0.96, "rank": 0}]
            rank = 1
            for k in top5:
                if k != top_id:
                    scores.append({"item_id": k, "score": 0.25, "rank": rank})
                    rank += 1
            _seed(cache_dir, "rerank", "bge-reranker-v2-m3", json.dumps([fq, sorted(top5.items())], ensure_ascii=False).encode(), scores)

    # Seed guard_text responses for exact C1-C5 messages + PAID message by running through temp DB
    import engine.guard as guard_mod
    orig_guard = sie_mod.guard_text

    def _auto_guard(text: str, context: str = "farmer mandi settlement message"):
        msgs = [{"role": "user", "content": context}, {"role": "assistant", "content": text}]
        _seed(cache_dir, "guard", "qwen3guard-4b", json.dumps(msgs, ensure_ascii=False).encode(), "Safety: Safe\nCategories: None")
        return orig_guard(text, context=context)

    sie_mod.guard_text = _auto_guard
    guard_mod.guard_text = _auto_guard
    os.environ["SIE_CACHE_ONLY"] = "1"
    os.environ["SIE_CACHE_DIR"] = str(cache_dir)

    with tempfile.TemporaryDirectory() as td:
        os.environ["SIE_METRICS_PATH"] = str(Path(td) / "metrics.jsonl")
        reset_payments()
        store = SQLiteStore(Path(td) / "seed.db")
        for cid in ("c1", "c2", "c3", "c4", "c5"):
            fdir = Path("data/fixtures") / cid
            meta = json.loads((fdir / "meta.json").read_text(encoding="utf-8"))
            sb = (fdir / "slip.jpg").read_bytes() if (fdir / "slip.jpg").exists() else None
            vb = (fdir / "voice.ogg").read_bytes() if (fdir / "voice.ogg").exists() else None
            case = process_case(
                case_id=f"CASE-{cid.upper()}",
                sender_phone=meta["sender_phone"],
                text=meta.get("text"),
                slip_bytes=sb,
                slip_ext="jpeg" if sb else None,
                voice_bytes=vb,
                voice_ext="ogg" if vb else None,
                received_at=meta.get("received_at"),
                store=store,
            )
            if cid in ("c1", "c2"):
                store.approve_case(
                    case.case_id,
                    "seed",
                    "",
                    lambda c: pay(c.case_id, c.settlement.net_payable, idempotency_key=c.case_id),
                    build_paid_message,
                )

    return len(list(cache_dir.glob("*.json")))


if __name__ == "__main__":
    n = seed_demo_cache()
    print(f"Seeded {n} offline demo cache entries in .cache/sie/")
