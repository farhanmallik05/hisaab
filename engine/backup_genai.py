"""Fail-closed GenAI & multi-provider backup perception adapter for Hisaab.

Primary perception runs on SIE (whisper-v3-turbo, glm-ocr, docling, gliner-multi,
bge-m3, r3-rerank-0.6b, qwen3guard-4b). When SIE hits quota/rate-limits, outages,
or uncached uploads with backup keys configured, this module supplies:

  - Audio ASR: Sarvam (`saarika:v2.5`), Groq (`whisper-large-v3-turbo`), or Gemini multimodal
  - Slip OCR / PDF markdown: Gemini Vision (or OpenAI-compatible Vision)
  - Intent / Variety / Farmer fallback classification: deterministic token overlap +
    optional structured Gemini choice strictly within enumerated catalog IDs
  - Safety Guard fallback: Gemini / OpenAI-compatible moderation (`Safe`/`Unsafe`)

All monetary math, arithmetic validation (`Gross - Tare = Net`), and `number_check`
remain 100% deterministic Python `Decimal` regardless of which provider runs.
"""

from __future__ import annotations

import base64
import difflib
import json
import os
import re
import threading
from typing import Any

import httpx

_TRACE_TLS = threading.local()

_MIME_AUDIO = {
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
    "mp4": "audio/mp4",
    "webm": "audio/webm",
}
_MIME_IMAGE = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


def record_provider(stage: str, provider: str) -> None:
    buf: dict[str, str] | None = getattr(_TRACE_TLS, "providers", None)
    if buf is None:
        buf = {}
        _TRACE_TLS.providers = buf
    buf[stage] = provider


def drain_provider_trace() -> dict[str, str]:
    buf: dict[str, str] | None = getattr(_TRACE_TLS, "providers", None)
    if not buf:
        return {}
    out = dict(buf)
    buf.clear()
    return out


def _gemini_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def _groq_key() -> str:
    return os.getenv("GROQ_API_KEY", "").strip()


def _sarvam_key() -> str:
    return os.getenv("SARVAM_API_KEY", "").strip()


def _openai_compat_cfg() -> tuple[str, str, str]:
    url = os.getenv("BACKUP_OPENAI_URL", "").strip().rstrip("/")
    key = os.getenv("BACKUP_OPENAI_KEY", "").strip()
    model = os.getenv("BACKUP_OPENAI_MODEL", "gpt-4o-mini").strip()
    return url, key, model


def backup_configured() -> bool:
    mode = os.getenv("BACKUP_PROVIDER", "auto").strip().lower()
    if mode in ("none", "off", "0", "false"):
        return False
    _, compat_key, _ = _openai_compat_cfg()
    return bool(_gemini_key() or _groq_key() or _sarvam_key() or compat_key)


def backup_allowed_on_cache_miss() -> bool:
    if not backup_configured():
        return False
    return os.getenv("GENAI_BACKUP_ON_CACHE_MISS", "1").strip() == "1"


def active_backup_label() -> str:
    mode = os.getenv("BACKUP_PROVIDER", "auto").strip().lower()
    if mode in ("none", "off", "0", "false"):
        return "none"
    parts: list[str] = []
    if _sarvam_key():
        parts.append("sarvam")
    if _groq_key():
        parts.append("groq")
    if _gemini_key():
        parts.append("gemini")
    url, compat_key, _ = _openai_compat_cfg()
    if url and compat_key:
        parts.append("openai_compat")
    return "+".join(parts) if parts else "none"


