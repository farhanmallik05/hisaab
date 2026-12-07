# Hisaab — Mandi Settlement & Dispute Resolution Agent

**Deterministic Multimodal Grain Settlement & WhatsApp Dispute Agent**

- **Workflow:** An arhtiya's munim (accountant) manually settles wheat lots after the mandi auction from weighbridge slips (*kanta parchis*), daily rate sheets, and farmer advance ledgers—then fields nonstop "mera hisaab kitna bana?" calls and deduction disputes.
- **Input:** Weighbridge-slip photo (`.jpg`), daily rate-list PDF (`.pdf`), farmers and advances ledgers (`.csv`), plus WhatsApp-style Hindi voice notes (`.ogg`), Hinglish text, or English text from field clerks and farmers.
- **Action:** Extracts typed records with SIE specialist models, matches messy variety/farmer references with calibrated confidence thresholds, computes rule-tagged settlements in deterministic `Decimal` Python, asks one precise clarifying question when evidence is unclear, holds lots that violate rules, and queues payouts behind atomic human-in-the-loop munim approval.
- **Proof:** Labelled 100-lot evaluation (30 dev / 70 test) reporting exact-match net payable (±₹1), zero silent wrong answers, dense vs. `bge-reranker-v2-m3` uplift, 40-case guard/number-check catch rate, warm vs. cached latency, SIE credit cost per lot, and a 30-lot frontier-LLM baseline comparison.

Hisaab is a WhatsApp-native multimodal intake, verification, and dispute-resolution agent that sits in front of an arhtiya's ledger—turning weighbridge slip photos, Hindi voice notes, Hinglish texts, and daily rate PDFs into verified, rule-traceable settlement JSON behind atomic munim approval.

## Architecture & Invariants

- **Zero LLM Math:** All currency, weight, moisture cut (DFPD RMS 2025-26: <=12% accepted, 12–14% full-value cut, >14% `Q_MOISTURE_REJECT`), fee, and simple-interest advance calculations run in deterministic `decimal.Decimal` (`ROUND_HALF_UP`) in [engine/rules.py](engine/rules.py).
- **Zero LLM Rewriting on Money Messages:** `SETTLEMENT`, `EXPLAIN`, and `PAID` messages render strictly from bilingual templates ([config/messages_hi.yaml](config/messages_hi.yaml), [config/messages_en.yaml](config/messages_en.yaml)), verified by signed + Hindi-word `number_check` ([engine/messages.py](engine/messages.py)) and `Qwen/Qwen3Guard-Gen-4B` ([engine/guard.py](engine/guard.py)).
- **7 SIE Specialist Models + Multi-Provider Backup ([engine/sie.py](engine/sie.py), [engine/backup_genai.py](engine/backup_genai.py)):** `openai/whisper-large-v3-turbo`, `zai-org/GLM-OCR`, `docling`, `urchade/gliner_multi-v2.1`, `BAAI/bge-m3`, `tencent/R3-rerank-0.6b` *(used on SIE Serverless where `bge-reranker-v2-m3` is unavailable)*, and `Qwen/Qwen3Guard-Gen-4B`, wrapped with SHA-256 disk caching, retry handling, and optional fail-closed GenAI backup (`GEMINI_API_KEY`, `SARVAM_API_KEY`, `GROQ_API_KEY`) for voice ASR, slip OCR, matching, and safety moderation without touching `Decimal` math.
- **Acyclic Graph (`pre_check -> compute -> post_decide`):** Runs parallel perception in `ThreadPoolExecutor`, routes unclear/ambiguous cases to `ASK`, holds broken rules (`>14.0%` moisture or negative net carry-forward) as `HELD`, handles multi-lot `EXPLAIN` recomputation + `ADVANCE_STATUS` (with `"Issue Advance"` via `POST /cases/{id}/issue-advance` and **partial advance recovery / rollover** via `partial_recovery_inr`), supports multi-crop APMC rule schedules (`config/apmc_presets.yaml`, `GET /rules/presets`), resolves `NEEDS_INFO` via `/reply` or immutable `resolved_overrides` (`/resolve`), atomically recovers advances in SQLite or persistent PostgreSQL (`DATABASE_URL` via `engine/store_pg.py`) on `PENDING_APPROVAL -> PAID`, degrades cleanly to `NEEDS_INFO` on uncached/timed-out SIE calls, and exports Tally/Marg CSVs via `/cases/{id}/export.csv`.
- **WhatsApp Cloud Webhook, SMS Fallback & Outbox Guard:** Supports live Meta Cloud webhook verification/ingestion (`GET/POST /webhooks/whatsapp`) + `WHATSAPP_APP_SECRET` HMAC validation alongside an in-console simulated webhook drawer (`/whatsapp/simulate`, `/whatsapp/templates`), generating ready-to-send `sms_fallback_text` copy/SMS actions whenever an outbound template is blocked outside the 24h window.
- **Security & BFF Auth:** Next.js App Router proxies all munim requests through `/api/hisaab/[...path]` server-side with route allowlisting and optional signed HMAC operator session gating (`MUNIM_CONSOLE_PASSWORD` or `DEMO_MODE=0`, keeping `DEMO_MODE=1` seamless for evaluation); `POST /cases` enforces 10 MB upload limits, rate limiting, and `INTAKE_HMAC_SECRET` / `X-Hisaab-Body-Hash` full-payload SHA-256 verification.

