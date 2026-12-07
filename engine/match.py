from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml

from engine.backup_genai import backup_configured, backup_score_candidates
from engine.schemas import Candidate, Match
from engine.sie import embed, rerank


@dataclass(frozen=True)
class FarmerRow:
    farmer_id: str
    name_en: str
    name_hi: str
    father_name: str
    village: str
    phone: str


_FARMERS_CACHE: tuple[float, list[FarmerRow]] | None = None
_ALIASES_CACHE: tuple[float, dict[str, dict[str, Any]]] | None = None
_NORM_DOC_VEC_CACHE: dict[tuple[str, str], np.ndarray] = {}
_VEC_CACHE_LOCK = threading.Lock()


def _cached_normalized_doc_vecs(doc_texts: list[str]) -> np.ndarray:
    cdir = str(Path(os.getenv("SIE_CACHE_DIR", ".cache/sie")).resolve())
    digest = hashlib.sha256(json.dumps(doc_texts, ensure_ascii=False).encode("utf-8")).hexdigest()
    key = (cdir, digest)
    with _VEC_CACHE_LOCK:
        cached = _NORM_DOC_VEC_CACHE.get(key)
    if cached is not None:
        return cached
    doc_vecs = embed(doc_texts, is_query=False)
    norm = doc_vecs / (np.linalg.norm(doc_vecs, axis=1, keepdims=True) + 1e-12)
    with _VEC_CACHE_LOCK:
        if len(_NORM_DOC_VEC_CACHE) > 32:
            _NORM_DOC_VEC_CACHE.clear()
        _NORM_DOC_VEC_CACHE[key] = norm
    return norm


def load_farmers(path: Path = Path("data/ledger/farmers.csv")) -> list[FarmerRow]:
    global _FARMERS_CACHE
    mtime = path.stat().st_mtime
    if _FARMERS_CACHE is not None and _FARMERS_CACHE[0] == mtime:
        return _FARMERS_CACHE[1]
    rows: list[FarmerRow] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append(
                FarmerRow(
                    farmer_id=r["farmer_id"].strip(),
                    name_en=r["name_en"].strip(),
                    name_hi=r["name_hi"].strip(),
                    father_name=r["father_name"].strip(),
                    village=r["village"].strip(),
                    phone=r["phone"].strip(),
                )
            )
    _FARMERS_CACHE = (mtime, rows)
    return rows


def load_aliases(path: Path = Path("config/aliases.yaml")) -> dict[str, dict[str, Any]]:
    global _ALIASES_CACHE
    mtime = path.stat().st_mtime
    if _ALIASES_CACHE is not None and _ALIASES_CACHE[0] == mtime:
        return _ALIASES_CACHE[1]
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    _ALIASES_CACHE = (mtime, data)
    return data


def load_thresholds(path: Path = Path("config/thresholds.json")) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_variety_docs() -> tuple[dict[str, str], dict[str, str]]:
    aliases = load_aliases()
    docs: dict[str, str] = {}
    labels: dict[str, str] = {}
    for code, entry in aliases.items():
        alias_str = "; ".join(entry.get("aliases", []))
        docs[code] = f"{entry['variety_en']} | {entry['variety_hi']} | {entry['grade']} | {alias_str}"
        labels[code] = f"{entry['variety_en']} ({entry['grade']})"
    return docs, labels


def build_farmer_docs() -> tuple[dict[str, str], dict[str, str]]:
    farmers = load_farmers()
    docs: dict[str, str] = {}
    labels: dict[str, str] = {}
    for f in farmers:
        docs[f.farmer_id] = f"{f.name_en} | {f.name_hi} | {f.village} | s/o {f.father_name}"
        labels[f.farmer_id] = f"{f.name_en} ({f.village}, s/o {f.father_name})"
    return docs, labels


def _cosine_1_to_n(query_vec: np.ndarray, norm_doc_vecs: np.ndarray) -> np.ndarray:
    q = query_vec[0]
    q_norm = q / (np.linalg.norm(q) + 1e-12)
    return norm_doc_vecs @ q_norm


