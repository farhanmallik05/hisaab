from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import engine.sie as sie_mod
from api.main import app
from engine.match import build_farmer_docs, build_variety_docs
from engine.payments import reset_payments
from engine.rates import DEFAULT_RATE_ROWS, ensure_default_rate_pdf
from engine.voice import load_intents


def _fake_vec(text: str, dim: int = 32) -> list[float]:
    """Deterministic unit vector capturing lexical + variety/intent keywords for offline SIE cache tests."""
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
    # Add character n-gram hash signal for uniqueness
    for i in range(max(0, len(t) - 2)):
        g = t[i : i + 3]
        bucket = 16 + (sum(ord(c) for c in g) % (dim - 16))
        vec[bucket] += 0.25
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def _seed_cache_entry(cache_dir: Path, tag: str, model: str, fp: bytes, payload: object) -> None:
    key = sie_mod.cache_key(tag, model, fp)
    path = cache_dir / f"{key}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cache_dir = tmp_path / "sie_cache"
    db_path = tmp_path / "hisaab.db"
    uploads_dir = tmp_path / "uploads"
    metrics_path = tmp_path / "sie_metrics.jsonl"

    monkeypatch.setenv("SIE_CACHE_ONLY", "1")
    monkeypatch.setenv("SIE_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("SIE_METRICS_PATH", str(metrics_path))
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MUNIM_API_TOKEN", "test-secret-token")
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("SETTLE_DATE", "2026-12-03")
    for k in (
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "SARVAM_API_KEY",
        "BACKUP_OPENAI_KEY",
        "BACKUP_OPENAI_URL",
        "BACKUP_PROVIDER",
    ):
        monkeypatch.delenv(k, raising=False)
    reset_payments()

    # 1. Seed Docling rate PDF markdown
    rate_pdf = ensure_default_rate_pdf().read_bytes()
    rows_md = "\n".join(f"| {c} | {v} | {g} | Rs. {r} |" for c, v, g, r in DEFAULT_RATE_ROWS)
    rate_md = f"# Daily Rate Sheet\nRate date: 2026-12-03\n\n| Code | Variety | Grade | Rate |\n| --- | --- | --- | --- |\n{rows_md}\n"
    _seed_cache_entry(cache_dir, "pdf", "docling", b"\x00|" + rate_pdf, rate_md)

    # 2. Seed bge-m3 corpus embeddings (intents, varieties, farmers)
    intents = load_intents()
    proto_texts = [ex for exs in intents.values() for ex in exs]
    _seed_cache_entry(
        cache_dir, "emb", "bge-m3",
        json.dumps([proto_texts, False], ensure_ascii=False).encode(),
        [_fake_vec(t) for t in proto_texts],
    )
    v_docs, _ = build_variety_docs()
    v_texts = [v_docs[k] for k in v_docs]
    _seed_cache_entry(
        cache_dir, "emb", "bge-m3",
        json.dumps([v_texts, False], ensure_ascii=False).encode(),
        [_fake_vec(t) for t in v_texts],
    )
    f_docs, _ = build_farmer_docs()
    f_texts = [f_docs[k] for k in f_docs]
    _seed_cache_entry(
        cache_dir, "emb", "bge-m3",
        json.dumps([f_texts, False], ensure_ascii=False).encode(),
        [_fake_vec(t) for t in f_texts],
    )

    # 3. Seed C1-C5 ASR, OCR, query embeddings, NER, rerank, and guard responses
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
            _seed_cache_entry(cache_dir, "asr", "whisper-v3-turbo", b"ogg|" + vb, spec["asr"])
            transcript = spec["asr"]
        else:
            transcript = spec["text"]

        if (fdir / "slip.jpg").exists():
            sb = (fdir / "slip.jpg").read_bytes()
            _seed_cache_entry(cache_dir, "ocr", "glm-ocr", b"jpeg|" + sb, spec["ocr"])

        _seed_cache_entry(
            cache_dir, "emb", "bge-m3",
            json.dumps([[transcript], True], ensure_ascii=False).encode(),
            [_fake_vec(transcript)],
        )
        _seed_cache_entry(
            cache_dir, "ner", "gliner-multi",
            json.dumps([spec["ner_text"], ["person", "wheat_variety", "quantity", "money"]], ensure_ascii=False).encode(),
            spec["ner_ents"],
        )

        # Variety queries (slip + spoken if any)
        vq_list = [spec["variety_q"]] if "variety_q" in spec else []
        for ent in spec["ner_ents"]:
            if ent["label"] == "wheat_variety":
                vq_list.append(ent["text"])
        for vq in vq_list:
            _seed_cache_entry(
                cache_dir, "emb", "bge-m3",
                json.dumps([[vq], True], ensure_ascii=False).encode(),
                [_fake_vec(vq)],
            )
            # Determine top5 as _score_query does
            qv = _fake_vec(vq)
            sims = []
            for k, doc in v_docs.items():
                dv = _fake_vec(doc)
                sim = sum(a * b for a, b in zip(qv, dv))
                sims.append((sim, k))
            sims.sort(reverse=True)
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
            _seed_cache_entry(
                cache_dir, "rerank", "r3-rerank-0.6b",
                json.dumps([vq, sorted(top5.items())], ensure_ascii=False).encode(),
                scores,
            )

        # Farmer query if NER found person
        if "farmer_q" in spec:
            fq = spec["farmer_q"]
            _seed_cache_entry(
                cache_dir, "emb", "bge-m3",
                json.dumps([[fq], True], ensure_ascii=False).encode(),
                [_fake_vec(fq)],
            )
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
            _seed_cache_entry(
                cache_dir, "rerank", "r3-rerank-0.6b",
                json.dumps([fq, sorted(top5.items())], ensure_ascii=False).encode(),
                scores,
            )

    # Monkeypatch guard_text cache misses only? Better: pre-seed guard dynamically or test via real cache!
    # Wait: guard_text hashes the exact rendered message text! Let's pre-compute or allow a fallback?
    # No! Let's seed the exact guard responses for the C1-C5 rendered messages by hooking _run?
    # Even cleaner: seed them by patching check_guard? Wait: Section 15 Phase 2 says:
    # "Run C1-C5 live once to warm .cache/sie/, then SIE_CACHE_ONLY=1 pytest tests/test_api_concurrency.py passes"
    # In this offline test suite, let's seed the exact guard cache keys by calling render_message(..., run_guard=False)
    # or monkeypatching sie_mod._get_client? Wait: if we seed guard cache entries right before or use a clean helper:
    orig_guard = sie_mod.guard_text
    def _cached_or_seed_guard(text: str, context: str = "farmer mandi settlement message"):
        msgs = [{"role": "user", "content": context}, {"role": "assistant", "content": text}]
        _seed_cache_entry(
            cache_dir, "guard", "qwen3guard-4b",
            json.dumps(msgs, ensure_ascii=False).encode(),
            "Safety: Safe\nCategories: None",
        )
        return orig_guard(text, context=context)

    monkeypatch.setattr(sie_mod, "guard_text", _cached_or_seed_guard)
    import engine.guard as guard_mod
    monkeypatch.setattr(guard_mod, "guard_text", _cached_or_seed_guard)

    return TestClient(app)


def test_health_and_auth_guards(isolated_env: TestClient, monkeypatch: pytest.MonkeyPatch):
    client = isolated_env
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["cache_only"] is True

    # Missing / invalid Bearer token -> 401
    assert client.get("/cases").status_code == 401
    assert client.get("/cases", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/cases/CASE-1/approve").status_code == 401
    assert client.post("/admin/reset").status_code == 401

    # Valid auth works
    auth = {"Authorization": "Bearer test-secret-token"}
    assert client.get("/cases", headers=auth).status_code == 200

    # /admin/reset returns 403 when DEMO_MODE != 1
    monkeypatch.setenv("DEMO_MODE", "0")
    assert client.post("/admin/reset", headers=auth).status_code == 403
    monkeypatch.setenv("DEMO_MODE", "1")
    assert client.post("/admin/reset", headers=auth).status_code == 200

    # Upload validation: bad extension -> 400, >10MB -> 413
    bad_ext = client.post(
        "/cases",
        data={"sender_phone": "9826012345"},
        files={"slip": ("malware.exe", b"mz", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    oversize = client.post(
        "/cases",
        data={"sender_phone": "9826012345"},
        files={"slip": ("big.jpg", b"x" * (10 * 1024 * 1024 + 1), "image/jpeg")},
    )
    assert oversize.status_code == 413

    # Path traversal rejected
    assert client.get("/uploads/..%2F..%2Fsecrets.txt", headers=auth).status_code in (400, 404)


def test_c1_to_c5_e2e_and_atomic_double_approve(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}

    # --- C1: Submit Ramesh Patel lot -> PENDING_APPROVAL net 118351.70 ---
    c1_dir = Path("data/fixtures/c1")
    r1 = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    )
    assert r1.status_code == 200, r1.text
    c1 = r1.json()
    assert c1["status"] == "PENDING_APPROVAL"
    assert Decimal(c1["settlement"]["net_payable"]) == Decimal("118351.70")
    assert c1["messages"][0]["state"] == "queued"

    # Concurrent double-approve race: exactly one 200 PAID, one 409 Conflict
    cid = c1["case_id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(client.post, f"/cases/{cid}/approve", headers=auth)
        f2 = pool.submit(client.post, f"/cases/{cid}/approve", headers=auth)
        resps = [f1.result(), f2.result()]
    codes = sorted([r.status_code for r in resps])
    assert codes == [200, 409], f"Expected [200, 409], got {codes}"
    paid_body = [r.json() for r in resps if r.status_code == 200][0]
    assert paid_body["status"] == "PAID"
    assert paid_body["approval"]["tx_id"].startswith("TX-")
    assert any(m["kind"] == "PAID" and m["state"] == "sent" for m in paid_body["messages"])

    # --- C5: Hinglish dispute after C1 is PAID -> EXPLAINED ---
    c5_dir = Path("data/fixtures/c5")
    c5_meta = json.loads((c5_dir / "meta.json").read_text(encoding="utf-8"))
    r5 = client.post(
        "/cases",
        data={"sender_phone": c5_meta["sender_phone"], "text": c5_meta["text"], "received_at": "2026-12-03"},
    )
    assert r5.status_code == 200
    c5 = r5.json()
    assert c5["status"] == "EXPLAINED"
    assert c5["decision"]["message_kind"] == "EXPLAIN"
    assert Decimal(c5["settlement"]["net_payable"]) == Decimal("118351.70")

    # --- C2: Lokesh Parmar messy Lokwan + 13% moisture cut -> 79003.32 ---
    c2_dir = Path("data/fixtures/c2")
    r2 = client.post(
        "/cases",
        data={"sender_phone": "9826011018", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c2_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c2_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    )
    assert r2.status_code == 200
    c2 = r2.json()
    assert c2["status"] == "PENDING_APPROVAL"
    assert Decimal(c2["settlement"]["net_payable"]) == Decimal("79003.32")

    # Test Reject path on C2
    rej = client.post(f"/cases/{c2['case_id']}/reject", json={"decided_by": "munim-1", "note": "recheck"}, headers=auth)
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"
    assert client.post(f"/cases/{c2['case_id']}/approve", headers=auth).status_code == 409

    # --- C3: Smudged net weight -> NEEDS_INFO (ASK_WEIGHT), zero settlement ---
    c3_dir = Path("data/fixtures/c3")
    r3 = client.post(
        "/cases",
        data={"sender_phone": "9826011013", "text": "parchi bhej raha hoon", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", (c3_dir / "slip.jpg").read_bytes(), "image/jpeg")},
    )
    assert r3.status_code == 200
    c3 = r3.json()
    assert c3["status"] == "NEEDS_INFO"
    assert c3["decision"]["message_kind"] == "ASK_WEIGHT"
    assert c3["settlement"] is None
    assert "4180" in c3["messages"][0]["text"] and "4120" in c3["messages"][0]["text"]

    # --- C4: High moisture 15.2% -> HELD (Q_MOISTURE_REJECT), zero settlement ---
    c4_dir = Path("data/fixtures/c4")
    r4 = client.post(
        "/cases",
        data={"sender_phone": "9826011014", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c4_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c4_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    )
    assert r4.status_code == 200
    c4 = r4.json()
    assert c4["status"] == "HELD"
    assert c4["decision"]["message_kind"] == "HOLD_MOISTURE"
    assert "Q_MOISTURE_REJECT" in c4["decision"]["rules_fired"]
    assert c4["settlement"] is None

    # Verify detail timeline endpoint + authenticated upload access + CSV export
    detail = client.get(f"/cases/{cid}", headers=auth)
    assert detail.status_code == 200
    assert len(detail.json()["events"]) >= 5
    slip_url = c1["slip_image_url"]
    assert client.get(slip_url).status_code == 401
    assert client.get(slip_url, headers=auth).status_code == 200
    csv_resp = client.get(f"/cases/{cid}/export.csv", headers=auth)
    assert csv_resp.status_code == 200
    assert "NET_PAYABLE" not in csv_resp.text  # contains GROSS + rule lines
    assert "ADV_PRINCIPAL_A-0912" in csv_resp.text and "118351.70" in csv_resp.text


def test_stateful_advance_recovery_and_concurrent_advance_conflict(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    c1_dir = Path("data/fixtures/c1")

    # Submit TWO pending lots for F017 while A-0912 is still open
    r_a = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()
    r_b = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()

    assert Decimal(r_a["settlement"]["net_payable"]) == Decimal("118351.70")
    assert Decimal(r_b["settlement"]["net_payable"]) == Decimal("118351.70")

    # Approve A -> recovers A-0912 atomically
    ap_a = client.post(f"/cases/{r_a['case_id']}/approve", headers=auth)
    assert ap_a.status_code == 200
    assert ap_a.json()["status"] == "PAID"

    # Approving B (which still contains A-0912) MUST fail with 409 Conflict instead of double-charging
    ap_b = client.post(f"/cases/{r_b['case_id']}/approve", headers=auth)
    assert ap_b.status_code == 409

    # Submitting a NEW lot for F017 after A-0912 is recovered yields full settlement without A-0912 (128806.70)
    r_c = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()
    assert r_c["status"] == "PENDING_APPROVAL"
    assert Decimal(r_c["settlement"]["net_payable"]) == Decimal("128806.70")


def test_reply_and_munim_resolve_close_needs_info_loop(isolated_env: TestClient, tmp_path: Path):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    c3_dir = Path("data/fixtures/c3")

    # C3 -> NEEDS_INFO (ASK_WEIGHT: 4180 vs 4120)
    r3 = client.post(
        "/cases",
        data={"sender_phone": "9826011013", "text": "parchi bhej raha hoon", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", (c3_dir / "slip.jpg").read_bytes(), "image/jpeg")},
    ).json()
    assert r3["status"] == "NEEDS_INFO"

    # Farmer replies "4180" -> resolves into PENDING_APPROVAL via /reply!
    rep = client.post(f"/cases/{r3['case_id']}/reply", data={"text": "4180", "received_at": "2026-12-03"})
    assert rep.status_code == 200, rep.text
    resolved = rep.json()
    assert resolved["status"] == "PENDING_APPROVAL"
    # Raw OCR slip stays immutable while resolved_overrides carries the verified weight
    assert resolved["slip"]["net_kg"] == 4120
    assert resolved["resolved_overrides"]["net_kg"] == 4180
    assert Decimal(resolved["settlement"]["net_payable"]) > Decimal("0")

    # Also test munim manual resolve endpoint on C3
    r3b = client.post(
        "/cases",
        data={"sender_phone": "9826011013", "text": "parchi bhej raha hoon", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", (c3_dir / "slip.jpg").read_bytes(), "image/jpeg")},
    ).json()
    m_res = client.post(
        f"/cases/{r3b['case_id']}/resolve",
        json={"decided_by": "munim-1", "note": "confirmed on phone", "net_kg": 4180, "variety_code": "W-SHA-A"},
        headers=auth,
    )
    assert m_res.status_code == 200
    assert m_res.json()["status"] == "PENDING_APPROVAL"


def test_security_hardening_and_deep_health(isolated_env: TestClient, monkeypatch: pytest.MonkeyPatch):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}

    # Deep health
    dh = client.get("/health?deep=1")
    assert dh.status_code == 200
    assert dh.json()["checks"] == {"db": True, "rate_pdf": True, "uploads_dir": True}

    # Fail-closed when DEMO_MODE=0 and MUNIM_API_TOKEN is insecure default
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("MUNIM_API_TOKEN", "dev-munim-secret")
    assert client.get("/cases", headers={"Authorization": "Bearer dev-munim-secret"}).status_code == 503
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("MUNIM_API_TOKEN", "test-secret-token")

    # HMAC webhook check when INTAKE_HMAC_SECRET is set
    monkeypatch.setenv("INTAKE_HMAC_SECRET", "whsec_test")
    assert client.post("/cases", data={"sender_phone": "9826012345", "text": "hi"}).status_code == 401
    sig = "sha256=" + hmac.new(b"whsec_test", b"9826012345|katauti zyada kaati hai, kya kya kata?", hashlib.sha256).hexdigest()
    ok_hmac = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "text": "katauti zyada kaati hai, kya kya kata?"},
        headers={"X-Hub-Signature-256": sig},
    )
    assert ok_hmac.status_code == 200
    monkeypatch.delenv("INTAKE_HMAC_SECRET", raising=False)

    # Rate limit enforcement
    monkeypatch.setenv("RATE_LIMIT_RPM", "1")
    import api.main as api_mod
    api_mod._RATE_BUCKETS.clear()
    assert client.post("/cases", data={"sender_phone": "9826012345", "text": "katauti zyada kaati hai, kya kya kata?"}).status_code == 200
    assert client.post("/cases", data={"sender_phone": "9826012345", "text": "katauti zyada kaati hai, kya kya kata?"}).status_code == 429
    monkeypatch.setenv("RATE_LIMIT_RPM", "120")


def test_explain_mismatch_ask_lot_advance_and_devanagari_ner(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    cache_dir = Path(os.environ["SIE_CACHE_DIR"])

    # Seed cache for extra texts used in edge-case tests
    adv_text = "मुझे बीस हज़ार रुपये पेशगी चाहिए"
    spoof_text = "नमस्ते मैं सुरेश शर्मा बोल रहा हूँ"
    for txt, ents in [(adv_text, []), (spoof_text, [])]:
        _seed_cache_entry(cache_dir, "emb", "bge-m3", json.dumps([[txt], True], ensure_ascii=False).encode(), [_fake_vec(txt)])
        from engine.numerals_hi import normalize_text
        _seed_cache_entry(
            cache_dir, "ner", "gliner-multi",
            json.dumps([normalize_text(txt), ["person", "wheat_variety", "quantity", "money"]], ensure_ascii=False).encode(),
            ents,
        )
    # Seed farmer query for Suresh Sharma ("सुरेश शर्मा") extracted by Devanagari fallback
    f_docs, _ = build_farmer_docs()
    fq = "सुरेश शर्मा"
    _seed_cache_entry(cache_dir, "emb", "bge-m3", json.dumps([[fq], True], ensure_ascii=False).encode(), [_fake_vec(fq)])
    qv = _fake_vec(fq)
    sims = sorted(((sum(a * b for a, b in zip(qv, _fake_vec(doc))), k) for k, doc in f_docs.items()), reverse=True)
    top5 = {k: f_docs[k] for _s, k in sims[:5]}
    scores = [{"item_id": "F001", "score": 0.96, "rank": 0}] + [
        {"item_id": k, "score": 0.25, "rank": i + 1} for i, k in enumerate([x for x in top5 if x != "F001"])
    ]
    _seed_cache_entry(
        cache_dir, "rerank", "r3-rerank-0.6b",
        json.dumps([fq, sorted(top5.items())], ensure_ascii=False).encode(),
        scores,
    )

    # 1. Advance request returns HELD + ADVANCE_STATUS with open balance
    adv_r = client.post("/cases", data={"sender_phone": "9826012345", "text": adv_text})
    assert adv_r.status_code == 200
    assert adv_r.json()["decision"]["message_kind"] == "ADVANCE_STATUS"
    assert "10,000.00" in adv_r.json()["messages"][0]["text"]

    # 2. Devanagari fallback detects Suresh Sharma on Ramesh Patel's phone -> ASK_IDENTITY
    spoof_r = client.post("/cases", data={"sender_phone": "9826012345", "text": spoof_text})
    assert spoof_r.status_code == 200
    assert spoof_r.json()["farmer"]["outcome"] == "ambiguous"

    # 3. Multiple PAID lots within 7 days -> ASK_LOT; tampered stored net -> MUNIM_FLAG
    import api.main as api_mod
    from engine.decide import build_paid_message
    from engine.payments import pay
    from engine.schemas import CaseOutput, Match, Settlement, SlipFields, Status, VoiceFacts
    from datetime import date

    store = api_mod.get_store()
    for idx, slip_no in enumerate(("KT-99001", "KT-99002")):
        s = Settlement(
            rate_row_id="W-SHA-A", rate_per_qtl=Decimal("3150.00"),
            net_qtl=Decimal("10.00"), gross_value=Decimal("31500.00"), lines=[],
            net_payable=Decimal("31500.00"),
        )
        case = CaseOutput(
            case_id=f"MULTI-{idx}", status=Status.PENDING_APPROVAL, sender_phone="9826011018",
            rules_version="rules-v1",
            slip=SlipFields(slip_no=slip_no, date=date(2026, 12, 3), net_kg=1000, moisture_pct=Decimal("11.0")),
            farmer=Match(kind="farmer", chosen_id="F018", confidence=1.0, method="phone", outcome="accepted"),
            variety=Match(kind="variety", chosen_id="W-SHA-A", confidence=0.95, method="dense+rerank", outcome="accepted"),
            settlement=s,
            voice=VoiceFacts(transcript="test", source="text", detected_lang="hi", intent="submit_lot"),
        )
        store.save_case(case)
        store.approve_case(case.case_id, "m1", "", lambda c: pay(c.case_id, c.settlement.net_payable, c.case_id), build_paid_message)

    ask_lot = client.post("/cases", data={"sender_phone": "9826011018", "text": "katauti zyada kaati hai, kya kya kata?"})
    assert ask_lot.status_code == 200
    assert ask_lot.json()["status"] == "NEEDS_INFO"
    assert ask_lot.json()["decision"]["message_kind"] == "ASK_LOT"

    # Tamper stored net_payable on MULTI-0 for F016 and trigger EXPLAIN -> MUNIM_FLAG
    bad_s = Settlement(
        rate_row_id="W-SHA-A", rate_per_qtl=Decimal("3150.00"),
        net_qtl=Decimal("10.00"), gross_value=Decimal("31500.00"), lines=[],
        net_payable=Decimal("99999.00"),
    )
    bad_case = CaseOutput(
        case_id="TAMPERED-1", status=Status.PAID, sender_phone="9826011016",
        rules_version="rules-v1",
        slip=SlipFields(slip_no="KT-88888", date=date(2026, 12, 3), net_kg=1000, moisture_pct=Decimal("11.0")),
        farmer=Match(kind="farmer", chosen_id="F016", confidence=1.0, method="phone", outcome="accepted"),
        variety=Match(kind="variety", chosen_id="W-SHA-A", confidence=0.95, method="dense+rerank", outcome="accepted"),
        settlement=bad_s,
        voice=VoiceFacts(transcript="test", source="text", detected_lang="hi", intent="submit_lot"),
    )
    store.save_case(bad_case)
    flagged = client.post("/cases", data={"sender_phone": "9826011016", "text": "katauti zyada kaati hai, kya kya kata?"})
    assert flagged.status_code == 200
    assert flagged.json()["status"] == "HELD"
    assert flagged.json()["decision"]["message_kind"] == "MUNIM_FLAG"
    assert flagged.json()["messages"][0]["to"] == "munim"