## Closest Existing Products

| Product | What It Does Well | What Hisaab Handles That It Does Not |
| --- | --- | --- |
| **MandiGrow** | Offline gate entry, hardware weighbridge serial integration, patti/J-Form billing | Unstructured WhatsApp Hindi voice + smudged slip photos, calibrated abstention, guarded dispute Q&A |
| **CropBiz** | Cloud grain-market accounting, advance deductions, bank payouts | Multimodal OCR + Hindi ASR perception, fuzzy matching with abstention, rule-traceable Hindi Q&A |
| **Marg ERP** | Incumbent SME desktop billing, expense deductions, PDF/Excel import | Voice-first farmer interaction, OCR-to-arithmetic cross-verification, deterministic explanations |
| **e-NAM (SFAC)** | Pan-India APMC electronic auction portal | Arhtiya's private advance/settlement back office & WhatsApp farmer dispute resolution |

## Verified Results Summary ([docs/EVAL.md](docs/EVAL.md) · [docs/sie_smoke.md](docs/sie_smoke.md))

| Metric | Measured Result | Exact Counts |
| --- | --- | --- |
| **M1: Silent Wrong Answers (70-lot test)** | **0** | `0/70` |
| **M2: Net-Payable Exact Match (±₹1)** | **98.0%** *(₹0.00 error on drafted)* | `48/49` *(1 blurred Devanagari OCR slip held safely)* |
| **M3: Variety Uplift (`dense` vs `dense+rerank`)** | **98.4% Top-1 · 100.0% Precision** | `61/62` (`48/49` draft) vs `60/62` (`46/49` draft) |
| **M4: Farmer Match Accuracy** | **100.0%** | `70/70` |
| **M5: Guard & Number-Check Catch Rate** | **100.0%** | `20/20` tampered numbers + `20/20` abusive (`Qwen3Guard`) |
| **M7: Hindi ASR Multi-Condition Suite (`whisper-large-v3-turbo`)** | **16.1% Raw · 5.4% Normalized WER** | `10` synthetic TTS clips (`10/10` intent, `10/10` weight slots) |
| **30-Lot Single-Prompt LLM Baseline (`Qwen/Qwen3.8-27B-FP8`)** | **0.0%** exact (`max err ₹1,24,909.34`) | `0/30` exact, `30/30` silent wrong |
| **SIE Latency & Cost** | **484 ms p50** / `1450 ms p95` warm · **0 ms** cached | ~6.14 credits/call (~30–35 credits/uncached lot; 0 on cache hits) |

## Live Demo Cases (C1–C5)

Triggerable directly from the Next.js Queue bar (**Run Demo Fixture (C1–C5)**) in `data/fixtures/c1..c5/` (approve C1 before running C5):

