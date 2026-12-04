- **Workflow:** An arhtiya's munim (accountant) manually settles wheat lots after the mandi auction from weighbridge slips (*kanta parchis*), daily rate sheets, and farmer advance ledgers—then fields nonstop "mera hisaab kitna bana?" calls and deduction disputes.
- **Input:** Weighbridge-slip photo (`.jpg`), daily rate-list PDF (`.pdf`), farmers and advances ledgers (`.csv`), plus WhatsApp-style Hindi voice notes (`.ogg`), Hinglish text, or English text from field clerks and farmers.
- **Action:** Extracts typed records with SIE specialist models, matches messy variety/farmer references with calibrated confidence thresholds, computes rule-tagged settlements in deterministic `Decimal` Python, asks one precise clarifying question when evidence is unclear, holds lots that violate rules, and queues payouts behind atomic human-in-the-loop munim approval.
- **Proof:** Labelled 100-lot evaluation (30 dev / 70 test) reporting exact-match net payable (±₹1), zero silent wrong answers, dense vs. `bge-reranker-v2-m3` uplift, 40-case guard/number-check catch rate, warm vs. cached latency, SIE credit cost per lot, and a 30-lot frontier-LLM baseline comparison.

Superlinked has permission to republish this project as an example.

# Hisaab — Mandi Settlement & Dispute Resolution Agent

**Infer-a-Thon (Superlinked × GeekRoom) · Track 1: Agentic Businesses in India**

Hisaab is a WhatsApp-native multimodal intake, verification, and dispute-resolution agent that sits in front of an arhtiya's ledger—turning weighbridge slip photos, Hindi voice notes, Hinglish texts, and daily rate PDFs into verified, rule-traceable settlement JSON behind atomic munim approval.

## Architecture & Invariants

- **Zero LLM Math:** All currency, weight, moisture cut, fee, and simple-interest calculations run in deterministic `decimal.Decimal` (`ROUND_HALF_UP`) in [engine/rules.py](engine/rules.py).
- **Zero LLM Rewriting on Money Messages:** `SETTLEMENT`, `EXPLAIN`, and `PAID` messages render strictly from bilingual templates ([config/messages_hi.yaml](config/messages_hi.yaml), [config/messages_en.yaml](config/messages_en.yaml)), verified by signed + Hindi-word `number_check` ([engine/messages.py](engine/messages.py)) and `Qwen/Qwen3Guard-Gen-4B` ([engine/guard.py](engine/guard.py)).
- **7 SIE Specialist Models ([engine/sie.py](engine/sie.py)):** `openai/whisper-large-v3-turbo`, `zai-org/GLM-OCR`, `docling`, `urchade/gliner_multi-v2.1`, `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3`, and `Qwen/Qwen3Guard-Gen-4B`, wrapped with lazy initialization, SHA-256 atomic disk caching, and retry handling.
- **Acyclic Graph (`pre_check -> compute -> post_decide`):** Runs parallel perception in `ThreadPoolExecutor`, routes unclear/ambiguous cases to `ASK`, holds broken rules (`>14.0%` moisture per DFPD RMS 2025-26 or negative net carry-forward) as `HELD`, and gates payouts behind atomic SQLite WAL approval (`PENDING_APPROVAL -> PAID`).

## Closest Existing Products

| Product | What It Does Well | What Hisaab Handles That It Does Not |
| --- | --- | --- |
| **MandiGrow** | Offline gate entry, hardware weighbridge serial integration, patti/J-Form billing | Unstructured WhatsApp Hindi voice + smudged slip photos, calibrated abstention, guarded dispute Q&A |
| **CropBiz** | Cloud grain-market accounting, advance deductions, bank payouts | Multimodal OCR + Hindi ASR perception, fuzzy matching with abstention, rule-traceable Hindi Q&A |
| **Marg ERP** | Incumbent SME desktop billing, expense deductions, PDF/Excel import | Voice-first farmer interaction, OCR-to-arithmetic cross-verification, deterministic explanations |
| **e-NAM (SFAC)** | Pan-India APMC electronic auction portal | Arhtiya's private advance/settlement back office & WhatsApp farmer dispute resolution |

## Quickstart

```bash
# 1. Configure environment
cp .env.example .env
# Add US-region SIE_API_KEY to .env for live SIE calls

# 2. Install Python dependencies (uv or pip)
uv venv .venv
.venv\Scripts\activate
uv pip install -e ".[dev]"

# 3. Run offline test suite (cached SIE mode)
SIE_CACHE_ONLY=1 pytest -v

# 4. Run live SIE smoke test & warm C1-C5 cache (requires SIE_API_KEY)
python -m engine.sie --smoke
python -m engine.sie --warm

# 5. Start FastAPI backend & Next.js Approval Console
uvicorn api.main:app --host 0.0.0.0 --port 8000
cd console && npm install && npm run dev
```

## Evaluation & Demo Cases

- **Live Demo Fixtures (C1–C5):** `data/fixtures/c1..c5/`
- **Evaluation Harness:** `python -m eval.run_eval` -> [docs/EVAL.md](docs/EVAL.md)
- **Live SIE Smoke Log:** `python -m engine.sie --smoke` -> [docs/sie_smoke.md](docs/sie_smoke.md)