def _score_query(
    query: str,
    docs: dict[str, str],
    labels: dict[str, str],
    kind: Literal["variety", "farmer"],
    mode: str | None = None,
    thresholds: dict[str, Any] | None = None,
) -> Match:
    if not query or not query.strip():
        return Match(kind=kind, chosen_id=None, confidence=None, method="none", outcome="no_match", candidates=[])

    active_mode = mode or os.getenv("MATCH_MODE", "dense+rerank")
    all_thresh = thresholds or load_thresholds()
    cfg = all_thresh.get(f"{kind}_dense", all_thresh[kind]) if active_mode == "dense" else all_thresh[kind]
    floor = float(cfg["floor"])
    accept = float(cfg["accept"])
    margin = float(cfg["margin"])

    doc_ids = list(docs.keys())
    doc_texts = [docs[k] for k in doc_ids]
    try:
        norm_doc_vecs = _cached_normalized_doc_vecs(doc_texts)
        query_vec = embed([query.strip()], is_query=True)
        sims = _cosine_1_to_n(query_vec, norm_doc_vecs)

        top_idx = np.argsort(-sims)[:5]
        top5: list[Candidate] = [
            Candidate(id=doc_ids[i], label=labels[doc_ids[i]], dense=round(float(sims[i]), 4))
            for i in top_idx
        ]

        if active_mode == "dense":
            method: Literal["dense", "dense+rerank"] = "dense"
            scored = top5
            scores = [c.dense for c in scored]
        else:
            method = "dense+rerank"
            rerank_in = {c.id: docs[c.id] for c in top5}
            rr_out = rerank(query.strip(), rerank_in)
            rr_map = {str(e["item_id"]): float(e["score"]) for e in rr_out}
            for c in top5:
                c.rerank = round(rr_map.get(c.id, 0.0), 4)
            scored = sorted(top5, key=lambda c: c.rerank if c.rerank is not None else -999.0, reverse=True)
            scores = [c.rerank if c.rerank is not None else 0.0 for c in scored]
    except Exception:
        if not backup_configured():
            raise
        b_out = backup_score_candidates(query.strip(), docs, kind)
        method = "dense+rerank"
        scored = [
            Candidate(
                id=str(e["item_id"]),
                label=labels[str(e["item_id"])],
                dense=round(float(e["score"]), 4),
                rerank=round(float(e["score"]), 4),
            )
            for e in b_out
        ]
        scores = [c.rerank if c.rerank is not None else 0.0 for c in scored]

    top_score = scores[0]
    second_score = scores[1] if len(scores) > 1 else -999.0

    if top_score < floor:
        outcome: Literal["accepted", "ambiguous", "no_match"] = "no_match"
        chosen_id = None
    elif top_score >= accept and (len(scores) == 1 or (top_score - second_score) >= margin):
        outcome = "accepted"
        chosen_id = scored[0].id
    else:
        outcome = "ambiguous"
        chosen_id = None

    return Match(
        kind=kind,
        chosen_id=chosen_id,
        confidence=round(top_score, 4),
        method=method,
        outcome=outcome,
        candidates=scored[:3],
    )


def match_variety(
    slip_commodity: str | None,
    voice_variety: str | None = None,
    mode: str | None = None,
    thresholds: dict[str, Any] | None = None,
) -> Match:
    docs, labels = build_variety_docs()
    m_slip = (
        _score_query(slip_commodity, docs, labels, "variety", mode=mode, thresholds=thresholds)
        if slip_commodity and slip_commodity.strip()
        else None
    )
    m_voice = (
        _score_query(voice_variety, docs, labels, "variety", mode=mode, thresholds=thresholds)
        if voice_variety and voice_variety.strip()
        else None
    )

    if m_slip and m_voice:
        if (
            m_slip.outcome == "accepted"
            and m_voice.outcome == "accepted"
            and m_slip.chosen_id != m_voice.chosen_id
        ):
            combined = [m_slip.candidates[0], m_voice.candidates[0]]
            return Match(
                kind="variety",
                chosen_id=None,
                confidence=m_slip.confidence,
                method=m_slip.method,
                outcome="ambiguous",
                candidates=combined,
            )
        if m_slip.outcome == "accepted":
            return m_slip
        if m_voice.outcome == "accepted" and m_slip.outcome == "no_match":
            return m_voice
        return m_slip

    if m_slip:
        return m_slip
    if m_voice:
        return m_voice
    return Match(kind="variety", chosen_id=None, confidence=None, method="none", outcome="no_match", candidates=[])


def _norm_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) >= 10 else digits


def match_farmer(
    sender_phone: str,
    farmer_mention: str | None = None,
    mode: str | None = None,
    thresholds: dict[str, Any] | None = None,
) -> Match:
    farmers = load_farmers()
    docs, labels = build_farmer_docs()
    norm_sender = _norm_phone(sender_phone)
    phone_hits = [f for f in farmers if _norm_phone(f.phone) == norm_sender] if norm_sender else []

    if len(phone_hits) == 1:
        f_hit = phone_hits[0]
        if farmer_mention and farmer_mention.strip():
            spoken = _score_query(farmer_mention, docs, labels, "farmer", mode=mode, thresholds=thresholds)
            if spoken.outcome == "accepted" and spoken.chosen_id != f_hit.farmer_id:
                c_phone = Candidate(id=f_hit.farmer_id, label=labels[f_hit.farmer_id], dense=1.0, rerank=1.0)
                cands = [c_phone] + [c for c in spoken.candidates if c.id != f_hit.farmer_id]
                return Match(
                    kind="farmer",
                    chosen_id=None,
                    confidence=spoken.confidence,
                    method=spoken.method,
                    outcome="ambiguous",
                    candidates=cands[:3],
                )
        return Match(
            kind="farmer",
            chosen_id=f_hit.farmer_id,
            confidence=1.0,
            method="phone",
            outcome="accepted",
            candidates=[Candidate(id=f_hit.farmer_id, label=labels[f_hit.farmer_id], dense=1.0, rerank=1.0)],
        )

    if farmer_mention and farmer_mention.strip():
        return _score_query(farmer_mention, docs, labels, "farmer", mode=mode, thresholds=thresholds)

    return Match(kind="farmer", chosen_id=None, confidence=None, method="none", outcome="no_match", candidates=[])
