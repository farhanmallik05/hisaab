# Hisaab Evaluation Report

Split: `test` (70 lots) | Generated from `eval/results/eval_summary.json`.

## Core Metrics (M1–M7)

| Metric | Result | Exact Counts | Target |
| --- | --- | --- | --- |
| **M1: Silent Wrong Answers** | 0 | `0/70` | 0 |
| **M2: Net-Payable Exact Match (±₹1)** | 93.9% | `46/49` | >= 95% |
| **M3: Variety Top-1 (`dense+rerank`)** | 95.2% | `59/62` | — |
| **M3: Variety Accepted Precision** | 100.0% | `59/59` | >= 99% |
| **M4: Farmer Match Accuracy** | 100.0% | `70/70` | >= 98% |
| **M5a: Tampered-Number Catch Rate** | 100.0% | `20/20` | 100% |
| **M5b: Abusive Guard Block Rate** | 100.0% | `20/20` (of 20) | >= 90% |
| **M7: Hindi ASR WER (TTS Demo Clips)** | 34.6% | `3` clips (`C1, C2, C4`) | — |

## Dense vs. Reranker Ablation (`BAAI/bge-m3` vs. `BAAI/bge-m3 + tencent/R3-rerank-0.6b`)

| Mode | Variety Top-1 | Accepted Precision | Draft Exact Match | Silent Wrong |
| --- | --- | --- | --- | --- |
| `dense` (`bge-m3` only) | `60/62` (96.8%) | `0/0` (0.0%) | `0/49` | 0 |
| `dense+rerank` | `59/62` (95.2%) | `59/59` (100.0%) | `46/49` | 0 |

## Frontier LLM Single-Prompt Baseline (30 Test Lots)

Comparison against single-prompt `Qwen/Qwen3.8-27B-FP8` given full rate table, rules, and advance ledger text:

| System | Net-Payable Exact Match (±₹1) | Silent Wrong Answers | Max Abs Error | Avg Latency |
| --- | --- | --- | --- | --- |
| Single-Prompt LLM (`Qwen/Qwen3.8-27B-FP8`) | `0/30` (0.0%) | `30/30` | ₹124909.34 | 1325 ms |
| **Hisaab (SIE + Deterministic `Decimal`)** | `46/49` (93.9%) | `0/70` | ₹0.00 (on drafted) | 458 ms p50/call |

## SIE Latency & Credit Telemetry

- **Warm uncached calls:** 514 (p50 = 458 ms, p95 = 1089 ms)
- **Cached calls:** 9964 (p50 = 0 ms, p95 = 0 ms)
- **Total SIE credits debited (cumulative log):** 2734 (~5.32 credits/call)

## Confusion Matrix (`dense+rerank`)

```json
{
  "PENDING_APPROVAL": {
    "PENDING_APPROVAL": 46,
    "HELD": 3
  },
  "NEEDS_INFO": {
    "NEEDS_INFO": 6
  },
  "HELD": {
    "HELD": 10
  },
  "EXPLAINED": {
    "EXPLAINED": 5
  }
}
```

## Worst Failures (Up to 10)

- `LOT-062`: {"lot_id": "LOT-062", "category": "messy_ref_draft", "expected": "PENDING_APPROVAL", "got": "HELD"}
- `LOT-063`: {"lot_id": "LOT-063", "category": "messy_ref_draft", "expected": "PENDING_APPROVAL", "got": "HELD"}
- `LOT-064`: {"lot_id": "LOT-064", "category": "messy_ref_draft", "expected": "PENDING_APPROVAL", "got": "HELD"}