def _gemini_generate(parts: list[dict[str, Any]], *, json_mode: bool = False, timeout: float = 25.0) -> str:
    key = _gemini_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY not configured")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen_cfg: dict[str, Any] = {"temperature": 0.0, "maxOutputTokens": 1024}
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"
    payload = {"contents": [{"parts": parts}], "generationConfig": gen_cfg}
    resp = httpx.post(
        url,
        params={"key": key},
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    cands = data.get("candidates") or []
    if not cands:
        raise RuntimeError(f"Gemini returned no candidates: {data}")
    res_parts = (cands[0].get("content") or {}).get("parts") or []
    return "".join(str(p.get("text", "")) for p in res_parts).strip()


def _openai_compat_chat(messages: list[dict[str, Any]], *, timeout: float = 25.0) -> str:
    url, key, model = _openai_compat_cfg()
    if not (url and key):
        raise RuntimeError("BACKUP_OPENAI_URL and BACKUP_OPENAI_KEY required")
    resp = httpx.post(
        f"{url}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "messages": messages, "temperature": 0},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    return str(data["choices"][0]["message"]["content"]).strip()


def backup_transcribe(audio_bytes: bytes, fmt: str = "ogg") -> str:
    """Transcribe Hindi/dialect farmer voice note via Sarvam, Groq Whisper, or Gemini."""
    clean_fmt = fmt.lower().lstrip(".") or "ogg"
    asr_pref = os.getenv("ASR_BACKUP_PROVIDER", "auto").strip().lower()

    if asr_pref in ("sarvam", "auto") and _sarvam_key():
        mime = _MIME_AUDIO.get(clean_fmt, "audio/ogg")
        resp = httpx.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": _sarvam_key()},
            data={"model": os.getenv("SARVAM_ASR_MODEL", "saarika:v2.5"), "language_code": "hi-IN"},
            files={"file": (f"voice.{clean_fmt}", audio_bytes, mime)},
            timeout=25.0,
        )
        resp.raise_for_status()
        txt = str(resp.json().get("transcript", "")).strip()
        if txt:
            record_provider("asr", "backup_sarvam")
            return txt

    if asr_pref in ("groq", "auto") and _groq_key():
        mime = _MIME_AUDIO.get(clean_fmt, "audio/ogg")
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {_groq_key()}"},
            data={"model": os.getenv("GROQ_ASR_MODEL", "whisper-large-v3-turbo"), "language": "hi"},
            files={"file": (f"voice.{clean_fmt}", audio_bytes, mime)},
            timeout=25.0,
        )
        resp.raise_for_status()
        txt = str(resp.json().get("text", "")).strip()
        if txt:
            record_provider("asr", "backup_groq")
            return txt

    if _gemini_key():
        mime = _MIME_AUDIO.get(clean_fmt, "audio/ogg")
        prompt = (
            "Transcribe this Indian agricultural mandi voice message verbatim as spoken "
            "in Devanagari Hindi or Hinglish. Preserve numbers exactly. Return only the raw transcript."
        )
        txt = _gemini_generate(
            [
                {"text": prompt},
                {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio_bytes).decode("ascii")}},
            ]
        )
        record_provider("asr", "backup_gemini")
        return txt

    raise RuntimeError("No ASR backup provider configured (set GEMINI_API_KEY, GROQ_API_KEY, or SARVAM_API_KEY)")


def backup_ocr_slip(img_bytes: bytes, fmt: str = "jpeg") -> str:
    """Extract weighbridge slip markdown via Gemini Vision or OpenAI-compatible Vision."""
    clean_fmt = fmt.lower().lstrip(".") or "jpeg"
    mime = _MIME_IMAGE.get(clean_fmt, "image/jpeg")
    b64 = base64.b64encode(img_bytes).decode("ascii")
    prompt = (
        "Extract fields from this Indian mandi weighbridge kanta parchi slip photo as plain "
        "'Key: Value' lines (only keys clearly visible, do NOT calculate or guess unreadable digits):\n"
        "Slip No, Date, Vehicle, Commodity, Gross Wt, Tare Wt, Net Wt, Moisture.\n"
        "Return plain text lines only."
    )

    if _gemini_key():
        md = _gemini_generate([{"text": prompt}, {"inline_data": {"mime_type": mime, "data": b64}}])
        record_provider("ocr", "backup_gemini")
        return md

    url, compat_key, _ = _openai_compat_cfg()
    if url and compat_key:
        md = _openai_compat_chat(
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }
            ]
        )
        record_provider("ocr", "backup_openai_compat")
        return md

    raise RuntimeError("No Vision OCR backup provider configured (set GEMINI_API_KEY or BACKUP_OPENAI_KEY)")


def _lexical_similarity(query: str, target: str) -> float:
    q_low = query.lower().strip()
    t_low = target.lower().strip()
    if not q_low or not t_low:
        return 0.0
    seq = difflib.SequenceMatcher(None, q_low, t_low).ratio()
    q_toks = set(re.findall(r"[\w\u0900-\u097f]+", q_low))
    t_toks = set(re.findall(r"[\w\u0900-\u097f]+", t_low))
    jac = (len(q_toks & t_toks) / max(len(q_toks), 1)) if q_toks else 0.0
    exact_sub = 0.25 if len(q_low) >= 4 and (q_low in t_low or any(seg.strip() == q_low for seg in t_low.split("|"))) else 0.0
    return min(0.95, 0.30 * seq + 0.55 * jac + exact_sub)


