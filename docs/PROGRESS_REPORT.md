# Hisaab — Project Progress Report

**Report Timestamp:** 2026-12-06 19:30 +05:30  
**Submission Deadline:** Monday, 7 December 2026 ([hisaab_master_spec.md](file:///d:/AI-Lab/Hackathon/inferathon/hisaab_master_spec.md))  
**Repository:** `origin` -> `git@github.com:farhanmallik05/hisaab.git` (branch `main`, latest pushed commit `02f6d85`)  
**Workspace Status:** Clean pushed baseline at `02f6d85` **plus 15 local uncommitted files & 6 `.cache/sie/` entries** awaiting review/commit.

---

## 1. Executive Status Summary

Hisaab has progressed from initial repository scaffolding on **2026-12-04** (`1f5f54d`) through full core implementation, live 7-model SIE verification, 100-lot evaluation + frontier-LLM baseline comparison (`0998bb7`, `b3d05b5`), audit hardening (`02f6d85`), and a third wave of workflow closures currently staged locally in the working tree (WhatsApp Cloud intake/delivery + template approval gating, immutable OCR `SlipFields` with `ManualOverride`, and `"Issue Advance"` on `ADVANCE_STATUS` requests).

- **Offline Test Suite (`SIE_API_KEY=""`, `SIE_CACHE_ONLY="1"`):** `28 passed in 11.06s` (0 failed, 0 skipped; observed in latest verification run).
- **Console TypeScript & Production Build:** `npx tsc --noEmit` and `npm run build` passed (`4` routes compiled cleanly); static JS scan confirmed `dev-munim-secret` does not leak into client bundles.
- **Offline End-to-End BFF Proxy Flow:** Verified cleanly over ephemeral ports (`ALL_CHECKS_AND_BFF_E2E_VERIFIED_OK`), covering `C1` payout approval with simulated WhatsApp dispatch, `C3` reply preserving immutable OCR (`4120` kg) with override (`4180` kg), and `/whatsapp/simulate` + `/whatsapp/templates`.
- **Key Operational Caveat:** Three new feature additions from 2026-12-06 live only in the local working tree (`12` modified files, `3` new source/config/test files, `6` cache files) and have **not yet been committed/pushed** to `origin/main` or re-benchmarked in `docs/EVAL.md`.

---

## 2. Milestone Timeline (Observed Git History + Local Workspace)

| Phase / Commit | Date | Milestone Delivered | Status |
| --- | --- | --- | --- |
| `1f5f54d` | 2026-12-04 | Repo scaffolding (`pyproject.toml`, MIT `LICENSE`, `Makefile`, configs, `hisaab_master_spec.md`) | Done & Pushed |
| `1e75a61` | 2026-12-04 | Deterministic `Decimal` rules (`engine/rules.py`, `money.py`), Hindi numerals (`numerals_hi.py`), `GLM-OCR` slip parser (`slip.py`), `number_check` + `Qwen3Guard` (`messages.py`, `guard.py`), `SIEClient` + disk cache (`sie.py`), LangGraph pipeline (`graph.py`, `decide.py`), SQLite WAL store (`store.py`) | Done & Pushed |
| `9acba70` | 2026-12-04 | FastAPI REST service ([api/main.py](file:///d:/AI-Lab/Hackathon/inferathon/api/main.py)) with Bearer auth, 10 MB/MIME upload validation, and `to_thread` async offloading | Done & Pushed |
| `4241518` | 2026-12-04 | Next.js 15 2-screen Munim Console (`/` queue + `/case/[id]` workbench) | Done & Pushed |
| `370ad06` -> `6c211e2` | 2026-12-04 to 12-05 | C1–C5 locked fixtures, 100-lot synthetic dataset + eval harness, live 7-model SIE smoke ([docs/sie_smoke.md](file:///d:/AI-Lab/Hackathon/inferathon/docs/sie_smoke.md)), threshold calibration, 30-lot `Qwen3.8-27B-FP8` baseline (`eval/baseline_llm.py`), JSON inspector, port pinning (`3000`) | Done & Pushed |
| `02f6d85` | 2026-12-06 | Audit hardening: stateful SQLite advance recovery (`409` concurrent guard), `/reply` & `/resolve` exception loops, `/export.csv` (Tally/Marg), `_lexicon_ner_fallback()` for Devanagari NER, calibrated `dense` vs `dense+rerank` ablation, Next.js server-side BFF proxy (`/api/hisaab/[...path]`), `RATE_LIMIT_RPM`, `/health?deep=1`, Dockerfiles & GitHub Actions CI | Done & Pushed |
| *Local Working Tree* | 2026-12-06 | Simulated + optional live WhatsApp Cloud webhook intake/outbound delivery with 24h CSW & template approval gating; immutable OCR `SlipFields` + separate `resolved_overrides` (`ManualOverride`); `"Issue Advance"` transaction & workbench UI (`POST /cases/{id}/issue-advance`) | **Implemented & Tested Locally (Uncommitted)** |

---

## 3. Spec Phase & Acceptance Gate Audit (`hisaab_master_spec.md`)

| Spec Phase | Required Gate / Deliverable | Observed Current Evidence | Gate Status |
| --- | --- | --- | --- |
| **Phase 0:** Day-1 Smoke | `python -m engine.sie --smoke` on 7 SIE models -> [docs/sie_smoke.md](file:///d:/AI-Lab/Hackathon/inferathon/docs/sie_smoke.md) | Live latencies recorded (`docling` 1890 ms, `bge-m3` 378 ms, `R3-rerank-0.6b` 434 ms, `gliner_multi-v2.1` 407 ms, `Qwen3Guard-Gen-4B` 459 ms, `GLM-OCR` 871 ms, `whisper-large-v3-turbo` 1523 ms) | **PASS** *(uses `tencent/R3-rerank-0.6b` where `bge-reranker-v2-m3` returned 404)* |
| **Phase 1:** Core & Golden Tests | Golden math, numerals, slip parse, 20+ tampered-number & guard tests pass offline | `test_rules_golden.py` (5), `test_numerals.py` (4), `test_slip_parse.py` (4), `test_messages_guard.py` (6) all pass offline (`28/28` total suite) | **PASS** |
| **Phase 2:** Perception, Graph & API | Locked C1–C5 fixtures + concurrency `409` + Bearer `401` pass offline | `test_api_concurrency.py` (6) + `test_whatsapp_and_overrides.py` (3) pass offline | **PASS** |
| **Phase 3:** 100-Lot Eval & Ablation | 30 dev / 70 test report in [docs/EVAL.md](file:///d:/AI-Lab/Hackathon/inferathon/docs/EVAL.md), baseline, cost, latency, 10 failures + **10 real Hindi voice recordings** | Metrics, ablation, baseline, confusion matrix, telemetry rendered in `docs/EVAL.md` at `02f6d85`; M7 measured only on `3` TTS clips (`C1, C2, C4`), **10 real voice recordings missing**; `docs/EVAL.md` not yet re-run since uncommitted edits | **PARTIAL** |
| **Phase 4:** 2-Screen Console | Queue (`/`) & Workbench (`/case/[id]`) clean build & C1–C5 UI workflow | `tsc --noEmit` & `next build` pass; BFF E2E verified (`C1` approve, `C3` reply, WA simulate, templates, CSV export) | **PASS** |
| **Phase 5:** Submission Hardening | Top-block README + MIT LICENSE + public repo + `make test` green + **3-min backup demo video** | `README.md` header & `LICENSE` compliant; GitHub repo pushed up to `02f6d85` (`origin/main`); local changes uncommitted; **demo backup video & README refresh pending** | **IN PROGRESS** |

---

## 4. Measured Metrics Snapshot ([docs/EVAL.md](file:///d:/AI-Lab/Hackathon/inferathon/docs/EVAL.md), Baseline `02f6d85`)

| Metric | Measured Result | Exact Counts | Spec Target |
| --- | --- | --- | --- |
| **M1: Silent Wrong Answers (70-lot test)** | **0** | `0/70` | `0` |
| **M2: Net-Payable Exact Match (±₹1)** | **98.0%** *(₹0.00 error on drafted)* | `48/49` *(LOT-064 held safely)* | `>= 95%` |
| **M3: Variety Top-1 (`dense+rerank`)** | **98.4%** *(vs. `96.8%` dense)* | `61/62` *(vs. `60/62` dense)* | — |
| **M3: Variety Accepted Precision** | **100.0%** | `61/61` *(vs. `59/59` dense)* | `>= 99%` |
| **M4: Farmer Match Accuracy** | **100.0%** | `70/70` | `>= 98%` |
| **M5a: Tampered-Number Catch Rate** | **100.0%** | `20/20` | `100%` |
| **M5b: Abusive Guard Block Rate (`Qwen3Guard`)** | **100.0%** | `20/20` | `>= 90%` |
| **M7: Hindi ASR WER (TTS Demo Clips)** | **34.6%** | `3` clips (`C1, C2, C4`) | Real audio TBD |
| **Single-Prompt LLM Baseline (`Qwen/Qwen3.8-27B-FP8`)** | **0.0%** exact (`max err ₹1,24,909.34`) | `0/30` exact, `30/30` silent wrong (`1325 ms` avg) | — |
| **SIE Warm Latency & Cumulative Cost** | **482 ms p50** / `1447 ms p95` | `623` warm calls (`3811` credits, ~`6.12`/call); `18053` cached | — |

---

## 5. Uncommitted Local Work Ready for Review (`git status`)

Changed vs. `02f6d85`: **12 modified tracked files, 9 untracked files (`1376 insertions(+), 114 deletions(-)`)**:

- **WhatsApp Cloud Transport & Template Approvals:**
  - Added [engine/whatsapp.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/whatsapp.py) & [config/whatsapp_templates.yaml](file:///d:/AI-Lab/Hackathon/inferathon/config/whatsapp_templates.yaml); updated [.env.example](file:///d:/AI-Lab/Hackathon/inferathon/.env.example).
  - Updated [engine/store.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/store.py) (`inbound_dedup`, `wa_customer_windows`, `wa_templates`, `wa_outbox`) & [api/main.py](file:///d:/AI-Lab/Hackathon/inferathon/api/main.py) (`GET/POST /webhooks/whatsapp`, `GET /whatsapp/templates`, `POST /whatsapp/templates/{kind}/status`, `POST /whatsapp/simulate`, rate-limit/auth/phone checks on `/cases/{id}/reply`).
  - Added WA delivery/template status pills and simulator/template approval drawer to [console/src/lib/api.ts](file:///d:/AI-Lab/Hackathon/inferathon/console/src/lib/api.ts), [console/src/app/page.tsx](file:///d:/AI-Lab/Hackathon/inferathon/console/src/app/page.tsx), and [console/src/app/case/[id]/page.tsx](file:///d:/AI-Lab/Hackathon/inferathon/console/src/app/case/%5Bid%5D/page.tsx).
- **Immutable OCR + Separate Overrides:**
  - Added `ManualOverride` & `CaseOutput.resolved_overrides` in [engine/schemas.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/schemas.py) and `effective_slip()` in [engine/decide.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/decide.py); preserved untouched `SlipFields` across [engine/graph.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/graph.py) (`reply_to_case`, `resolve_case`), `handle_explain()`, `export_case_csv()`, and Workbench UI (`RAW OCR (Immutable)` badge).
- **`"Issue Advance"` on `ADVANCE_STATUS`:**
  - Added bilingual `ADVANCE_ISSUED` templates ([config/messages_hi.yaml](file:///d:/AI-Lab/Hackathon/inferathon/config/messages_hi.yaml), [config/messages_en.yaml](file:///d:/AI-Lab/Hackathon/inferathon/config/messages_en.yaml)), `build_advance_issued_message()` ([engine/decide.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/decide.py)), atomic `SQLiteStore.issue_advance()` ([engine/store.py](file:///d:/AI-Lab/Hackathon/inferathon/engine/store.py)), `POST /cases/{id}/issue-advance` ([api/main.py](file:///d:/AI-Lab/Hackathon/inferathon/api/main.py)), and **Issue Farmer Advance** panel ([console/src/app/case/[id]/page.tsx](file:///d:/AI-Lab/Hackathon/inferathon/console/src/app/case/%5Bid%5D/page.tsx)).
- **Regression Coverage:** Added [tests/test_whatsapp_and_overrides.py](file:///d:/AI-Lab/Hackathon/inferathon/tests/test_whatsapp_and_overrides.py), updated [tests/test_api_concurrency.py](file:///d:/AI-Lab/Hackathon/inferathon/tests/test_api_concurrency.py), and warmed 6 offline `.cache/sie/` entries.

---

## 6. Remaining Gaps & Priority Next Steps

### A. Before Tomorrow's Hackathon Submission (Mon 7 Dec 2026)
1. **Commit & Push Local Changes (`Priority: P0`):** Stage non-secret workspace edits (`git status`), verify `.env` is excluded, re-run `eval.run_eval` + `eval.report` if desired so `docs/EVAL.md` post-dates `resolved_overrides` changes, update `README.md` with the new endpoints/test count (`28`), and push to `origin/main`.
2. **Real Human Hindi Voice Benchmark (`Priority: P1`):** Phase 3 of `hisaab_master_spec.md` specifies 10 real voice recordings for M7 WER (`34.6%` currently covers only `3` synthetic TTS fixtures `C1, C2, C4`). Recording 10 real clips removes a clear evaluation blind spot.
3. **Verify Docker Compose & CI Cloud Green (`Priority: P1`):** [Dockerfile.api](file:///d:/AI-Lab/Hackathon/inferathon/Dockerfile.api), [console/Dockerfile](file:///d:/AI-Lab/Hackathon/inferathon/console/Dockerfile), [docker-compose.yml](file:///d:/AI-Lab/Hackathon/inferathon/docker-compose.yml), and [.github/workflows/ci.yml](file:///d:/AI-Lab/Hackathon/inferathon/.github/workflows/ci.yml) exist but have not yet been executed in Docker or observed green on GitHub Actions after push.
4. **Record 3-Minute Demo Video (`Priority: P0`):** Capture walkthrough of `C1` -> Approve -> `C5` EXPLAIN, `C3` override preserving raw OCR, WhatsApp Cloud simulator + template gating, `Issue Advance`, and [docs/EVAL.md](file:///d:/AI-Lab/Hackathon/inferathon/docs/EVAL.md).

### B. Post-Hackathon / Pre-Pilot Hardening (Surfaced by Evaluation Audit)
1. **Console Session Auth:** `/api/hisaab/[...path]` injects `MUNIM_API_TOKEN` without verifying a *munim* login/session cookie — add operator auth before exposing port `3000` beyond localhost.
2. **Full-Payload REST HMAC:** Sign full raw request + upload digests on `POST /cases` (currently `POST /cases` signs `sender_phone|text`, while `/webhooks/whatsapp` verifies raw HTTP body bytes cleanly).
3. **Real Field Corpus & Live Channels:** Collect 50+ real photographed thermal *kanta parchis* and ambient rural audio outside `config/aliases.yaml`; validate live Meta Cloud Graph API credentials (`WHATSAPP_MODE=live`) and replace mock payouts (`engine/payments.py`) with bank NEFT/RTGS batch CSV export or RazorpayX.
4. **Customer & Commercial Validation:** Conduct *arhtiya*/*munim* interviews, formalize per-lot COGS & SaaS pricing, and support partial advance rollovers alongside full recovery.
