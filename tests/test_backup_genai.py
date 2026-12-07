from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from engine.messages import render_message
from tests.test_api_concurrency import isolated_env  # noqa: F401


def test_genai_gemini_backup_end_to_end_and_health(
    isolated_env: TestClient, monkeypatch: pytest.MonkeyPatch
):
    client = isolated_env
    auth = {"Authorization": "Bearer test-secret-token"}
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GENAI_BACKUP_ON_CACHE_MISS", "1")

    h = client.get("/health").json()
    assert h["backup_provider"] == "gemini"

    calls: list[str] = []

    def _fake_gemini_post(url: str, params=None, json=None, **_kwargs):
        assert "generativelanguage.googleapis.com" in url
        parts = (json or {}).get("contents", [{}])[0].get("parts", [])
        prompt_text = str(parts[0].get("text", "")) if parts else ""
        calls.append(prompt_text[:40])

        if "Transcribe this Indian agricultural" in prompt_text:
            text_out = "नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ।"
        elif "weighbridge kanta parchi slip photo" in prompt_text:
            text_out = (
                "Slip No: KT-20499\n"
                "Date: 2026-12-03\n"
                "Vehicle: MP-37-GA-4412\n"
                "Commodity: WHT SHARBATI FAQ\n"
                "Gross Wt: 9340 kg\n"
                "Tare Wt: 5160 kg\n"
                "Net Wt: 4180 kg\n"
                "Moisture: 11.6 %"
            )
        elif "Select the single best matching" in prompt_text:
            text_out = '{"chosen_id": "W-SHA-A", "confidence": 0.89}'
        elif "Classify this Indian grain mandi message" in prompt_text:
            text_out = '{"intent": "submit_lot", "confidence": 0.91}'
        elif "strict safety classifier" in prompt_text:
            text_out = "Safety: Safe"
        else:
            text_out = "Safety: Safe"

        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"candidates": [{"content": {"parts": [{"text": text_out}]}}]},
        )

    import engine.backup_genai as bg_mod
    monkeypatch.setattr(bg_mod.httpx, "post", _fake_gemini_post)

    # Fresh payload (not pre-seeded in isolated_env's SIE cache!) triggers Gemini backup cascade cleanly
    fresh_voice = b"OggS-brand-new-voice-payload-123"
    fresh_slip = Path("data/fixtures/c1/slip.jpg").read_bytes() + b"\x00fresh"
    resp = client.post(
        "/cases",
        data={"sender_phone": "9826012345", "received_at": "2026-12-03"},
        files={
            "voice": ("voice.ogg", fresh_voice, "audio/ogg"),
            "slip": ("slip.jpg", fresh_slip, "image/jpeg"),
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "PENDING_APPROVAL"
    assert body["settlement"]["net_payable"] == "118351.70"
    assert calls, "Expected Gemini backup endpoints to be invoked on SIE cache miss"

    detail = client.get(f"/cases/{body['case_id']}", headers=auth).json()
    perc_ev = [e for e in detail["events"] if e["kind"] == "PERCEPTION_DONE"][0]
    assert perc_ev["data"]["providers"]["asr"] == "backup_gemini"
    assert perc_ev["data"]["providers"]["ocr"] == "backup_gemini"


def test_genai_poisoned_ocr_and_tampered_numbers_still_fail_closed(
    isolated_env: TestClient, monkeypatch: pytest.MonkeyPatch
):
    client = isolated_env
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GENAI_BACKUP_ON_CACHE_MISS", "1")

    # Gemini Vision returns mismatched net weight (4120 instead of 4180)
    def _poisoned_ocr(url: str, params=None, json=None, **_kwargs):
        parts = (json or {}).get("contents", [{}])[0].get("parts", [])
        prompt_text = str(parts[0].get("text", "")) if parts else ""
        if "weighbridge kanta parchi" in prompt_text:
            out = (
                "Slip No: KT-20500\nDate: 2026-12-03\nCommodity: WHT SHARBATI FAQ\n"
                "Gross Wt: 8640 kg\nTare Wt: 4460 kg\nNet Wt: 4120 kg\nMoisture: 11.8 %"
            )
        elif "Classify this Indian grain mandi" in prompt_text:
            out = '{"intent": "submit_lot", "confidence": 0.90}'
        elif "Select the single best matching" in prompt_text:
            out = '{"chosen_id": "W-SHA-A", "confidence": 0.90}'
        else:
            out = "Safety: Safe"
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"candidates": [{"content": {"parts": [{"text": out}]}}]},
        )

    import engine.backup_genai as bg_mod
    monkeypatch.setattr(bg_mod.httpx, "post", _poisoned_ocr)

    resp = client.post(
        "/cases",
        data={"sender_phone": "9826011013", "text": "fresh caption", "received_at": "2026-12-03"},
        files={"slip": ("slip.jpg", b"fresh-bad-slip-bytes", "image/jpeg")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "NEEDS_INFO", f"Got {body['status']} decision={body['decision']} messages={body['messages']}"
    assert body["decision"]["message_kind"] == "ASK_WEIGHT"
    assert body["settlement"] is None

    # Even if backup moderation returns Safe, deterministic number_check blocks fabricated amounts
    from decimal import Decimal
    msg = render_message(
        kind="PAID",
        lang="hi",
        params={"farmer_name": "रमेश पटेल", "slip_no": "KT-20500", "net_inr": "999,999.00", "tx_id": "TX-1"},
        allowed_numbers={Decimal("118351.70")},
        required_numbers={Decimal("118351.70")},
        run_guard=True,
    )
    assert msg.number_check_ok is False
    assert msg.state == "blocked"


def test_asr_cascade_prefers_sarvam_then_groq_when_configured(monkeypatch: pytest.MonkeyPatch):
    from engine.backup_genai import backup_transcribe, drain_provider_trace

    def _mock_post(url: str, **_kwargs):
        if "api.sarvam.ai" in url:
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: {"transcript": "सार्वम हिंदी"})
        if "api.groq.com" in url:
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: {"text": "ग्रोक हिंदी"})
        raise AssertionError(f"Unexpected URL {url}")

    import engine.backup_genai as bg_mod
    monkeypatch.setattr(bg_mod.httpx, "post", _mock_post)

    drain_provider_trace()
    monkeypatch.setenv("SARVAM_API_KEY", "srv-key")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert backup_transcribe(b"ogg", "ogg") == "सार्वम हिंदी"
    assert drain_provider_trace()["asr"] == "backup_sarvam"

    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "grq-key")
    assert backup_transcribe(b"ogg", "ogg") == "ग्रोक हिंदी"
    assert drain_provider_trace()["asr"] == "backup_groq"
