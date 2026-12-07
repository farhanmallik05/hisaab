# Hisaab — Project Submission & Deployment Guide

Use the verified submission fields below across project portals and demos.

## 1. Project Name
```text
Hisaab — Deterministic Mandi Settlement & Dispute Agent
```

## 2. Summary (1,868 / 2,000 characters)
```text
Indian agricultural mandis settle billions in daily grain trades manually using handwritten or thermal weighbridge slips (kanta parchis), PDF daily rate sheets, CSV advance ledgers, and non-stop farmer WhatsApp voice/text queries ("mera hisaab kitna bana?", "katauti zyada kaati hai"). Single-prompt LLMs routinely hallucinate arithmetic and silent miscalculations—in our 30-lot Qwen/Qwen3.8-27B-FP8 baseline benchmark, single-prompt LLM scoring achieved 0/30 exact matches with max errors up to ₹1,24,909.34.

Hisaab solves this by separating perception from arithmetic. Seven Superlinked Inference Engine (SIE) specialist models (whisper-large-v3-turbo, GLM-OCR, docling, gliner_multi-v2.1, bge-m3, R3-rerank-0.6b, and Qwen3Guard-Gen-4B) extract structured facts, resolve variety ambiguities cleanly above calibrated margins, and moderate outbound messages inside a LangGraph acyclic workflow. Zero LLM math is ever executed: all DFPD RMS 2025-26 moisture deductions, mandi fees, and simple-interest advance recoveries run in deterministic Python Decimal (ROUND_HALF_UP), while WhatsApp replies are rendered from bilingual templates checked by numeric + Hindi-word validators and Qwen3Guard. Ambiguous or out-of-policy lots fail closed into NEEDS_INFO or HELD, immutable raw OCR records are preserved alongside audit-logged resolved_overrides, and payouts require atomic SQLite WAL approval (returning 409 Conflict on double-click races).

On our 70-lot offline test evaluation, Hisaab achieved 0/70 silent wrong answers, 98.0% (48/49) exact net-payable match on drafted lots (₹0.00 error), 100.0% (61/61) accepted variety precision, 70/70 farmer match, and 100% guard catch rate (20/20 tampered numbers, 20/20 unsafe replies). Includes a scroll-choreographed Next.js landing sandbox (/), full Munim Approval Console (/console), and WhatsApp Cloud webhook simulator.
```

## 3. Public GitHub Repository
```text
https://github.com/farhanmallik05/hisaab
```

## 4. Pitch Deck
- Local build: [`hisaab-pitch-deck.pptx`](../hisaab-pitch-deck.pptx)
- GitHub file link (once pushed): `https://github.com/farhanmallik05/hisaab/blob/main/hisaab-pitch-deck.pptx`
- Tip: Upload `hisaab-pitch-deck.pptx` to Google Drive with **"Anyone with the link can view"** enabled and paste the sharing link directly into the portal.

## 5. Live Website Link (Verified on Vercel)
```text
https://hisaab-mandi.vercel.app
```
- **Frontend (`/` Landing + Interactive Sandbox + `/console` Munim Workbench):** `https://hisaab-mandi.vercel.app` (Vercel project `hisaab-mandi`, `rootDirectory: console`)
- **Backend API (FastAPI + 7 SIE Cached Models + Deterministic `Decimal` Engine):** `https://hisaab-api-mu.vercel.app` (Vercel project `hisaab-api`, `framework: fastapi`, `SIE_CACHE_ONLY=1`, `DEMO_MODE=1`)
- **Backup 1-Click Render Blueprint (Docker):** `https://render.com/deploy?repo=https://github.com/farhanmallik05/hisaab` using [`render.yaml`](../render.yaml) + root [`Dockerfile`](../Dockerfile).
- **Local Production Containers (`docker-compose.yml`):** Run `docker compose up --build` to launch `api` (`8000`) and `console` (`3000`) locally.

## 6. 90-Second Demo Video Recording Shot List
1. **0:00–0:20 (`/` Split Hero Preview + Interactive Onboarding Tour):** Showcase live C1/C3/C4 telemetry preview, launch **Start Interactive Tour**, and glide down the 5-stage *Kanta Parchi -> SIE -> Reranker -> Decimal -> HITL Gate* X-Ray Pipeline.
2. **0:20–0:45 (`Interactive Sandbox` C1 -> Atomic Race -> C5):** Run **C1** (`₹1,18,351.70`), click **Test Atomic Double-Click (Race)** to show `[200 OK | 409 Conflict]`, then click **C5** to show recomputed Hinglish dispute explanation.
3. **0:45–1:05 (`Multi-Crop APMC Studio` + Red-Team Lab):** Switch between Wheat, Paddy, Chana, and Soybean rules, simulate **partial advance recovery & rollover**, and show **C3/C4** fail-closed blocking + tampered Hindi word-number catches.
4. **1:05–1:30 (`/console` + `/case/[id]` + WhatsApp Simulator + SMS Fallback):** Open Queue (with Operator Auth indicator), resolve `C4` moisture override, show `SMS Fallback` readiness when a WhatsApp template is blocked, and trigger **Issue Advance**.