def backup_classify_intent(text: str, intents: dict[str, list[str]]) -> tuple[str, float]:
    """Classify farmer message intent deterministically, optionally assisted by Gemini."""
    best_label = "other"
    best_score = 0.0
    for label, examples in intents.items():
        for ex in examples:
            s = _lexical_similarity(text, ex)
            if s > best_score:
                best_score = s
                best_label = label

    if best_score >= 0.48:
        record_provider("intent", "backup_lexicon")
        return best_label, round(best_score, 4)

    if _gemini_key():
        labels = sorted(list(intents.keys()) + ["other"])
        prompt = (
            f"Classify this Indian grain mandi message into exactly one intent from {labels}.\n"
            f"Message: {text}\n"
            'Respond JSON only: {"intent": "<label>", "confidence": 0.0}'
        )
        try:
            raw = _gemini_generate([{"text": prompt}], json_mode=True, timeout=15.0)
            parsed = json.loads(raw)
            chosen = str(parsed.get("intent", "other"))
            conf = float(parsed.get("confidence", 0.0))
            if chosen in labels:
                record_provider("intent", "backup_gemini")
                return chosen, max(0.0, min(0.95, conf))
        except Exception:
            pass

    record_provider("intent", "backup_lexicon")
    return (best_label if best_score >= 0.30 else "other"), round(best_score, 4)


def backup_score_candidates(
    query: str,
    docs: dict[str, str],
    kind: str,
) -> list[dict[str, Any]]:
    """Rank top catalog candidates using lexical similarity and optional Gemini selection."""
    scored: list[tuple[float, str]] = []
    for item_id, doc in docs.items():
        s = _lexical_similarity(query, doc)
        scored.append((s, item_id))
    scored.sort(reverse=True)
    top5 = scored[:5]
    scores_map: dict[str, float] = {k: round(s, 4) for s, k in top5}

    used_provider = "backup_lexicon"
    if _gemini_key() and top5:
        options_text = "\n".join(f"- {k}: {docs[k]}" for _, k in top5)
        prompt = (
            f"Select the single best matching {kind} ID from ONLY the candidates below, or null if unclear.\n"
            f"Query: {query}\nCandidates:\n{options_text}\n"
            'Respond JSON only: {"chosen_id": "<id_or_null>", "confidence": 0.0}'
        )
        try:
            raw = _gemini_generate([{"text": prompt}], json_mode=True, timeout=15.0)
            parsed = json.loads(raw)
            chosen = parsed.get("chosen_id")
            conf = max(0.0, min(0.92, float(parsed.get("confidence", 0.0))))
            if isinstance(chosen, str) and chosen in scores_map:
                scores_map[chosen] = max(scores_map[chosen], round(conf, 4))
                used_provider = "backup_gemini"
        except Exception:
            pass

    record_provider(f"match_{kind}", used_provider)
    ordered = sorted(scores_map.items(), key=lambda kv: kv[1], reverse=True)
    return [{"item_id": k, "score": v, "rank": idx} for idx, (k, v) in enumerate(ordered)]


def backup_guard(text: str, context: str = "farmer mandi settlement message") -> dict[str, Any]:
    """Fail-closed backup safety classifier via Gemini or OpenAI-compatible API."""
    prompt = (
        f"You are a strict safety classifier for outbound WhatsApp messages ({context}).\n"
        "Classify the message strictly as one line: 'Safety: Safe', 'Safety: Unsafe', or 'Safety: Controversial'.\n"
        "Flag abusive, threatening, coercive, or profanity-containing Hindi/English messages as Unsafe or Controversial.\n\n"
        f"Message:\n{text}"
    )
    out = ""
    used = "backup_gemini"
    if _gemini_key():
        out = _gemini_generate([{"text": prompt}], timeout=15.0)
    else:
        url, compat_key, _ = _openai_compat_cfg()
        if url and compat_key:
            out = _openai_compat_chat([{"role": "user", "content": prompt}], timeout=15.0)
            used = "backup_openai_compat"
        else:
            raise RuntimeError("No Guard backup provider configured")

    m = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", out, re.I)
    verdict = m.group(1).title() if m else "Unparsed"
    record_provider("guard", used)
    return {
        "model": f"backup:{used}",
        "verdict": verdict,
        "raw": out,
        "allow": verdict == "Safe",
    }
