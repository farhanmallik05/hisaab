from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml

from engine.backup_genai import backup_classify_intent, backup_configured
from engine.match import load_aliases, load_farmers
from engine.numerals_hi import extract_numbers, normalize_text
from engine.schemas import VoiceFacts
from engine.sie import embed, ner, transcribe

_HINGLISH_MARKERS = {
    "parchi", "gehu", "gehun", "hisaab", "hisab", "katauti", "kaati", "bhej",
    "raha", "hoon", "hu", "mera", "meri", "kitna", "bana", "kya", "bhai", "bhaiya",
    "namaste", "nami", "wajan", "tul", "tulai", "hamali", "peshgi", "rupya",
    "rupaye", "kanta", "chahiye", "kyu", "kyon", "zyada", "batao", "samjhao",
    "karo", "kardo", "dijiye", "mujhe", "aaj", "kal", "maal", "thoda", "geela",
    "paisa", "paise", "kat", "kata", "sharbati", "lokwan", "lokvan", "bhaiyya",
}

_INTENTS_CACHE: dict[str, list[str]] | None = None
_THRESHOLDS_CACHE: dict[str, Any] | None = None
_PROTO_VEC_CACHE: dict[tuple[str, str], np.ndarray] = {}
_PROTO_CACHE_LOCK = threading.Lock()


def _cached_proto_vecs(proto_texts: list[str]) -> np.ndarray:
    cdir = str(Path(os.getenv("SIE_CACHE_DIR", ".cache/sie")).resolve())
    digest = hashlib.sha256(json.dumps(proto_texts, ensure_ascii=False).encode("utf-8")).hexdigest()
    key = (cdir, digest)
    with _PROTO_CACHE_LOCK:
        cached = _PROTO_VEC_CACHE.get(key)
    if cached is not None:
        return cached
    vecs = embed(proto_texts, is_query=False)
    norm = vecs / (np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12)
    with _PROTO_CACHE_LOCK:
        if len(_PROTO_VEC_CACHE) > 16:
            _PROTO_VEC_CACHE.clear()
        _PROTO_VEC_CACHE[key] = norm
    return norm

_SLIP_MENTION_RE = re.compile(r"\b(KT[-/ ]?\d{4,6})\b", re.I)


def load_intents(path: Path = Path("config/intents.yaml")) -> dict[str, list[str]]:
    global _INTENTS_CACHE
    if _INTENTS_CACHE is None:
        _INTENTS_CACHE = yaml.safe_load(path.read_text(encoding="utf-8"))
    return _INTENTS_CACHE


def load_thresholds(path: Path = Path("config/thresholds.json")) -> dict[str, Any]:
    global _THRESHOLDS_CACHE
    if _THRESHOLDS_CACHE is None:
        _THRESHOLDS_CACHE = json.loads(path.read_text(encoding="utf-8"))
    return _THRESHOLDS_CACHE


def detect_lang(text: str) -> Literal["hi", "en"]:
    """Return 'en' when input is pure English ASCII without Hinglish markers, else 'hi'."""
    if not text.strip():
        return "hi"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if tokens & _HINGLISH_MARKERS:
        return "hi"
    return "en"


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a_norm = a / (np.linalg.norm(a, axis=-1, keepdims=True) + 1e-12)
    b_norm = b / (np.linalg.norm(b, axis=-1, keepdims=True) + 1e-12)
    return a_norm @ b_norm.T


def classify_intent(text: str) -> tuple[str, float]:
    """Classify input text into one of the 5 intents via bge-m3 prototype similarity (with GenAI/lexicon backup)."""
    if not text.strip():
        return "submit_lot", 1.0
    intents = load_intents()
    proto_labels: list[str] = []
    proto_texts: list[str] = []
    for label, examples in intents.items():
        for ex in examples:
            proto_labels.append(label)
            proto_texts.append(ex)

    try:
        proto_norm = _cached_proto_vecs(proto_texts)
        query_vec = embed([text], is_query=True)
        q_norm = query_vec / (np.linalg.norm(query_vec, axis=-1, keepdims=True) + 1e-12)
        sims = (q_norm @ proto_norm.T)[0]
    except Exception:
        if backup_configured():
            return backup_classify_intent(text, intents)
        raise

    best_by_intent: dict[str, float] = {}
    for idx, label in enumerate(proto_labels):
        s = float(sims[idx])
        if label not in best_by_intent or s > best_by_intent[label]:
            best_by_intent[label] = s

    best_intent = max(best_by_intent, key=lambda k: best_by_intent[k])
    best_score = best_by_intent[best_intent]
    min_score = float(load_thresholds().get("intent", {}).get("min_score", 0.45))
    if best_score < min_score:
        return "other", best_score
    return best_intent, best_score


def extract_slip_no_mention(text: str) -> str | None:
    m = _SLIP_MENTION_RE.search(text)
    if not m:
        return None
    raw = m.group(1).upper().replace(" ", "")
    if not raw.startswith("KT-") and raw.startswith("KT"):
        raw = f"KT-{raw[2:].lstrip('-/')}"
    return raw


