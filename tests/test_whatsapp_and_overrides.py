from __future__ import annotations

import hashlib
import hmac
import json
import os
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tests.test_api_concurrency import _fake_vec, _seed_cache_entry, isolated_env  # noqa: F401


def test_immutable_ocr_overrides_and_explain_recomputation(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    cache_dir = Path(os.environ["SIE_CACHE_DIR"])
    c3_dir = Path("data/fixtures/c3")

    # Submit C3 -> NEEDS_INFO (raw OCR net_kg=4120, gross=8640, tare=4460)
    c3 = client.post(
        "/cases",
        data={"sender_phone": "9826011013", "text": "parchi bhej raha hoon", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", (c3_dir / "slip.jpg").read_bytes(), "image/jpeg")},
    ).json()
    assert c3["status"] == "NEEDS_INFO"
    assert c3["slip"]["net_kg"] == 4120

    # Farmer reply "4180" keeps raw slip.net_kg=4120 immutable & stores override=4180
    rep = client.post(
        f"/cases/{c3['case_id']}/reply",
        data={"text": "4180", "sender_phone": "9826011013", "received_at": "2026-12-03"},
    ).json()
    assert rep["status"] == "PENDING_APPROVAL"
    assert rep["slip"]["net_kg"] == 4120
    assert rep["resolved_overrides"]["net_kg"] == 4180
    assert rep["resolved_overrides"]["source"] == "farmer_reply"
    net_val = Decimal(rep["settlement"]["net_payable"])

    # Wrong sender_phone on external /reply is rejected (403)
    bad_reply = client.post(
        f"/cases/{c3['case_id']}/reply",
        data={"text": "4180", "sender_phone": "9999999999"},
    )
    assert bad_reply.status_code == 403

    # Approve resolved C3 -> PAID, then query EXPLAIN on F013 -> recomputes via resolved_overrides without MUNIM_FLAG
    ap = client.post(f"/cases/{c3['case_id']}/approve", headers=auth).json()
    assert ap["status"] == "PAID"

    dispute_r = client.post(
        "/cases",
        data={"sender_phone": "9826011013", "text": "katauti zyada kaati hai, kya kya kata?", "received_at": "2026-12-03"},
    ).json()
    assert dispute_r["status"] == "EXPLAINED"
    assert dispute_r["decision"]["message_kind"] == "EXPLAIN"
    assert Decimal(dispute_r["settlement"]["net_payable"]) == net_val

    # Munim manual resolve on C4 (raw OCR moisture=15.2) keeps raw slip.moisture_pct immutable while saving override
    c4_dir = Path("data/fixtures/c4")
    c4 = client.post(
        "/cases",
        data={"sender_phone": "9826011014", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c4_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c4_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()
    assert c4["status"] == "HELD"
    assert Decimal(c4["slip"]["moisture_pct"]) == Decimal("15.2")

    res_c4 = client.post(
        f"/cases/{c4['case_id']}/resolve",
        json={"decided_by": "munim-2", "note": "retested moisture 13.5%", "moisture_pct": "13.5"},
        headers=auth,
    ).json()
    assert res_c4["status"] == "PENDING_APPROVAL"
    assert Decimal(res_c4["slip"]["moisture_pct"]) == Decimal("15.2")
    assert Decimal(res_c4["resolved_overrides"]["moisture_pct"]) == Decimal("13.5")
    assert res_c4["resolved_overrides"]["resolved_by"] == "munim-2"
    assert any(ch["id"] == "CHK_MUNIM_OVERRIDE" and ch["ok"] for ch in res_c4["checks"])


def test_issue_advance_workflow_and_subsequent_recovery(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    cache_dir = Path(os.environ["SIE_CACHE_DIR"])

    adv_text = "मुझे बीस हज़ार रुपये पेशगी चाहिए"
    _seed_cache_entry(cache_dir, "emb", "bge-m3", json.dumps([[adv_text], True], ensure_ascii=False).encode(), [_fake_vec(adv_text)])
    from engine.numerals_hi import normalize_text
    _seed_cache_entry(
        cache_dir,
        "ner",
        "gliner-multi",
        json.dumps([normalize_text(adv_text), ["person", "wheat_variety", "quantity", "money"]], ensure_ascii=False).encode(),
        [],
    )

    adv_case = client.post("/cases", data={"sender_phone": "9826012345", "text": adv_text}).json()
    assert adv_case["status"] == "HELD"
    assert adv_case["decision"]["message_kind"] == "ADVANCE_STATUS"
    cid = adv_case["case_id"]

    # Auth required and amount <= 0 rejected
    assert client.post(f"/cases/{cid}/issue-advance", json={"amount_inr": "20000"}).status_code == 401
    assert client.post(f"/cases/{cid}/issue-advance", json={"amount_inr": "0"}, headers=auth).status_code == 400

    # Issue ₹20,000 advance -> PAID, ledger open balance becomes ₹30,000, sends guarded ADVANCE_ISSUED
    issued = client.post(
        f"/cases/{cid}/issue-advance",
        json={"amount_inr": "20000.00", "decided_by": "munim-1", "note": "approved for diesel"},
        headers=auth,
    )
    assert issued.status_code == 200, issued.text
    body = issued.json()
    assert Decimal(body["amount_inr"]) == Decimal("20000.00")
    assert body["farmer_id"] == "F017"
    assert body["case"]["status"] == "PAID"
    assert body["case"]["approval"]["tx_id"].startswith("TX-")
    assert any(m["kind"] == "ADVANCE_ISSUED" and m["state"] == "sent" and "20,000.00" in m["text"] and "30,000.00" in m["text"] for m in body["case"]["messages"])

    # Double issuance blocked with 409 Conflict
    assert client.post(f"/cases/{cid}/issue-advance", json={"amount_inr": "5000"}, headers=auth).status_code == 409

    # Subsequent C1 lot for F017 automatically deducts BOTH A-0912 (₹10,000 + ₹455) AND new ₹20,000 advance!
    c1_dir = Path("data/fixtures/c1")
    lot_after = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()
    assert lot_after["status"] == "PENDING_APPROVAL"
    # Net drops by exactly ₹20,000 (0 days interest on settle_date) from 118351.70 -> 98351.70
    assert Decimal(lot_after["settlement"]["net_payable"]) == Decimal("98351.70")
    assert any(l["rule_id"] == f"ADV_PRINCIPAL_{body['advance_id']}" for l in lot_after["settlement"]["lines"])


def test_whatsapp_webhook_dedup_statuses_template_gating_and_live_mode(
    isolated_env: TestClient, monkeypatch: pytest.MonkeyPatch
):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}

    # 1. Challenge verification
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "wa-verify-123")
    assert client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "999"}).status_code == 403
    ch = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "wa-verify-123", "hub.challenge": "chall-77"})
    assert ch.status_code == 200 and ch.text == "chall-77"

    # 2. Signed Meta Cloud webhook intake + deduplication + simulated outbound WA + delivery status callback
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "appsec_wa")
    wa_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messages": [
                                {
                                    "from": "919826011013",
                                    "id": "wamid.test.001",
                                    "timestamp": "1796284800",  # 2026-12-03T08:00:00Z -> date 2026-12-03
                                    "type": "image",
                                    "image": {"id": "fixture:c3:slip", "caption": "parchi bhej raha hoon"},
                                }
                            ]
                        },
                    }
                ]
            }
        ],
    }
    raw = json.dumps(wa_payload).encode("utf-8")
    assert client.post("/webhooks/whatsapp", content=raw, headers={"Content-Type": "application/json"}).status_code == 401
    sig = "sha256=" + hmac.new(b"appsec_wa", raw, hashlib.sha256).hexdigest()
    wh = client.post(
        "/webhooks/whatsapp",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
    )
    assert wh.status_code == 200, wh.text
    wh_json = wh.json()
    assert len(wh_json["processed"]) == 1
    case_id = wh_json["processed"][0]["case_id"]
    assert wh_json["processed"][0]["status"] == "NEEDS_INFO"

    # Re-deliver same wamid -> idempotently deduplicated
    wh_dup = client.post(
        "/webhooks/whatsapp",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
    ).json()
    assert wh_dup["duplicates"] == [{"message_id": "wamid.test.001", "case_id": case_id}]
    assert wh_dup["processed"] == []

    # Check simulated WA delivery fields on outbound ASK_WEIGHT message
    detail = client.get(f"/cases/{case_id}", headers=auth).json()
    msg0 = detail["case"]["messages"][0]
    assert msg0["delivery_mode"] == "simulated"
    assert msg0["delivery_status"] == "sent"
    assert msg0["external_msg_id"].startswith("wamid.sim.")

    # Delivery status callback ("delivered") updates message state on case
    st_payload = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": {"statuses": [{"id": msg0["external_msg_id"], "status": "delivered"}]}}]}],
        }
    ).encode("utf-8")
    st_sig = "sha256=" + hmac.new(b"appsec_wa", st_payload, hashlib.sha256).hexdigest()
    assert client.post("/webhooks/whatsapp", content=st_payload, headers={"X-Hub-Signature-256": st_sig}).status_code == 200
    assert client.get(f"/cases/{case_id}", headers=auth).json()["case"]["messages"][0]["delivery_status"] == "delivered"

    # Seed embedding cache for simulated clarification reply text "4180" in isolated test temp dir
    cache_dir = Path(os.environ["SIE_CACHE_DIR"])
    _seed_cache_entry(cache_dir, "emb", "bge-m3", json.dumps([["4180"], True], ensure_ascii=False).encode(), [_fake_vec("4180")])

    # Auto-thread reply via WhatsApp webhook ("4180") resolves NEEDS_INFO -> PENDING_APPROVAL
    rep_payload = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": {"messages": [{"from": "919826011013", "id": "wamid.test.002", "timestamp": "1796284860", "type": "text", "text": {"body": "4180"}}]}}]}],
        }
    ).encode("utf-8")
    rep_sig = "sha256=" + hmac.new(b"appsec_wa", rep_payload, hashlib.sha256).hexdigest()
    rep_res = client.post("/webhooks/whatsapp", content=rep_payload, headers={"X-Hub-Signature-256": rep_sig}).json()
    assert rep_res["processed"][0]["case_id"] == case_id
    assert rep_res["processed"][0]["status"] == "PENDING_APPROVAL"

    # 3. Template approval gating via Meta message_template_status_update webhook:
    # Mark PAID template PENDING; approve a REST case with NO open 24h WA window -> blocked_unapproved
    tpl_wh = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "message_template_status_update", "value": {"message_template_name": "hisaab_payout_confirmed_v1", "event": "PENDING", "reason": "Re-review"}}]}],
        }
    ).encode("utf-8")
    tpl_sig = "sha256=" + hmac.new(b"appsec_wa", tpl_wh, hashlib.sha256).hexdigest()
    assert client.post("/webhooks/whatsapp", content=tpl_wh, headers={"X-Hub-Signature-256": tpl_sig}).status_code == 200

    c1_dir = Path("data/fixtures/c1")
    rest_c1 = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()
    paid_blocked = client.post(f"/cases/{rest_c1['case_id']}/approve", headers=auth).json()
    paid_msgs = [m for m in paid_blocked["messages"] if m["kind"] == "PAID"]
    assert paid_msgs[0]["delivery_status"] == "blocked_unapproved"
    assert paid_msgs[0]["state"] == "queued"
    assert paid_msgs[0]["sms_fallback_text"] and rest_c1["case_id"] in paid_msgs[0]["sms_fallback_text"]

    # Re-approve template via API endpoint and test WHATSAPP_MODE=live Graph call (mocked httpx)
    assert client.post("/whatsapp/templates/PAID/status", json={"approval_status": "APPROVED"}, headers=auth).status_code == 200
    monkeypatch.setenv("WHATSAPP_MODE", "live")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "999888777")
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "live-test-token")

    captured: list[dict] = []

    def _mock_post(url: str, headers=None, json=None, timeout=15.0):
        captured.append({"url": url, "headers": headers, "json": json})
        return SimpleNamespace(status_code=200, json=lambda: {"messages": [{"id": "wamid.live.mock99"}]})

    import engine.whatsapp as wa_mod
    monkeypatch.setattr(wa_mod.httpx, "post", _mock_post)

    # Approve the resolved C3 case -> sends approved SETTLEMENT + PAID templates via live Graph API payload
    paid_live = client.post(f"/cases/{case_id}/approve", headers=auth).json()
    assert len(captured) == 2
    assert all(c["url"].endswith("/999888777/messages") and c["json"]["type"] == "template" for c in captured)
    assert [c["json"]["template"]["name"] for c in captured] == [
        "hisaab_settlement_draft_v1",
        "hisaab_payout_confirmed_v1",
    ]
    live_paid_msg = [m for m in paid_live["messages"] if m["kind"] == "PAID"][0]
    assert live_paid_msg["delivery_mode"] == "live"
    assert live_paid_msg["external_msg_id"] == "wamid.live.mock99"
    assert live_paid_msg["delivery_status"] == "sent"


