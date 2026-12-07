# Hisaab Shadow-Pilot & Real Field Corpus Protocol

> **Strict Honesty Policy:** Zero synthetic TTS clips or fabricated interviews are stored in `data/voice_real/`. This protocol documents the exact process for validating **Hisaab** during a live APMC *mandi* shadow pilot before production rollout.

## 1. Current Ground-Truth Status
- **Verified Automated Corpus:** 70 synthetic lots (`eval/results/eval_summary.json`), 20 tampered-number & 20 safety red-team checks (`0/70` silent wrong answers), plus 10 noisy acoustic TTS clips (`eval/voice_bench.py`: `5.4%` normalized WER, `10/10` intent, `10/10` quantity).
- **Pending Live Field Corpus (`data/voice_real/`):** Currently holds **0** real rural recordings and **0** physical farmer/munim interviews. Must be collected on-site under shadow-mode observation without delaying existing *arhtiya* payouts.

## 2. Shadow-Pilot Collection Checklist (Target: 20 Clips, 10 Weighbridges, 5 Munims)
1. **Informed Consent & Anonymization:** Obtain verbal consent from *arhtiyas* and farmers; strip Aadhaar/bank account digits before storing media in `data/voice_real/`.
2. **Acoustic Dialect Sampling:** Collect 20 WhatsApp `.ogg`/`.m4a` clips during active tractor & auction noise covering Malwi, Bundeli, Bagheli, and standard Khari Boli Hindi (`submit_lot`, `advance_request`, `dispute_deduction`, `settlement_query`).
3. **Weighbridge Diversity:** Photograph slips from at least 10 different physical *kanta* terminals (thermal rolls, dot-matrix multi-part forms, handwritten net weights) to benchmark `NEEDS_INFO` escalation rate (`target < 20%`).
4. **Shadow Munim Sign-Off:** Run Hisaab alongside the munim's manual register (`DEMO_MODE=0`, `MUNIM_CONSOLE_PASSWORD` enabled, `DATABASE_URL` pointing to persistent PostgreSQL) and record every manual `partial_recovery_inr` or moisture adjustment.

## 3. Ingesting & Benchmarking Field Clips
Register each captured clip and slip via CLI:
```bash
python -m eval.collect_pilot register \
  --id REAL-01 \
  --audio data/voice_real/real01.ogg \
  --ref "मुनीम जी बयालीस क्विंटल शरबती गेहूं तुल गया" \
  --dialect malwi \
  --env tractor_yard \
  --slip data/voice_real/real01_slip.jpg \
  --vendor essae_thermal
```
Evaluate cumulative field accuracy without re-writing rules:
```bash
python -m eval.collect_pilot evaluate
```

## 4. Release Criteria Before Live Auto-Send
- Normalized Hindi/dialect WER `< 15%` with `0` silent weight/rupee corruptions (spoken vs. OCR conflicts must still fail closed to `ASK_SLIP_MISMATCH`).
- Real slip field parse rate `>= 80%` (remaining `<= 20%` escalates cleanly to `/console` `NEEDS_INFO` without silent field drops).
- Meta WhatsApp Business templates (`hisaab_settlement_draft_v1`, `hisaab_payout_confirmed_v1`, etc.) `APPROVED` with SMS fallback verified for >24h settlements.