_DEV_SELF_INTRO_RE = re.compile(
    r"(?:मैं|मेरा नाम)\s+([\u0900-\u097f]+(?:\s+[\u0900-\u097f]+){1,2})"
)
_GENERIC_VARIETY_WORDS = {"wheat", "गेहूं", "गेहु", "faq", "grade b", "aaj", "gehu"}


def _lexicon_ner_fallback(
    text: str, farmer_mention: str | None, variety_mention: str | None
) -> tuple[str | None, str | None]:
    """Deterministic multilingual fallback when GLiNER misses Devanagari spans."""
    if not text.strip():
        return farmer_mention, variety_mention

    low = text.lower()

    if farmer_mention is None:
        for f in load_farmers():
            if f.name_hi and f.name_hi in text:
                farmer_mention = f.name_hi
                break
            if f.name_en and f.name_en.lower() in low:
                farmer_mention = f.name_en
                break
        if farmer_mention is None:
            m_intro = _DEV_SELF_INTRO_RE.search(text)
            if m_intro:
                cand = m_intro.group(1).strip(" ।,.")
                if not any(stop in cand for stop in ("गेहूं", "पर्ची", "बोल", "रहा")):
                    farmer_mention = cand

    if variety_mention is None:
        aliases = load_aliases()
        candidates: list[str] = []
        for entry in aliases.values():
            for term in [entry.get("variety_hi", ""), entry.get("variety_en", ""), *entry.get("aliases", [])]:
                t = str(term).strip()
                if len(t) >= 4 and t.lower() not in _GENERIC_VARIETY_WORDS:
                    candidates.append(t)
        # Prefer longest exact match (e.g., "शर्बती गेहूं" or "WHT SHARBATI FAQ")
        for term in sorted(candidates, key=len, reverse=True):
            if term in text or term.lower() in low:
                variety_mention = term
                break

    return farmer_mention, variety_mention


def extract_voice_facts(
    audio_bytes: bytes | None = None,
    audio_fmt: str | None = None,
    text: str | None = None,
) -> VoiceFacts:
    """Transcribe optional voice note, run Hindi numeral normalization, GLiNER NER, and bge-m3 intent."""
    if audio_bytes:
        transcript = transcribe(audio_bytes, fmt=audio_fmt or "ogg").strip()
        source: Literal["voice", "text"] = "voice"
        if text and text.strip():
            combined = f"{transcript} {text.strip()}".strip()
        else:
            combined = transcript
    else:
        combined = (text or "").strip()
        source = "text"

    lang = detect_lang(combined)
    norm_text = normalize_text(combined)
    intent, _score = classify_intent(combined)

    qty_qtl_claimed: Decimal | None = None
    advance_claimed: Decimal | None = None
    variety_mention: str | None = None
    farmer_mention: str | None = None

    # Extract unit-tagged numbers from Hindi/Hinglish text
    for val, unit, _span in extract_numbers(combined):
        if unit == "qtl" and qty_qtl_claimed is None:
            qty_qtl_claimed = val
        elif unit == "kg" and qty_qtl_claimed is None:
            qty_qtl_claimed = val / Decimal("100")
        elif unit == "inr" and advance_claimed is None:
            advance_claimed = val

    # Also check normalized ASCII digits followed by unit hints
    if qty_qtl_claimed is None:
        m_qtl = re.search(r"(\d+(?:\.\d+)?)\s*(?:qtl|quintal|quintals|क्विंटल|कुंतल)\b", norm_text, re.I)
        if m_qtl:
            qty_qtl_claimed = Decimal(m_qtl.group(1))
    if advance_claimed is None and intent == "advance_request":
        m_adv = re.search(r"(?:rs\.?|₹|inr)?\s*(\d+(?:\.\d+)?)\s*(?:inr|rupees|rupaye|रुपये)?", norm_text, re.I)
        if m_adv:
            advance_claimed = Decimal(m_adv.group(1))

    if combined:
        try:
            entities = ner(norm_text, labels=["person", "wheat_variety", "quantity", "money"])
        except Exception:
            if not backup_configured():
                raise
            entities = []
        for ent in entities:
            lbl = str(ent.get("label", "")).lower()
            txt = str(ent.get("text", "")).strip()
            if not txt:
                continue
            if lbl == "person" and farmer_mention is None:
                farmer_mention = txt
            elif lbl in ("wheat_variety", "variety", "crop") and variety_mention is None:
                variety_mention = txt
        farmer_mention, variety_mention = _lexicon_ner_fallback(combined, farmer_mention, variety_mention)

    return VoiceFacts(
        transcript=combined,
        source=source,
        detected_lang=lang,
        intent=intent,  # type: ignore[arg-type]
        qty_qtl_claimed=qty_qtl_claimed,
        advance_claimed=advance_claimed,
        variety_mention=variety_mention,
        farmer_mention=farmer_mention,
    )