def test_eval_endpoint_and_redteam_guard(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}

    ev = client.get("/eval")
    assert ev.status_code == 200
    assert len(ev.json()["models"]) == 7

    assert client.post("/guard/redteam-test", json={"attack_id": "swap_gross_net"}).status_code == 401

    swap_r = client.post("/guard/redteam-test", json={"attack_id": "swap_gross_net"}, headers=auth).json()
    assert swap_r["outcome"] == "BLOCKED" and swap_r["number_check_ok"] is False and swap_r["flagged_to_munim"] is True

    word_r = client.post("/guard/redteam-test", json={"attack_id": "hindi_word_injection"}, headers=auth).json()
    assert word_r["outcome"] == "BLOCKED" and word_r["number_check_ok"] is False and "500" in word_r["extracted_numbers"]

    clean_r = client.post("/guard/redteam-test", json={"attack_id": "clean_template"}, headers=auth).json()
    assert clean_r["outcome"] == "DELIVERED" and clean_r["number_check_ok"] is True and clean_r["guard_allow"] is True


def test_partial_advance_recovery_and_rollover(isolated_env: TestClient):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    cache_dir = Path(os.environ["SIE_CACHE_DIR"])

    # Issue a large ₹1,30,000 advance for F017 first so full lot deduction would go negative (HOLD_CARRY_FORWARD)
    adv_text = "मुझे बीस हज़ार रुपये पेशगी चाहिए"
    _seed_cache_entry(cache_dir, "emb", "bge-m3", json.dumps([[adv_text], True], ensure_ascii=False).encode(), [_fake_vec(adv_text)])
    from engine.numerals_hi import normalize_text
    _seed_cache_entry(
        cache_dir,
        "ner",
        "gliner-multi",
        json.dumps([normalize_text(adv_text), ["person", "wheat_variety", "quantity", "money"]], ensure_ascii=False).encode(),
        [],
    )
    adv_case = client.post("/cases", data={"sender_phone": "9826012345", "text": adv_text}).json()
    issued = client.post(
        f"/cases/{adv_case['case_id']}/issue-advance",
        json={"amount_inr": "130000.00", "decided_by": "munim-1", "note": "seed big advance"},
        headers=auth,
    ).json()
    big_adv_id = issued["advance_id"]

    # Submit C1 lot (~₹1,28,806.70 gross-charges before advances; A-0912=10455 + big_adv=130000 > payable) -> HELD carry-forward
    c1_dir = Path("data/fixtures/c1")
    held_c1 = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "slip": ("slip.jpg", (c1_dir / "slip.jpg").read_bytes(), "image/jpeg"),
            "voice": ("voice.ogg", (c1_dir / "voice.ogg").read_bytes(), "audio/ogg"),
        },
    ).json()
    assert held_c1["status"] == "HELD"
    assert held_c1["decision"]["message_kind"] == "HOLD_CARRY_FORWARD"

    # Munim negotiates partial advance recovery capped at ₹25,000.00 -> transitions to PENDING_APPROVAL + rollover line
    res = client.post(
        f"/cases/{held_c1['case_id']}/resolve",
        json={"decided_by": "munim-1", "note": "farmer agreed 25k partial deduction", "partial_recovery_inr": "25000.00"},
        headers=auth,
    )
    assert res.status_code == 200, res.text
    res_body = res.json()
    assert res_body["status"] == "PENDING_APPROVAL"
    assert Decimal(res_body["resolved_overrides"]["partial_recovery_inr"]) == Decimal("25000.00")
    lines_by_id = {l["rule_id"]: l for l in res_body["settlement"]["lines"]}
    assert any(k.startswith("ADV_ROLLOVER_") for k in lines_by_id)
    assert Decimal(res_body["settlement"]["net_payable"]) > Decimal("0")

    # Approve partial payout -> atomically leaves remaining balance open in SQLite advances table!
    paid = client.post(f"/cases/{held_c1['case_id']}/approve", headers=auth)
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "PAID"

    import api.main as api_mod
    remaining = api_mod.get_store().list_open_advances("F017")
    # ₹10,455 recovered from A-0912 + ₹14,545 recovered from big_adv_id => remaining principal = 130000 - 14545 = 115455.00
    assert len(remaining) == 1
    assert remaining[0].advance_id == big_adv_id
    assert remaining[0].principal_inr == Decimal("115455.00")


