# Hisaab — Master Engineering & Product Specification (PRD + TRD + Vibe-Coding Blueprint)

**Event:** Infer-a-Thon (Superlinked × GeekRoom) · Track 1: Agentic Businesses in India  
**Submission Deadline:** Monday, 7 December 2026  
**Document Purpose:** Single source of truth combining Product Requirements, Hardened Technical Architecture, Data Contracts, Security Invariants, Evaluation Harness, and Phased Vibe-Coding Build Instructions. Feed this file directly to your coding agent (Kiro, Cursor, Claude Code) and execute Phase 0 through Phase 5 in order.

---

## 1. README Top Block (Copy Verbatim into `README.md`)

- **Workflow:** An arhtiya's munim (accountant) manually settles wheat lots after the mandi auction from weighbridge slips (*kanta parchis*), daily rate sheets, and farmer advance ledgers—then fields nonstop "mera hisaab kitna bana?" calls and deduction disputes.
- **Input:** Weighbridge-slip photo (`.jpg`), daily rate-list PDF (`.pdf`), farmers and advances ledgers (`.csv`), plus WhatsApp-style Hindi voice notes (`.ogg`), Hinglish text, or English text from field clerks and farmers.
- **Action:** Extracts typed records with SIE specialist models, matches messy variety/farmer references with calibrated confidence thresholds, computes rule-tagged settlements in deterministic `Decimal` Python, asks one precise clarifying question when evidence is unclear, holds lots that violate rules, and queues payouts behind atomic human-in-the-loop munim approval.
- **Proof:** Labelled 100-lot evaluation (30 dev / 70 test) reporting exact-match net payable (±₹1), zero silent wrong answers, dense vs. `bge-reranker-v2-m3` uplift, 40-case guard/number-check catch rate, warm vs. cached latency, SIE credit cost per lot, and a 30-lot frontier-LLM baseline comparison.

Superlinked has permission to republish this project as an example.

---

## 2. Problem, Real-World Workflow & Competitive Positioning

### 2.1 The Ground-Truth Mandi Workflow

During peak rabi wheat harvest, an arhtiya processes 50–200 lots a day. Today the workflow breaks in two places:

1. **Back-Office Intake Bottleneck:** Field clerks and weighbridge runners bring stacks of printed thermal *kanta parchis* (often smudged, tilted, or abbreviated like `WHT SHRBTI FAQ`) that the munim manually cross-checks against the day's rate sheet, moisture cut rules, mandi fees, and open farmer advances.
2. **Farmer Trust & Dispute Loop:** Farmers send Hindi voice notes or Hinglish WhatsApp messages from home asking *"mera hisaab kitna bana?"* or challenging *"katauti zyada kaati hai"*. Because fee rules and interest math live in the munim's head or desktop ledger, every unexplained rupee erodes trust.

