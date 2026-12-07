# Hisaab — Project Progress Report

**Reference Specification:** [hisaab_master_spec.md](../hisaab_master_spec.md)  
**Public Repository:** `origin` -> `https://github.com/farhanmallik05/hisaab` (`main`)  
**Live Production Frontend:** https://hisaab-mandi.vercel.app (`/` Interactive Sandbox + `/console` Munim Queue)  
**Live Production API:** https://hisaab-api-mu.vercel.app (FastAPI + Fluid Compute, `SIE_CACHE_ONLY=1`, `DEMO_MODE=1`)

---

## 1. Executive Status Summary

Hisaab has progressed from initial scaffolding on **2026-12-04** (`1f5f54d`) through full 7-model SIE integration, 100-lot evaluation + frontier-LLM baseline comparison, audit hardening (`02f6d85`), WhatsApp Cloud webhook intake/delivery + immutable OCR overrides + `"Issue Advance"`, a scroll-choreographed Next.js landing sandbox (`/`), single/multi-container Docker configs, public Vercel deployment, and a 10-clip multi-condition Hindi ASR & semantic slot benchmark (`eval/voice_bench.py`).

- **Offline Test Suite (`SIE_API_KEY=""`, `SIE_CACHE_ONLY="1"`):** **29 passed** (`0` failed, `0` skipped) covering deterministic rules, Hindi numerals & phonetic Whisper variants, slip parsing, `number_check` + `Qwen3Guard`, SQLite WAL concurrency (`409` double-approve & double-advance guards), immutable `resolved_overrides`, WhatsApp webhooks/templates, `/eval`, and `/guard/redteam-test`.
- **Console Typegen, TypeScript, ESLint & Production Build:** `npx next typegen`, `npx tsc --noEmit`, `npm run lint` (`0` errors, `0` warnings), and `npm run build` pass cleanly.
- **Live Vercel Production Deployment Verified End-to-End:** `https://hisaab-mandi.vercel.app` and `https://hisaab-api-mu.vercel.app` pass live E2E checks (`/`, `/console`, `/api/eval`, `/api/hisaab/health?deep=1`, BFF allowlist `400`, slip image proxy, `C1` race `[200, 409]`, `C5` `EXPLAINED`, `C3` override preserving immutable OCR, `/whatsapp/simulate`, and all 4 `/guard/redteam-test` checks).
- **GitHub Actions CI & Docker Compose Validation:** Automated CI ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs offline `pytest`, frontend `typegen + tsc + lint + build`, and full Docker Compose container build + HTTP smoke test on every push to `main`.

---

## 2. Milestone Timeline

| Commit / Stage | Date | Milestone Delivered | Status |
| --- | --- | --- | --- |
| `1f5f54d` | 2026-12-04 | Repo scaffolding (`pyproject.toml`, MIT `LICENSE`, `Makefile`, configs, `hisaab_master_spec.md`) | Done & Pushed |
| `1e75a61` | 2026-12-04 | Deterministic `Decimal` rules (`engine/rules.py`, `money.py`), Hindi numerals (`numerals_hi.py`), `GLM-OCR` slip parser (`slip.py`), `number_check` + `Qwen3Guard` (`messages.py`, `guard.py`), `SIEClient` + disk cache (`sie.py`), LangGraph pipeline (`graph.py`, `decide.py`), SQLite WAL store (`store.py`) | Done & Pushed |
| `9acba70` -> `4241518` | 2026-12-04 | FastAPI REST service ([api/main.py](../api/main.py)) + Next.js 15 Munim Console | Done & Pushed |
| `370ad06` -> `6c211e2` | 2026-12-04 to 12-05 | C1–C5 locked fixtures, 100-lot eval harness, live 7-model SIE smoke ([sie_smoke.md](sie_smoke.md)), threshold calibration, 30-lot `Qwen3.8-27B-FP8` baseline | Done & Pushed |
| `02f6d85` | 2026-12-06 | Audit hardening: stateful advance recovery (`409`), `/export.csv` (Tally/Marg), `_lexicon_ner_fallback()`, BFF proxy (`/api/hisaab/[...path]`), `RATE_LIMIT_RPM`, `/health?deep=1` | Done & Pushed |
| `43358dc` -> `cbddef9` | 2026-12-06 | Landing demo (`/` + `XRayPipeline` + `JudgeSandbox`), WhatsApp webhook & template gating ([engine/whatsapp.py](../engine/whatsapp.py)), `resolved_overrides`, `"Issue Advance"`, SQLite indexing & embedding matrix caches, [render.yaml](../render.yaml), root [Dockerfile](../Dockerfile), Vercel FastAPI/Next.js config | Done & Pushed |
| `7599f71` -> `9bc2046` | 2026-12-06 | Live Vercel deployment verified (`hisaab-mandi.vercel.app` & `hisaab-api-mu.vercel.app`), event-agnostic branding cleanup across UI/docs/deck, GitHub CI green | Done & Pushed |
| *Current Refinement* | 2026-12-07 | Expanded 10-clip multi-condition Hindi ASR & semantic slot benchmark ([eval/voice_bench.py](../eval/voice_bench.py)), phonetic Whisper fraction repair (`साधे 38 -> 38.5`), refreshed [EVAL.md](EVAL.md), and Docker Compose CI build + HTTP verification in [.github/workflows/ci.yml](../.github/workflows/ci.yml) | Verified & Deploying |

---

## 3. Spec Phase & Acceptance Gate Audit (`hisaab_master_spec.md`)