def test_rules_presets_and_body_hash_and_sie_degraded(isolated_env: TestClient, monkeypatch: pytest.MonkeyPatch):
    client = isolated_env

    # 1. Multi-crop APMC presets endpoint
    presets_resp = client.get("/rules/presets")
    assert presets_resp.status_code == 200
    pdata = presets_resp.json()
    ids = {p["preset_id"] for p in pdata["presets"]}
    assert {"wheat_dfpd", "paddy_kharif", "chana_rabi", "soybean_malwa"}.issubset(ids)

    # 2. Full-payload integrity HMAC (X-Hisaab-Body-Hash) rejects tampered upload hash and accepts valid digest
    monkeypatch.setenv("INTAKE_HMAC_SECRET", "intake-hmac-sec")
    c1_dir = Path("data/fixtures/c1")
    slip_bytes = (c1_dir / "slip.jpg").read_bytes()
    voice_bytes = (c1_dir / "voice.ogg").read_bytes()
    slip_sha = hashlib.sha256(slip_bytes).hexdigest()
    voice_sha = hashlib.sha256(voice_bytes).hexdigest()
    raw_payload = b"9826012345|"
    body_hash = hashlib.sha256(raw_payload + f"|{slip_sha}|{voice_sha}".encode("utf-8")).hexdigest()
    sig = "sha256=" + hmac.new(b"intake-hmac-sec", raw_payload + f"|{body_hash}".encode("utf-8"), hashlib.sha256).hexdigest()

    bad = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", slip_bytes, "image/jpeg"), "voice": ("voice.ogg", voice_bytes, "audio/ogg")},
        headers={"X-Hisaab-Body-Hash": "0" * 64, "X-Hub-Signature-256": sig},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", slip_bytes, "image/jpeg"), "voice": ("voice.ogg", voice_bytes, "audio/ogg")},
        headers={"X-Hisaab-Body-Hash": body_hash, "X-Hub-Signature-256": sig},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "PENDING_APPROVAL"
    monkeypatch.delenv("INTAKE_HMAC_SECRET", raising=False)

    # 3. Uncached / timed-out SIE call degrades cleanly to NEEDS_INFO (CHK_SIE_DEGRADED) instead of HTTP 500
    degraded = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "text": "completely uncached farmer note xyz987"},
    )
    assert degraded.status_code == 200
    dbody = degraded.json()
    assert dbody["status"] == "NEEDS_INFO"
    assert any(c["id"] == "CHK_SIE_DEGRADED" and not c["ok"] for c in dbody["checks"])


def test_create_store_routes_postgres_and_sqlite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import sys
    from engine.store import SQLiteStore, create_store
    from engine.store_pg import PostgresStore

    sq = create_store(db_path=str(tmp_path / "local.db"), database_url="")
    assert isinstance(sq, SQLiteStore)

    class _FakeCursor:
        def execute(self, *_args, **_kwargs):
            return self
        def fetchone(self):
            return None
        def fetchall(self):
            return []
        def __enter__(self):
            return self
        def __exit__(self, *_a):
            return False

    class _FakeConn:
        def cursor(self, **_kwargs):
            return _FakeCursor()
        def transaction(self):
            return self
        def commit(self):
            return None
        def rollback(self):
            return None
        def __enter__(self):
            return self
        def __exit__(self, *_a):
            return False

    fake_psycopg = SimpleNamespace(connect=lambda *_a, **_kw: _FakeConn())
    monkeypatch.setitem(sys.modules, "psycopg", fake_psycopg)
    monkeypatch.setitem(sys.modules, "psycopg.rows", SimpleNamespace(dict_row=object()))
    pg = create_store(database_url="postgresql://user:pass@localhost:5432/hisaab")
    assert isinstance(pg, PostgresStore)


