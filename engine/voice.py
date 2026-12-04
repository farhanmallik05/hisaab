from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml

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
    """Classify input text into one of the 5 intents via bge-m3 prototype similarity."""
    if not text.strip():
        return "submit_lot", 1.0
    intents = load_intents()
    proto_labels: list[str] = []
    proto_texts: list[str] = []
    for label, examples in intents.items():
        for ex in examples:
            proto_labels.append(label)
            proto_texts.append(ex)

    proto_vecs = embed(proto_texts, is_query=False)
    query_vec = embed([text], is_query=True)
    sims = _cosine_sim(query_vec, proto_vecs)[0]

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
        entities = ner(norm_text, labels=["person", "wheat_variety", "quantity", "money"])
        for ent in entities:
            lbl = str(ent.get("label", "")).lower()
            txt = str(ent.get("text", "")).strip()
            if not txt:
                continue
            if lbl == "person" and farmer_mention is None:
                farmer_mention = txt
            elif lbl in ("wheat_variety", "variety", "crop") and variety_mention is None:
                variety_mention = txt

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