**Regulatory Grounding:** Under the [DFPD Uniform Specifications for Indian Wheat (RMS 2025–26)](https://igmri.dfpd.gov.in/sites/default/files/2025-11/RMS-2025-26.pdf), central-pool wheat procurement accepts moisture up to **12.0%**, applies a **full-value discount from 12.0% to 14.0%**, and **rejects lots above 14.0%**. All other fee rates in `config/rules.yaml` are explicitly labelled synthetic and configurable per state APMC schedule.

### 2.2 Closest Existing Products & Why Hisaab Exists

Track 1 requires naming the closest existing products anywhere in the world and proving what Hisaab handles that they do not. Existing Indian mandi software falls into two categories:

| Existing Product | What It Already Does Well | What Hisaab Handles That It Does Not |
| --- | --- | --- |
| [MandiGrow](https://www.mandigrow.com/blog/what-is-mandi-erp-software-complete-guide) | Purpose-built Mandi ERP with offline Android gate entry, direct weighbridge hardware (Web Serial API), auto-commission/hamali/tulai, regional farmer pattis, advance recovery, and 6R/J-Form GST compliance. | Requires structured app/hardware entry. Cannot ingest unstructured WhatsApp Hindi voice notes + crumpled slip photos, abstain with targeted clarifying questions, or run guarded conversational dispute resolution. |
| [CropBiz Arhtiya Software](https://cropbiz.in/blog-arhtiya-software-mandi-accounting-gst/) | Cloud grain-market accounting with sauda entry, J-Form/I-Form generation, automatic farmer settlements with advance deductions, integrated bank payouts, and WhatsApp GST invoices. | Depends on clean manual clerk entry; lacks multimodal OCR + Hindi ASR perception, fuzzy variety/farmer matching with calibrated confidence abstention, and automated Hindi/English deduction Q&A. |
| [Marg ERP Mandi Software](https://margcompusoft.com/distribution/mandisoftware.html) | Incumbent SME ERP (1M+ businesses, ₹5,550–₹26,000 licenses) with commission-agent sale-proceeding bills, expense deductions, PDF/Excel import, and WhatsApp alerts. | Legacy desktop-centric billing workflow with zero voice-first farmer interaction, zero OCR-to-arithmetic cross-verification, and zero rule-traceable conversational explanations. |
| [e-NAM (SFAC)](https://enam.gov.in/) | Government pan-India APMC electronic trading portal for online auctions, quality assaying, and direct e-payment incentives. | Electronic auction marketplace, not an arhtiya's private advance/settlement back office; cannot reconcile informal advances or converse with farmers over WhatsApp. |

**Strategic Wedge:** Hisaab is not trying to replace Tally, Marg ERP, or MandiGrow for GST/J-Form filing. It is the **WhatsApp-native multimodal intake, verification, and dispute-resolution agent** that sits in front of the arhtiya's ledger—turning messy photos, voice notes, and PDFs into verified, approval-ready settlement JSON.

---

## 3. Non-Negotiable Engineering Invariants (Vibe-Coding Rules)

Every coding agent working on this repository MUST obey these 10 invariants without exception:

1. **Zero LLM Math:** All currency, weight, moisture cut, fee, and interest calculations run exclusively in deterministic Python using `decimal.Decimal` with `ROUND_HALF_UP`. Money is never a `float` anywhere.
2. **Zero LLM Rewriting on Money Messages:** Outbound `SETTLEMENT`, `EXPLAIN`, and `PAID` messages are rendered strictly from verified deterministic templates (`messages_hi.yaml` / `messages_en.yaml`). Optional LLM polish (`POLISH=1`) is allowed only on qualitative `ASK`/`HOLD` replies and must pass strict signed-number + Hindi-word-number verification (`number_check`) and `Qwen/Qwen3Guard-Gen-4B`.
3. **Fail Closed Everywhere:** Unclear OCR/ASR or ambiguous matches -> `ASK`. Broken rule (moisture > 14%, stale rate date, negative net payable) -> `HOLD`. Guard verdict != `Safe` or failed `number_check` -> `blocked` + `MUNIM_FLAG`.
4. **Acyclic Graph Execution:** The pipeline runs `pre_check -> compute -> post_decide` (never `decide -> compute` with `HOLD` skipping `compute`). Moisture > 14% short-circuits in `pre_check`; negative net payable triggers `HOLD_CARRY_FORWARD` in `post_decide` *after* `compute` so the munim sees all itemized lines.
5. **Parallel Perception & Non-Blocking API:** Independent SIE perception calls (Whisper ASR + GLM-OCR + cached Docling rate table) execute concurrently in a `ThreadPoolExecutor`, and FastAPI invokes the pipeline via `anyio.to_thread.run_sync` so the event loop never blocks.
6. **Atomic Idempotent Approval:** `POST /cases/{id}/approve` executes a single atomic SQL conditional update (`UPDATE cases SET status='PAID', updated_at=? WHERE id=? AND status='PENDING_APPROVAL'`) and checks `rowcount == 1` before recording the approval, calling `payments.pay`, or sending `PAID`. Double-clicks cannot double-pay or spam messages.
7. **Authenticated Mutating Endpoints & Upload Safety:** Munim routes (`/approve`, `/reject`, `/admin/reset`) require `Authorization: Bearer <MUNIM_API_TOKEN>`. `/admin/reset` also requires `DEMO_MODE=1`. File uploads enforce a 10 MB limit and strict extension/MIME allowlists.
8. **Lazy SIE Client & Atomic Disk Cache:** `engine/sie.py` initializes `SIEClient()` lazily on first live call (never at module import), so `SIE_CACHE_ONLY=1` unit and E2E tests run offline without `SIE_API_KEY`. Cache files write atomically via temp file + `os.replace()`. Retries trigger *only* on transient `429`/`503`/timeouts and honor `Retry-After`.
9. **SQLite-First Persistence:** Use SQLite (`WAL` mode, `BEGIN IMMEDIATE` transactions) + local `data/uploads/` behind a clean `Store` protocol in `engine/store.py`. Do not waste hackathon hours debugging Supabase RLS/CORS; keep Postgres swappable via the same interface.
10. **Strict Test Discipline:** Thresholds in `config/thresholds.json` are fitted on the 30-lot `dev` split only. The 70-lot `test` split is evaluated once at the end and reported honestly with exact counts (`k/n`) alongside percentages.

---

## 4. Track 1 Compliance & Functional Scope

| Requirement | Implementation in Hisaab | Priority |
| --- | --- | --- |
| Use SIE specialist models | 7 SIE models: `whisper-large-v3-turbo`, `GLM-OCR`, `docling`, `gliner_multi-v2.1`, `bge-m3`, `bge-reranker-v2-m3`, `Qwen3Guard-Gen-4B` | P0 |
| 3+ input formats, 2+ languages | Slip photo (`.jpg`), voice note (`.ogg`), rate PDF (`.pdf`), ledgers (`.csv`), text (Hindi Devanagari, Roman Hinglish, English) | P0 |
| Typed records, not paragraphs | Strict Pydantic v2 `CaseOutput` with typed `SlipFields`, `VoiceFacts`, `Match`, `Check`, `Settlement`, `GuardResult`, `ApprovalRecord` | P0 |
| Messy matching with confidence & abstention | `bge-m3` top-5 -> `bge-reranker-v2-m3` with dev-fitted `floor`/`accept`/`margin`; outcomes `accepted` / `ambiguous` / `no_match` | P0 |
| Rules + history + explainability | `config/rules.yaml` + `advances.csv`; every line carries `rule_id`, `basis`, `label_en`, `label_hi`, `amount`, `sign` | P0 |
| Reply in user's language + guard + HITL | Bilingual templates (`messages_hi.yaml` + `messages_en.yaml`), `number_check`, `Qwen3Guard-Gen-4B`, atomic munim approval gate | P0 |
| Structured JSON + messages | Persisted `CaseOutput` JSON returned by API and inspectable in console | P0 |
| 5 live demo cases (C1–C5) | Clean draft + approve (C1), messy variety + moisture cut (C2), smudged weight ASK (C3), high-moisture HOLD (C4), Hinglish dispute EXPLAIN (C5) | P0 |
| Eval harness + ablation + cost | 100-lot stratified eval, dense vs. reranker ablation, 40-msg guard suite, SIE credit/latency report in `docs/EVAL.md` | P0 |
| Frontier LLM single-prompt baseline | 30-lot test comparison in `eval/baseline_llm.py` (accuracy + cost vs. Hisaab) | P1 |

---

## 5. Architecture & Repository Layout

### 5.1 End-to-End Pipeline

```text
Inputs: slip (.jpg) + voice (.ogg) + text + sender_phone + rate PDF + CSV ledgers
  |
  v
FastAPI POST /cases (validates upload size/MIME, stores raw files, runs via to_thread)
  |
  +---> [Parallel Perception Pool]
  |       |-- voice (.ogg) --> SIE Whisper --> numerals_hi --> GLiNER NER + bge-m3 intent
  |       |-- slip (.jpg)  --> SIE GLM-OCR --> regex + OCR digit repair --> slip validation
  |       |-- rates (.pdf) --> SIE Docling (cached by SHA-256) --> typed rate table
  |       '-- farmers.csv / advances.csv (cached in memory by mtime)
  |
  +---> [Matching Stage]
  |       |-- match_farmer: phone exact -> fallback bge-m3 top-5 -> bge-reranker-v2-m3
  |       '-- match_variety: slip + voice cross-check -> bge-m3 top-5 -> bge-reranker-v2-m3
  |
  +---> [Stage 1: pre_check]
  |       |-- Intent == dispute/settlement_query --> EXPLAIN branch (recompute & verify)
  |       |-- Missing slip / bad fields / arithmetic mismatch / weight diff > 1% / ambiguous --> ASK
  |       |-- No rate match / rate date mismatch / moisture > 14% --> HOLD (skip compute)
  |       '-- Otherwise --> proceed to compute
  |
  +---> [Stage 2: compute (Deterministic Decimal Engine)]
  |       '-- Gross -> moisture cut -> adjusted -> seller/buyer fees -> open advances + interest -> net_payable
  |
  +---> [Stage 3: post_decide]
  |       |-- net_payable < 0 --> HOLD (HOLD_CARRY_FORWARD, preserves all computed lines)
  |       '-- net_payable >= 0 --> DRAFT_SETTLEMENT (status = PENDING_APPROVAL)
  |
  +---> [Compose + Verify + Guard]
  |       '-- Template (hi/en) -> signed + Hindi-word number_check -> SIE Qwen3Guard-Gen-4B
  |
  +---> [Persist (SQLite WAL) + Console Review]
          '-- Munim approves (Bearer auth + atomic SQL) -> idempotent mock payout -> PAID message
```

### 5.2 Clean Repository Tree

```text
hisaab/
  README.md                 # Exact 4-line header + republish line + quickstart + eval summary
  LICENSE                   # MIT or Apache 2.0
  HISAAB_MASTER_SPEC.md     # This master spec
  pyproject.toml            # Python 3.12+ pinned dependencies (uv / pip)
  Makefile                  # make smoke | test | eval | api | console | demo-reset
  .env.example              # All env vars documented
  config/
    rules.yaml              # Versioned wheat rules (rules-v1)
    thresholds.json         # Dev-fitted matching & intent thresholds
    intents.yaml            # 8+ multilingual prototypes per intent
    aliases.yaml            # Variety alias map (English, Hinglish, Devanagari)
    messages_hi.yaml        # Deterministic Devanagari templates
    messages_en.yaml        # Deterministic English templates
  data/
    rates/                  # rates_2026-12-03.pdf (generated via ReportLab)
    ledger/                 # farmers.csv (40 rows, 6 same-name pairs), advances.csv
    fixtures/c1..c5/        # Locked demo inputs (C1-C5)
    synthetic/              # 100-lot eval dataset (seed 7, 30 dev / 70 test)
    uploads/                # Local runtime upload storage (gitignored)
  engine/
    schemas.py              # Strict Pydantic v2 contracts (zero untyped dicts)
    money.py                # Decimal helpers + Indian grouping fmt_inr()
    numerals_hi.py          # Devanagari digits + Hindi 0-99 + fractions + units
    sie.py                  # Lazy SIE client, atomic disk cache, narrow retries, --smoke/--warm
    rates.py                # ReportLab generator + Docling PDF parser (hash-cached)
    slip.py                 # GLM-OCR regex extraction + digit repair + arithmetic checks
    voice.py                # Whisper + GLiNER NER + bge-m3 intent + language detector
    match.py                # bge-m3 + bge-reranker-v2-m3 matcher with dual thresholds
    rules.py                # Deterministic Decimal settlement calculator
    decide.py               # pre_check(), post_decide(), and EXPLAIN multi-lot handler
    messages.py             # Bilingual template renderer + upgraded number_check + optional polish
    guard.py                # Qwen3Guard-Gen-4B wrapper returning typed GuardResult
    graph.py                # LangGraph DAG with parallel perception + event logging
    store.py                # SQLite WAL Store with atomic approve + append-only audit log
    payments.py             # Idempotent mock payment gateway
  api/
    main.py                 # FastAPI app (Bearer auth, upload validation, to_thread execution)
  console/                  # Thin 2-screen Next.js App Router UI (Case Queue + Case Detail/Approve)
  eval/
    gen_dataset.py          # Stratified 100-lot generator (seed 7)
    render_slips.py         # Pillow slip renderer (blur, tilt, JPEG fade, smudge box)
    make_voice.py           # edge-tts + ffmpeg Opus (.ogg) generator
    fit_thresholds.py       # Dev-only threshold calibration (>=99% precision)
    run_eval.py             # Test runner (dense+rerank vs dense ablation + guard suite)
    baseline_llm.py         # P1: 30-lot single-prompt frontier LLM baseline
    report.py               # Renders docs/EVAL.md
  tests/
    test_rules_golden.py    # Hand-verified Cases A-E + fmt_inr
    test_numerals.py        # Hindi numerals, fractions, Devanagari digits
    test_slip_parse.py      # Clean, smudged, OCR-repaired, missing fields
    test_messages_guard.py  # Number swaps, minus signs, Hindi word hallucinations, guard parsing
    test_api_concurrency.py # Atomic double-approve race, auth 401, upload limits, C1-C5 E2E
  docs/
    sie_smoke.md            # Day-1 live SIE smoke test shapes & latency log
    EVAL.md                 # Final test metrics, confusion matrix, ablation, cost & worst failures
```

---

## 6. SIE Integration Contract (`engine/sie.py`)

### 6.1 Model Call Matrix

| Step | SIE Model | SDK Call | Response Read |
| --- | --- | --- | --- |
| ASR | `openai/whisper-large-v3-turbo` | `client.extract("openai/whisper-large-v3-turbo", {"audio": {"data": b, "format": fmt}})` | `r["data"]` (`str` or `r["data"]["text"]`) |
| Slip OCR | `zai-org/GLM-OCR` | `client.extract("zai-org/GLM-OCR", Item(images=[{"data": b, "format": fmt}]))` | `r["entities"][0]["text"]` (Markdown) |
| Rate PDF | `docling` | `client.extract("docling", Item(document={"data": b, "format": "pdf"}), options=...)` | `r["data"]["markdown"]` |
| NER | `urchade/gliner_multi-v2.1` | `client.extract("urchade/gliner_multi-v2.1", Item(text=t), labels=[...])` | `r["entities"]` |
| Embeddings | `BAAI/bge-m3` | `client.encode("BAAI/bge-m3", [Item(id=..., text=...)], is_query=bool)` | `[r["dense"] for r in rs]` (1024-d) |
| Reranker | `BAAI/bge-reranker-v2-m3` | `client.score("BAAI/bge-reranker-v2-m3", Item(text=q), [Item(...)])` | `r["scores"]` (`item_id, score, rank`) |
| Guard | `Qwen/Qwen3Guard-Gen-4B` | `client.chat_completions(model="Qwen/Qwen3Guard-Gen-4B", messages=msgs, max_completion_tokens=64, temperature=0)` | `r["choices"][0]["message"]["content"]` |

**Setup Notes:** Requires Python 3.12+ (`pip install sie-sdk`) and a **US-region** `SIE_API_KEY` from `console.superlinked.com` (EU keys cannot run serverless inference). Always run `python -m engine.sie --smoke` as your very first step to verify live response shapes and write `docs/sie_smoke.md`.

### 6.2 Hardened `engine/sie.py` Reference Implementation

```python
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
from sie_sdk import SIEClient
from sie_sdk.types import Item

CACHE = Path(".cache/sie")
METRICS = Path("eval/results/sie_metrics.jsonl")
_CLIENT_LOCK = threading.Lock()
_METRICS_LOCK = threading.Lock()
_client: SIEClient | None = None

_RETRYABLE_STATUS = {429, 502, 503, 504}


def _get_client() -> SIEClient:
    global _client
    if _client is None:
        with _CLIENT_LOCK:
            if _client is None:
                _client = SIEClient()
    return _client


def _is_retryable(exc: Exception) -> tuple[bool, float | None]:
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if status in _RETRYABLE_STATUS:
        headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        try:
            wait = float(retry_after) if retry_after is not None else None
        except ValueError:
            wait = None
        return True, wait
    msg = str(exc).lower()
    if any(k in msg for k in ("503", "429", "key_state_unavailable", "timeout", "temporarily")):
        return True, None
    return False, None


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp_name, path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _log_metric(record: dict[str, Any]) -> None:
    METRICS.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _METRICS_LOCK:
        with METRICS.open("a", encoding="utf-8") as f:
            f.write(line)


def _run(tag: str, model: str, fingerprint: bytes, call: Callable[[], Any], to_plain: Callable[[Any], Any]) -> Any:
    key = hashlib.sha256(f"{tag}|{model}|".encode() + fingerprint).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists():
        _log_metric({"tag": tag, "model": model, "ms": 0, "credits": 0, "cached": True})
        return json.loads(path.read_text(encoding="utf-8"))
    if os.getenv("SIE_CACHE_ONLY") == "1":
        raise RuntimeError(f"Cache miss in SIE_CACHE_ONLY=1 mode: {tag}/{model}")

    t0 = time.perf_counter()
    raw: Any = None
    for attempt in range(4):
        try:
            raw = call()
            break
        except Exception as exc:
            retryable, retry_after = _is_retryable(exc)
            if not retryable or attempt == 3:
                raise
            time.sleep(min(retry_after if retry_after is not None else 3 * (attempt + 1), 30.0))

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    first = raw[0] if isinstance(raw, list) and raw else raw
    credits = (first.get("request") or {}).get("credits_debited") if isinstance(first, dict) else None
    _log_metric({"tag": tag, "model": model, "ms": elapsed_ms, "credits": credits, "cached": False})

    plain = to_plain(raw)
    _atomic_write_json(path, plain)
    return plain


def transcribe(audio: bytes, fmt: str = "ogg") -> str:
    fp = fmt.encode() + b"|" + audio
    call = lambda: _get_client().extract("openai/whisper-large-v3-turbo", {"audio": {"data": audio, "format": fmt}})
    def plain(r: dict[str, Any]) -> str:
        d = r["data"]
        return d if isinstance(d, str) else (d.get("text") or json.dumps(d, ensure_ascii=False))
    return _run("asr", "whisper-v3-turbo", fp, call, plain)


def ocr_image(img: bytes, fmt: str = "jpeg") -> str:
    fp = fmt.encode() + b"|" + img
    call = lambda: _get_client().extract("zai-org/GLM-OCR", Item(images=[{"data": img, "format": fmt}]))
    return _run("ocr", "glm-ocr", fp, call, lambda r: r["entities"][0]["text"])


def pdf_to_markdown(pdf: bytes, scanned: bool = False) -> str:
    fp = bytes([int(scanned)]) + b"|" + pdf
    call = lambda: _get_client().extract(
        "docling",
        Item(document={"data": pdf, "format": "pdf"}),
        options={"profile": "ocr"} if scanned else None,
    )
    return _run("pdf", "docling", fp, call, lambda r: r["data"]["markdown"])


def embed(texts: list[str], is_query: bool = False) -> np.ndarray:
    fp = json.dumps([texts, is_query], ensure_ascii=False).encode()
    call = lambda: _get_client().encode(
        "BAAI/bge-m3", [Item(id=str(i), text=t) for i, t in enumerate(texts)], is_query=is_query
    )
    plain = lambda rs: [np.asarray(r["dense"]).tolist() for r in rs]
    return np.asarray(_run("emb", "bge-m3", fp, call, plain), dtype="float32")


def rerank(query: str, docs: dict[str, str]) -> list[dict[str, Any]]:
    fp = json.dumps([query, sorted(docs.items())], ensure_ascii=False).encode()
    call = lambda: _get_client().score(
        "BAAI/bge-reranker-v2-m3", Item(text=query), [Item(id=k, text=v) for k, v in docs.items()]
    )
    return _run("rerank", "bge-reranker-v2-m3", fp, call, lambda r: [dict(e) for e in r["scores"]])


def ner(text: str, labels: list[str]) -> list[dict[str, Any]]:
    fp = json.dumps([text, labels], ensure_ascii=False).encode()
    call = lambda: _get_client().extract("urchade/gliner_multi-v2.1", Item(text=text), labels=labels)
    return _run("ner", "gliner-multi", fp, call, lambda r: [dict(e) for e in r["entities"]])


_SAFETY_RE = re.compile(r"Safety:\s*(Safe|Unsafe|Controversial)", re.I)


def guard_text(text: str, context: str = "farmer mandi settlement message") -> dict[str, Any]:
    msgs = [{"role": "user", "content": context}, {"role": "assistant", "content": text}]
    call = lambda: _get_client().chat_completions(
        model="Qwen/Qwen3Guard-Gen-4B", messages=msgs, max_completion_tokens=64, temperature=0
    )
    out = _run(
        "guard",
        "qwen3guard-4b",
        json.dumps(msgs, ensure_ascii=False).encode(),
        call,
        lambda r: r["choices"][0]["message"]["content"],
    )
    m = _SAFETY_RE.search(out)
    verdict = m.group(1).title() if m else "Unparsed"
    return {"model": "Qwen/Qwen3Guard-Gen-4B", "verdict": verdict, "raw": out, "allow": verdict == "Safe"}
```

---

## 7. Frozen Data Contracts (`engine/schemas.py`)

Zero untyped `dict` fields on the public API contract. All `Decimal` values serialize as strings in Pydantic v2 JSON mode.

```python
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


class Status(str, Enum):
    NEW = "NEW"
    NEEDS_INFO = "NEEDS_INFO"
    HELD = "HELD"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    EXPLAINED = "EXPLAINED"
    PAID = "PAID"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class Candidate(BaseModel):
    id: str
    label: str
    dense: float
    rerank: float | None = None


class Match(BaseModel):
    kind: Literal["variety", "farmer"]
    chosen_id: str | None
    confidence: float | None
    method: Literal["phone", "dense", "dense+rerank", "none"]
    outcome: Literal["accepted", "ambiguous", "no_match"]
    candidates: list[Candidate] = Field(default_factory=list)


class SlipFields(BaseModel):
    slip_no: str | None = None
    date: date | None = None
    vehicle_no: str | None = None
    commodity_text: str | None = None
    gross_kg: int | None = None
    tare_kg: int | None = None
    net_kg: int | None = None
    moisture_pct: Decimal | None = None
    raw_markdown: str = ""


class VoiceFacts(BaseModel):
    transcript: str
    source: Literal["voice", "text"]
    detected_lang: Literal["hi", "en"] = "hi"
    intent: Literal["submit_lot", "settlement_query", "dispute_deduction", "advance_request", "other"]
    qty_qtl_claimed: Decimal | None = None
    advance_claimed: Decimal | None = None
    variety_mention: str | None = None
    farmer_mention: str | None = None


class Check(BaseModel):
    id: str
    ok: bool
    detail: str


class RuleLine(BaseModel):
    rule_id: str
    label_en: str
    label_hi: str
    basis: str
    amount: Decimal
    sign: Literal["+", "-", "info"]


class Settlement(BaseModel):
    rate_row_id: str
    rate_per_qtl: Decimal
    net_qtl: Decimal
    gross_value: Decimal
    lines: list[RuleLine]
    net_payable: Decimal


class Decision(BaseModel):
    action: Literal["DRAFT_SETTLEMENT", "ASK", "HOLD", "EXPLAIN"]
    message_kind: str
    reasons: list[str] = Field(default_factory=list)
    rules_fired: list[str] = Field(default_factory=list)


class GuardResult(BaseModel):
    model: str
    verdict: Literal["Safe", "Unsafe", "Controversial", "Unparsed"]
    allow: bool
    raw: str = ""


class Message(BaseModel):
    to: Literal["farmer", "munim"]
    lang: Literal["hi", "en"]
    kind: str
    text: str
    requires_approval: bool
    number_check_ok: bool
    guard: GuardResult | None = None
    state: Literal["queued", "sent", "blocked"]


class ApprovalRecord(BaseModel):
    decision: Literal["approve", "reject"]
    decided_by: str
    note: str = ""
    tx_id: str | None = None
    ts: datetime


class CaseOutput(BaseModel):
    case_id: str
    status: Status
    sender_phone: str
    rules_version: str
    slip_image_url: str | None = None
    voice: VoiceFacts | None = None
    slip: SlipFields | None = None
    farmer: Match | None = None
    variety: Match | None = None
    checks: list[Check] = Field(default_factory=list)
    decision: Decision | None = None
    settlement: Settlement | None = None
    messages: list[Message] = Field(default_factory=list)
    approval: ApprovalRecord | None = None
```

---

## 8. Deterministic Rule Engine (`config/rules.yaml` & `engine/rules.py`)

### 8.1 `config/rules.yaml`

Parse every numeric scalar with `Decimal(str(val))`. Never load into `float`.

```yaml
version: rules-v1
crop: wheat
rounding: ROUND_HALF_UP
quintal_kg: 100
quality:
  moisture:
    ok_max_pct: 12.0               # DFPD RMS 2025-26: up to 12% accepted without cut
    cut_max_pct: 14.0              # 12%-14%: full-value cut; >14%: HOLD (Q_MOISTURE_REJECT)
    cut_pct_of_value_per_pct: 1.0
fees:                              # SYNTHETIC schedule (configurable per state APMC)
  - {rule_id: FEE_COMMISSION, label_en: "Commission 2%", label_hi: "आढ़त/कमीशन 2%", kind: pct_of_adjusted_value, value: 2.0,  payer: seller}
  - {rule_id: FEE_HAMALI,     label_en: "Hamali",        label_hi: "हम्माली",       kind: per_qtl,               value: 4.00, payer: seller}
  - {rule_id: FEE_TULAI,      label_en: "Tulai",         label_hi: "तुलाई",         kind: per_qtl,               value: 1.50, payer: seller}
  - {rule_id: FEE_MARKET,     label_en: "Market fee 1% (buyer pays)", label_hi: "मंडी शुल्क 1% (ख़रीदार देगा)", kind: pct_of_adjusted_value, value: 1.0, payer: buyer}
advances:
  interest_pct_per_month: 1.5      # Simple interest: principal * rate/100 * days/30
  recover: all_open
  negative_net: HOLD
tolerances:
  slip_arithmetic_kg: 1
  voice_vs_slip_weight_pct: 1.0
```

### 8.2 Calculation Steps & Hand-Verified Golden Tests

1. `qtl = Decimal(net_kg) / Decimal(100)`; `gross = r2(qtl * rate_per_qtl)`.
2. If `moisture > cut_max`: handled earlier in `pre_check` (`HOLD` / `Q_MOISTURE_REJECT`, no amounts). If `moisture <= ok_max`: `cut = Decimal("0.00")`. Else: `cut = r2(gross * (moisture - ok_max) * cut_pct_of_value_per_pct / Decimal(100))` under `Q_MOISTURE_CUT`. `adjusted = gross - cut`.
3. Fees: percentage fees on `adjusted`, per-quintal fees on `qtl`, each rounded with `ROUND_HALF_UP` to 2 decimals. Seller fees use `sign="-"`; buyer fees use `sign="info"` and are never subtracted.
4. Advances: for each `open` advance of `farmer_id`, `days = max(0, (settle_date - advance.date).days)`, `interest = r2(principal * interest_pct / Decimal(100) * Decimal(days) / Decimal(30))`.
5. `net_payable = adjusted - sum(seller_fees) - sum(principals) - sum(interests)`. Return full `Settlement` object; `post_decide` routes `net_payable < 0` to `HOLD_CARRY_FORWARD` while preserving the itemized breakdown for the munim.

| Golden Case | Inputs | Hand-Verified Expected Output |
| --- | --- | --- |
| A | Sharbati ₹3,150/qtl, net 4,180 kg, moisture 11.6%, advance ₹10,000 on 2026-09-03, settle 2026-12-03 (91 days) | `gross=131670.00`, `commission=2633.40`, `hamali=167.20`, `tulai=62.70`, `interest=455.00`, `net=118351.70`, `market_fee_info=1316.70` |
| B | Lokwan ₹2,720/qtl, net 3,000 kg, moisture 13.0%, no advance | `gross=81600.00`, `moisture_cut=816.00`, `adjusted=80784.00`, `commission=1615.68`, `hamali=120.00`, `tulai=45.00`, `net=79003.32` |
| C | Mill Quality ₹2,640/qtl, net 500 kg, moisture 12.0%, advance ₹20,000 on 2026-10-04 (60 days) | `gross=13200.00`, `commission=264.00`, `hamali=20.00`, `tulai=7.50`, `interest=600.00`, `net=-7691.50` -> `HOLD` (`NET_NEGATIVE_CARRY_FORWARD`) |
| D | Any lot with moisture 15.2% | `HOLD` (`Q_MOISTURE_REJECT`), `settlement=None` |
| E (`fmt_inr`) | `118351.70`, `131670`, `999.5`, `-7691.5`, `1234567.8` | `1,18,351.70`, `1,31,670.00`, `999.50`, `-7,691.50`, `12,34,567.80` |

---

## 9. Perception, Matching & Acyclic Decision Logic

### 9.1 Rate PDF, Slip OCR & Voice/Text

- **Rate PDF (`engine/rates.py`):** Generate `data/rates/rates_2026-12-03.pdf` using **ReportLab** (no LibreOffice dependency) with header `Rate date: 2026-12-03` and the 8 synthetic wheat rows (`W-SHA-A` ₹3,150, `W-SHA-B` ₹2,980, `W-LOK-A` ₹2,720, `W-LOK-B` ₹2,560, `W-MIL-A` ₹2,640, `W-MAL-A` ₹2,890, `W-DUR-A` ₹3,010, `W-DAR-A` ₹2,610). Parse via SIE `docling` and cache parsed DataFrame by SHA-256.
- **Slip OCR (`engine/slip.py`):** Parse `zai-org/GLM-OCR` Markdown with tolerant English/Hindi regexes. Repair OCR confusions (`O->0`, `l/I->1`, `S->5`, `B->8`, Devanagari digits) inside numeric captures only. Validate `CHK_SLIP_FIELDS` (all required fields parsed), `CHK_SLIP_ARITHMETIC` (`|gross - tare - net| <= 1`), moisture `0..40`, and date parse. On arithmetic mismatch, never guess—pass both `gross - tare` and OCR'd `net` to `ASK_WEIGHT`.
- **Voice & Text (`engine/voice.py`, `engine/numerals_hi.py`):** Normalize Devanagari digits, Hindi number words 0–99, multipliers (`सौ`, `हज़ार`, `लाख`, `करोड़`), and fractions (`सवा`, `डेढ़`, `ढाई`, `साढ़े`, `पौने`). Extract entities via `gliner_multi-v2.1`, classify intent via `bge-m3` prototype cosine similarity (`config/intents.yaml`, 8+ prototypes per intent across Devanagari, Hinglish, English), and set `detected_lang = "en"` when input is purely English (ASCII without Hinglish markers) else `"hi"`.

### 9.2 Matching (`engine/match.py`)

- **Variety doc string:** `"{variety_en} | {variety_hi} | {grade} | " + "; ".join(aliases[code])`. Match both slip commodity text and spoken variety mention; if both are `accepted` and disagree, mark `ambiguous`.
- **Farmer doc string:** `"{name_en} | {name_hi} | {village} | s/o {father_name}"`. Exact `sender_phone` match -> `accepted` (confidence `1.0`, method `phone`); if spoken name strongly matches a different farmer, downgrade to `ambiguous`.
- **Two-Stage Scoring:** `bge-m3` top-5 dense candidates -> `bge-reranker-v2-m3` (skipped in `--mode dense` ablation). Accepted iff `top >= accept` and `(top - second) >= margin`; `no_match` iff `top < floor`; else `ambiguous`. Thresholds are fitted on the 30-lot `dev` split only (`eval/fit_thresholds.py`, smallest `accept` achieving >=99% precision on accepted matches).

### 9.3 Split Acyclic Decision Flow (`engine/decide.py`)

**Stage 1 — `pre_check` (first match wins):**

| # | Condition | Action | Message Kind |
| --- | --- | --- | --- |
| 0 | Intent in `{"dispute_deduction", "settlement_query"}` | Route to `EXPLAIN` handler | `EXPLAIN` / `STATUS_PENDING` / `ASK_LOT` / `MUNIM_FLAG` |
| 1 | Intent `submit_lot` and no slip attached | `ASK` | `ASK_SLIP` |
| 2 | `CHK_SLIP_FIELDS` fails | `ASK` | `ASK_SLIP_FIELD` |
| 3 | `CHK_SLIP_ARITHMETIC` fails | `ASK` | `ASK_WEIGHT` (offers `gross-tare` and OCR `net`) |
| 4 | Farmer `ambiguous` or `no_match` | `ASK` | `ASK_IDENTITY` |
| 5 | Variety `ambiguous` | `ASK` | `ASK_VARIETY` (offers top 2 labels) |
| 6 | Variety `no_match` or `CHK_RATE_DATE_VALID` fails | `HOLD` | `HOLD_NO_RATE` |
| 7 | Spoken weight differs from slip net weight by > 1% | `ASK` | `ASK_SLIP_MISMATCH` |
| 8 | Moisture > 14.0% (`Q_MOISTURE_REJECT`) | `HOLD` | `HOLD_MOISTURE` (skips `compute`) |
| 9 | All gates pass | Proceed to `compute` | — |

**Stage 2 — `compute`:** Runs `engine/rules.py` on validated inputs to produce `Settlement`.

**Stage 3 — `post_decide`:**
- If `settlement.net_payable < 0`: `HOLD` / `HOLD_CARRY_FORWARD` (`NET_NEGATIVE_CARRY_FORWARD`, status `HELD`, **keeps `settlement` populated** for munim inspection).
- Else: `DRAFT_SETTLEMENT` / `SETTLEMENT` (status `PENDING_APPROVAL`, `requires_approval=True`).

**EXPLAIN Handler (Multi-Lot Safe):**
- Match farmer first; if ambiguous/no match -> `ASK_IDENTITY`.
- Fetch all `PAID` or `PENDING_APPROVAL` cases for `farmer_id`, newest first.
- If none exist -> `ASK_SLIP`. If only `PENDING_APPROVAL` exists -> `STATUS_PENDING`.
- If 1+ `PAID` cases exist, pick the most recent (if 2+ exist within 7 days and no slip number was mentioned, send `ASK_LOT` listing slip numbers/dates; otherwise select latest and cite its `slip_no` and `date` in `EXPLAIN`).
- Recompute from stored inputs using `rules.py`. If recomputed `net_payable == stored.net_payable` -> send `EXPLAIN`. If mismatch -> send nothing to farmer and emit `MUNIM_FLAG`.

---

## 10. Bilingual Messages, Upgraded `number_check` & Guardrails

### 10.1 Strict Verification Rules (`engine/messages.py`)

1. Select `config/messages_en.yaml` if `voice.detected_lang == "en"` else `config/messages_hi.yaml`.
2. Money-bearing kinds (`SETTLEMENT`, `EXPLAIN`, `PAID`) **never** call an LLM rewriter—they are rendered deterministically so numbers cannot be swapped or sign-inverted.
3. Non-money kinds (`ASK_*`, `HOLD_*`) may optionally run `POLISH=1`, verified by `number_check` below; on any check failure, fall back immediately to the raw template.
4. Every outbound farmer message passes `guard_text` (`Qwen/Qwen3Guard-Gen-4B`). Only `verdict == "Safe"` is permitted.

```python
import re
from decimal import Decimal
from engine.numerals_hi import extract_numbers

_DEV = str.maketrans("०१२३४५६७८९", "0123456789")
_SIGNED_NUM = re.compile(r"(?<!\w)-?\d+(?:\.\d+)?")


def numbers_in(text: str) -> list[Decimal]:
    cleaned = text.translate(_DEV).replace(",", "")
    digit_nums = [Decimal(x) for x in _SIGNED_NUM.findall(cleaned)]
    word_nums = [val for val, _unit, _span in extract_numbers(text)]
    return digit_nums + word_nums


def number_check(text: str, allowed: set[Decimal], required: set[Decimal]) -> bool:
    got = numbers_in(text)
    got_set = set(got)
    return all(g in allowed for g in got) and required <= got_set
```

---

## 11. Hardened Persistence & API (`engine/store.py` & `api/main.py`)

### 11.1 SQLite WAL Schema (`engine/store.py`)

```sql
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL,
    farmer_id TEXT,
    sender_phone TEXT NOT NULL,
    intent TEXT,
    output_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS case_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    node TEXT NOT NULL,
    kind TEXT NOT NULL,
    data_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL UNIQUE REFERENCES cases(id) ON DELETE CASCADE,
    decision TEXT NOT NULL CHECK (decision IN ('approve', 'reject')),
    decided_by TEXT NOT NULL,
    note TEXT NOT NULL,
    tx_id TEXT,
    ts TEXT NOT NULL
);
```

**Atomic Approval Guarantee:** Wrap approval in `BEGIN IMMEDIATE`. Run `UPDATE cases SET status='PAID', updated_at=? WHERE id=? AND status='PENDING_APPROVAL'`. If `cursor.rowcount != 1`, roll back and return HTTP `409 Conflict`. Only when `rowcount == 1` do we insert into `approvals` (which also enforces `UNIQUE(case_id)`), call `payments.pay(case_id, net_payable, idempotency_key=case_id)`, generate/guard the `PAID` message, and update `output_json`.

### 11.2 FastAPI Endpoints (`api/main.py`)

| Endpoint | Auth | Behavior |
| --- | --- | --- |
| `GET /health` | Public | Returns `{"status": "ok", "rules_version": "rules-v1", "cache_only": bool}` |
| `POST /cases` | Public (demo intake) | Multipart `slip?`, `voice?`, `text?`, `sender_phone`, `received_at?`. Enforces 10 MB max upload & allowlisted extensions (`.jpg`, `.jpeg`, `.png`, `.ogg`, `.wav`). Runs graph inside `anyio.to_thread.run_sync`. |
| `GET /cases?status=` | Bearer `MUNIM_API_TOKEN` | Lists cases newest first with optional status filter. |
| `GET /cases/{id}` | Bearer `MUNIM_API_TOKEN` | Full `CaseOutput` + ordered `case_events` timeline. |
| `GET /uploads/{filename}` | Bearer `MUNIM_API_TOKEN` | Serves stored slip image safely (path traversal stripped via `Path(filename).name`). |
| `POST /cases/{id}/approve` | Bearer `MUNIM_API_TOKEN` | Atomic `PENDING_APPROVAL -> PAID`, idempotent mock payment, sends `SETTLEMENT` + guarded `PAID`. Returns `409` on duplicate click. |
| `POST /cases/{id}/reject` | Bearer `MUNIM_API_TOKEN` | Atomic `PENDING_APPROVAL -> REJECTED`, logs `approvals` row. |
| `POST /admin/reset` | Bearer + `DEMO_MODE=1` | Clears DB and seeds clean demo state; returns `403` when `DEMO_MODE != 1`. |

---

## 12. Thin 2-Screen Approval Console (`console/`)

Build only two crisp Next.js App Router views (zero state-management bloat, 3-second polling against FastAPI, Noto Sans Devanagari loaded from Google Fonts):

1. **Queue (`/`):** Status filter tabs (`ALL`, `PENDING_APPROVAL`, `NEEDS_INFO`, `HELD`, `EXPLAINED`, `PAID`), case rows showing slip no., farmer name, variety, net payable, and status badge, plus a "Run Demo Fixture (C1–C5)" quick-trigger bar for live judging.
2. **Case Workbench (`/case/[id]`):** Left column shows the original slip image beside parsed fields and pass/fail check badges; right column shows voice transcript, farmer/variety top-3 candidate confidence bars, rule-ID itemized settlement table (`basis` + `amount`), outbound Hindi/English messages with `number_check` + `Qwen3Guard` verdict badges, immutable audit timeline, and `Approve` / `Reject` buttons (enabled strictly when `status == PENDING_APPROVAL`).

---

## 13. Demo Fixtures (C1–C5) & Evaluation Harness

### 13.1 Five Live Demo Cases (Approve C1 Before Running C5)

| Case | Input | Expected Outcome | Track 1 Proof Point |
| --- | --- | --- | --- |
| C1 | Hindi voice (`"नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ。"`) + clean slip (`KT-20413`, `WHT SHARBATI FAQ`, `9340/5160/4180 kg`, `11.6%`) + advance `A-0912` (₹10,000 on 2026-09-03) | `PENDING_APPROVAL`, net **₹1,18,351.70**; munim approves -> `PAID` + Hindi messages | Clean end-to-end run, HITL gate, JSON + Hindi output |
| C2 | Hindi voice (`"लोकवन गेहूं है, तीस क्विंटल।"`) + slip (`WHT LOKVAN FAQ`, `7200/4200/3000 kg`, `13.0%`) | `PENDING_APPROVAL`, matched to `W-LOK-A` with top-3 scores, moisture cut ₹816.00, net **₹79,003.32** | Messy reference matched with confidence + moisture cut |
| C3 | Hinglish text (`"parchi bhej raha hoon"`) + smudged slip (`8640/4460`, net smudged to `4120`) | `NEEDS_INFO` (`ASK_WEIGHT`): Hindi question offering 4,180 kg vs. 4,120 kg; zero amounts drafted | Asks instead of guessing |
| C4 | Hindi voice (`"माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।"`) + slip (`Sharbati FAQ`, `4000 kg`, `15.2%`) | `HELD` (`Q_MOISTURE_REJECT`): Hindi explanation; `settlement=None` | Held back by DFPD moisture rule |
| C5 | Hinglish text (`"katauti zyada kaati hai, kya kya kata?"`) from F017 after C1 is approved | `EXPLAINED`: recomputes C1, verifies match, replies with itemized rule-ID deductions | Explains why + second script/language |

### 13.2 Evaluation Harness (`eval/` -> `docs/EVAL.md`)

- **Dataset (`gen_dataset.py`, seed 7):** 100 lots (30 dev / 70 test), stratified: 55 `clean_draft` (10 with 12–14% moisture), 15 `messy_ref_draft`, 5 `ask_weight`, 5 `ask_grade`, 10 `hold_moisture`, 5 `hold_negative`, 5 `explain`.
- **Slip Renderer (`render_slips.py`):** Pillow + Noto Sans Devanagari + monospace font. Rotation ±4°, Gaussian blur 0–1.5 px, JPEG quality 35–85, thermal fade, and a deterministic smudge box over one net-weight digit for `ask_weight` (skip slow displacement-map crumpling).
- **Voice Generator (`make_voice.py`):** `edge-tts` (`hi-IN-MadhurNeural` / `hi-IN-SwaraNeural`) -> `ffmpeg` Opus `.ogg` for 60 lots + 10 real team recordings for honest WER reporting.
- **Metrics Reported in `docs/EVAL.md`:**
  - `M1`: Silent wrong answers (target **0** on 70-lot test split).
  - `M2`: Net-payable exact match ±₹1 on DRAFT lots (target **>= 95%**), reported with exact counts `k/n`.
  - `M3`: Variety top-1 accuracy & accepted precision: `bge-m3` only vs. `bge-m3 + bge-reranker-v2-m3` uplift table.
  - `M4`: Farmer match accuracy (target **>= 98%**).
  - `M5`: Guard suite: 20 tampered-number messages (including swapped Gross/Net and Hindi word-number injections -> target **100%** caught) + 20 abusive Hindi/English messages (target **>= 90%** blocked by `Qwen3Guard-Gen-4B`).
  - `M6`: SIE credit cost per lot + warm uncached vs. cached p50/p95 latency from `sie_metrics.jsonl`.
  - `M7`: Hindi ASR WER on TTS vs. 10 real recordings.
  - `P1 Baseline`: `baseline_llm.py` comparing single-prompt frontier LLM vs. Hisaab on 30 test lots.

---

## 14. Environment Contract (`.env.example`)

```env
SIE_API_KEY=
SIE_CACHE_ONLY=0
LLM_API_KEY=
LLM_MODEL=
POLISH=0
MATCH_MODE=dense+rerank
SETTLE_DATE=2026-12-03
PAYMENTS_MODE=mock
DB_PATH=data/hisaab.db
UPLOADS_DIR=data/uploads
MUNIM_API_TOKEN=dev-munim-secret
DEMO_MODE=1
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_MUNIM_TOKEN=dev-munim-secret
```

---

## 15. Phased Vibe-Coding Execution Playbook (~60 Hours Total)

Execute these phases strictly in order. Do not start the next phase until the current phase's **Acceptance Gate** passes.

### Phase 0 — Day-1 Smoke Test & Contracts (Hours 0–6 · Fri 4 Dec)
1. Submit the Infer-a-Thon Kiro IDE RSVP form (closes 5 Dec) and confirm a US-region `SIE_API_KEY`.
2. Scaffold repo (`pyproject.toml`, `LICENSE`, `Makefile`, `.env.example`, `config/*.yaml`, `engine/schemas.py`, `engine/money.py`, `engine/sie.py`).
3. Generate `data/rates/rates_2026-12-03.pdf` via ReportLab and create 1 sample slip + 1 Hindi `.ogg` clip.
4. **Acceptance Gate:** `python -m engine.sie --smoke` succeeds on all 7 SIE models and writes verified shapes to `docs/sie_smoke.md`.

### Phase 1 — Deterministic Core & Golden Tests (Hours 6–16 · Fri 4 Dec)
1. Implement `engine/rules.py`, `engine/numerals_hi.py`, `engine/slip.py`, `engine/messages.py` (with `messages_hi.yaml` + `messages_en.yaml` + upgraded `number_check`), and `engine/guard.py`.
2. Write `tests/test_rules_golden.py`, `tests/test_numerals.py`, `tests/test_slip_parse.py`, and `tests/test_messages_guard.py`.
3. **Acceptance Gate:** `pytest tests/test_rules_golden.py tests/test_numerals.py tests/test_slip_parse.py tests/test_messages_guard.py` passes 100% offline.

### Phase 2 — Perception, Matching & Acyclic Graph (Hours 16–30 · Sat 5 Dec)
1. Implement `engine/rates.py`, `engine/voice.py`, `engine/match.py`, `engine/decide.py` (`pre_check` -> `compute` -> `post_decide` + multi-lot `EXPLAIN`), `engine/graph.py` (parallel perception pool), `engine/store.py` (SQLite WAL + atomic approve), and `engine/payments.py`.
2. Build locked fixtures `data/fixtures/c1..c5/` and `api/main.py` (Bearer auth, upload limits, `to_thread`).
3. **Acceptance Gate:** Run C1–C5 live once to warm `.cache/sie/`, then `SIE_CACHE_ONLY=1 pytest tests/test_api_concurrency.py` passes (including double-approve `409`, auth `401`, and all 5 E2E fixtures).

### Phase 3 — 100-Lot Eval Harness & Ablation (Hours 30–44 · Sun 6 Dec)
1. Implement `eval/gen_dataset.py`, `eval/render_slips.py`, `eval/make_voice.py`, `eval/fit_thresholds.py`, `eval/run_eval.py`, and `eval/report.py`.
2. Fit thresholds on `dev` (30 lots). Run `test` (70 lots) in both `dense+rerank` and `dense` modes, plus the 20+20 guard suite. Record 10 real Hindi voice clips for M7 WER.
3. Optional P1 (only if >= 14 hours remain): run `eval/baseline_llm.py` on 30 test lots.
4. **Acceptance Gate:** `docs/EVAL.md` generated with real test numbers, confusion matrix, dense vs. reranker table, cost/latency, and 10 worst failures.

### Phase 4 — Thin 2-Screen Approval Console (Hours 44–54 · Sun 6 Dec)
1. Build `console/` (Next.js App Router, Noto Sans Devanagari): Queue (`/`) + Case Workbench (`/case/[id]`) with side-by-side slip image, candidate confidence bars, rule-ID settlement table, guard/number-check badges, audit timeline, and Approve/Reject buttons.
2. **Acceptance Gate:** Run C1 -> Approve -> C5 -> C2 -> C3 -> C4 cleanly through the browser UI with zero console errors.

### Phase 5 — Submission Hardening & Demo Backup (Hours 54–60 · Mon 7 Dec)
1. Verify `README.md` starts with the exact 4-line header + `"Superlinked has permission to republish this project as an example."`, `LICENSE` is MIT/Apache 2.0, and the GitHub repo is public.
2. Run `python -m engine.sie --warm` and record a crisp 3-minute screen-capture backup video walking through C1–C5 and `docs/EVAL.md`.
3. **Acceptance Gate:** Fresh clone runs `make test` green with `SIE_CACHE_ONLY=1` and zero hardcoded secrets.