| Spec Phase | Required Gate / Deliverable | Observed Current Evidence | Gate Status |
| --- | --- | --- | --- |
| **Phase 0:** Day-1 Smoke | `python -m engine.sie --smoke` on 7 SIE models -> [sie_smoke.md](sie_smoke.md) | Live latencies recorded across all 7 SIE models (`tencent/R3-rerank-0.6b` used where `bge-reranker-v2-m3` returned 404) | **PASS** |
| **Phase 1:** Core & Golden Tests | Golden math, numerals, multi-vendor slip parse, 20+ tampered-number & guard tests pass offline | `33/33` total pytest suite passes offline (`SIE_CACHE_ONLY=1`), including partial advance rollover, `PostgresStore` routing, `X-Hisaab-Body-Hash`, & SIE degraded queue | **PASS** |
| **Phase 2:** Perception, Graph & API | Locked C1–C5 fixtures + concurrency `409` + Bearer `401` + partial recovery pass offline | `test_api_concurrency.py` (6) + `test_whatsapp_and_overrides.py` (7) pass offline | **PASS** |
| **Phase 3:** 100-Lot Eval & Voice Suite | 30 dev / 70 test report in [EVAL.md](EVAL.md), baseline, cost, latency, voice benchmark, field pilot CLI | `0/70` silent wrong, `48/49` (`98.0%`) net exact vs `0/30` Qwen3.8 baseline; `10`-clip multi-condition voice benchmark achieves `5.4%` normalized WER & `10/10` intent/weight extraction (`0` human mic clips collected yet — [FIELD_PILOT_PROTOCOL.md](FIELD_PILOT_PROTOCOL.md)) | **PASS (Synthetic) / Pilot Protocol Ready** |
| **Phase 4:** Landing, Onboarding & Console | Split animated hero preview, 5-step Guided Onboarding Tour, Multi-Crop APMC Studio, Queue (`/console`), Workbench (`/case/[id]`) | `typegen`, `tsc --noEmit`, `eslint` (`0` warnings), `next build`, Playwright E2E + Axe WCAG audit, and live Vercel E2E all pass | **PASS** |
| **Phase 5:** Security, Postgres & CI | Signed Operator Auth (`MUNIM_CONSOLE_PASSWORD`), `PostgresStore` (`DATABASE_URL`), SMS fallback, CI + Docker + Playwright | Live on Vercel (`https://hisaab-mandi.vercel.app`), GitHub Actions CI green with Docker Compose & Playwright E2E verification | **PASS** |

---

## 4. Measured Metrics Snapshot ([EVAL.md](EVAL.md))

| Metric | Measured Result | Exact Counts | Target |
| --- | --- | --- | --- |
| **M1: Silent Wrong Answers (70-lot test)** | **0** | `0/70` | `0` |
| **M2: Net-Payable Exact Match (±₹1)** | **98.0%** *(₹0.00 error on drafted)* | `48/49` *(LOT-064 held safely)* | `>= 95%` |
| **M3: Variety Top-1 (`dense+rerank`)** | **98.4%** *(vs. `96.8%` dense)* | `61/62` *(vs. `60/62` dense)* | — |
| **M3: Variety Accepted Precision** | **100.0%** | `61/61` *(vs. `59/59` dense)* | `>= 99%` |
| **M4: Farmer Match Accuracy** | **100.0%** | `70/70` | `>= 98%` |
| **M5a: Tampered-Number Catch Rate** | **100.0%** | `20/20` | `100%` |
| **M5b: Abusive Guard Block Rate (`Qwen3Guard`)** | **100.0%** | `20/20` | `>= 90%` |
| **M7: Hindi ASR Multi-Condition Suite (Synthetic TTS)** | **16.1% Raw · 5.4% Normalized WER** | `10` clips · `10/10` intent · `10/10` weight slots *(0 human mic)* | — |
| **Single-Prompt LLM Baseline (`Qwen/Qwen3.8-27B-FP8`)** | **0.0%** exact (`max err ₹1,24,909.34`) | `0/30` exact, `30/30` silent wrong (`1325 ms` avg) | — |
| **SIE Warm Latency & Cumulative Cost** | **484 ms p50** / `1450 ms p95` | `671` warm calls (`4122` credits, ~`6.14`/call); `20298` cached | — |

---

## 5. Field Pilot & Live Channel Checklist

1. **Human Microphone Farmer Audio (`data/voice_real/`) & Field Interviews:** All 10 clips in [voice_bench_summary.json](../eval/results/voice_bench_summary.json) use synthetic multi-voice/noisy TTS (`hi-IN-MadhurNeural`, `hi-IN-SwaraNeural` + `ffmpeg` noise/phone-band). Recording 20 real mandi clips + 10 physical weighbridges + 5 munim interviews into `data/voice_real/` via `python -m eval.collect_pilot` ([FIELD_PILOT_PROTOCOL.md](FIELD_PILOT_PROTOCOL.md)) remains the required on-site shadow-pilot validation step.
2. **Production Credentials Activation:** Operator session auth (`MUNIM_CONSOLE_PASSWORD` / `DEMO_MODE=0`), persistent Postgres (`DATABASE_URL` with `pip install 'hisaab[postgres]'`), and Redis/durable cache are built in and verified — wire live environment secrets during deployment provisioning.
3. **Live Channel & Bank Payout Wiring:** Validate live Meta Cloud Graph API credentials (`WHATSAPP_MODE=live`; SMS fallback is already generated on `blocked_unapproved`) and replace mock payouts (`engine/payments.py`) with bank NEFT/RTGS batch exports or RazorpayX.
4. **Demo Video Capture:** Record a 90-second screen capture following [SUBMISSION.md](SUBMISSION.md) against `https://hisaab-mandi.vercel.app`.