| Case | Inputs | Outcome & Proof Point |
| --- | --- | --- |
| **C1** | Hindi `.ogg` voice + clean slip (`KT-20413`, `WHT SHARBATI FAQ`, 4,180 kg, 11.6%) + open advance `A-0912` (₹10,000) | `PENDING_APPROVAL` net **₹1,18,351.70** → munim approves → `PAID` + Hindi `PAID` receipt |
| **C2** | Hindi `.ogg` voice + slip (`WHT LOKVAN FAQ`, 3,000 kg, 13.0%) | `PENDING_APPROVAL` matched `W-LOK-A`, moisture cut ₹816.00, net **₹79,003.32** |
| **C3** | Hinglish text (`"parchi bhej raha hoon"`) + smudged slip (`8640/4460`, net smudged `4120`) | `NEEDS_INFO` (`ASK_WEIGHT`): asks 4,180 vs 4,120 kg; `settlement=None` |
| **C4** | Hindi `.ogg` voice + slip (`Sharbati FAQ`, 4,000 kg, 15.2%) | `HELD` (`Q_MOISTURE_REJECT`): DFPD moisture rule hold; `settlement=None` |
| **C5** | Hinglish text (`"katauti zyada kaati hai, kya kya kata?"`) after C1 is `PAID` | `EXPLAINED`: recomputes C1, verifies match, replies with rule-ID breakdown |

## Quickstart

### 1. Run Offline Backend & Browser E2E Suites (No API Key Required — `33 Python tests + Playwright E2E + Axe`)

```bash
# Linux / macOS / Git Bash
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
SIE_CACHE_ONLY=1 pytest -v
```

```powershell
# Windows PowerShell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
$env:SIE_CACHE_ONLY = "1"; .venv\Scripts\pytest.exe -v
```

### 2. Start Backend API, Interactive Landing Demo (`/`) & Munim Console (`/console`)

```bash
# Copy env template (set SIE_CACHE_ONLY=1 for offline cached C1-C5 demo, or add US-region SIE_API_KEY for live SIE)
cp .env.example .env

# Terminal 1: FastAPI backend (http://localhost:8000)
uvicorn api.main:app --host 127.0.0.1 --port 8000

# Terminal 2: Next.js app (http://localhost:3000/ interactive onboarding + landing, http://localhost:3000/console munim queue)
cd console && npm install && npm run dev

# Browser E2E + WCAG accessibility suite (with uvicorn + next running)
cd console && npm run test:e2e
```

### 3. Live SIE, Field Pilot Collection & Evaluation Commands

```bash
python -m engine.sie --smoke
python -m engine.sie --warm --force
python -m eval.fit_thresholds
python -m eval.voice_bench
python -m eval.collect_pilot evaluate   # Evaluate real field recordings in data/voice_real/ (see docs/FIELD_PILOT_PROTOCOL.md)
python -m eval.run_eval --split test --live-guard
python -m eval.baseline_llm
python -m eval.report
```

### 4. Live Deployment & Submission

- **Live Website (Vercel):** https://hisaab-mandi.vercel.app (`/` Landing & Interactive Sandbox, `/console` Munim Queue) backed by FastAPI at https://hisaab-api-mu.vercel.app (`SIE_CACHE_ONLY=1`, `DEMO_MODE=1`).
- **1-Click Render Blueprint (Free Docker Web Service):** Uses [render.yaml](render.yaml) + root [Dockerfile](Dockerfile) to launch both FastAPI (`:8000`) and Next.js (`/` + `/console`) inside a single container.
- **Docker Compose (2-Service Local/VM):** Run `docker compose up --build` ([docker-compose.yml](docker-compose.yml), [Dockerfile.api](Dockerfile.api), [console/Dockerfile](console/Dockerfile)).
- **Submission Fields & Demo Shot List:** See [docs/SUBMISSION.md](docs/SUBMISSION.md) and [docs/PROGRESS_REPORT.md](docs/PROGRESS_REPORT.md).
