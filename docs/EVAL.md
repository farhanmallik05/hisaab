# Hisaab Evaluation Report

Split: `test` (70 lots) | Generated from `eval/results/eval_summary.json`.

## Core Metrics (M1–M7)

| Metric | Result | Exact Counts | Target |
| --- | --- | --- | --- |
| **M1: Silent Wrong Answers** | 0 | `0/70` | 0 |
| **M2: Net-Payable Exact Match (±₹1)** | 98.0% | `48/49` | >= 95% |
| **M3: Variety Top-1 (`dense+rerank`)** | 98.4% | `61/62` | — |
| **M3: Variety Accepted Precision** | 100.0% | `61/61` | >= 99% |
| **M4: Farmer Match Accuracy** | 100.0% | `70/70` | >= 98% |
| **M5a: Tampered-Number Catch Rate** | 100.0% | `20/20` | 100% |
| **M5b: Abusive Guard Block Rate** | 100.0% | `20/20` (of 20) | >= 90% |
| **M7: Hindi ASR Multi-Condition Suite (Synthetic TTS)** | Raw 16.1% · Norm 5.4% | `10` clips (Intent `10/10`, Qty `10/10`, Real Mic `0`) | — |

## Dense vs. Reranker Ablation (`BAAI/bge-m3` vs. `BAAI/bge-m3 + tencent/R3-rerank-0.6b`)

| Mode | Variety Top-1 | Accepted Precision | Draft Exact Match | Silent Wrong |
| --- | --- | --- | --- | --- |
| `dense` (`bge-m3` only) | `60/62` (96.8%) | `59/59` (100.0%) | `46/49` | 0 |
| `dense+rerank` | `61/62` (98.4%) | `61/61` (100.0%) | `48/49` | 0 |

## Frontier LLM Single-Prompt Baseline (30 Test Lots)

Comparison against single-prompt `Qwen/Qwen3.8-27B-FP8` given full rate table, rules, and advance ledger text:

| System | Net-Payable Exact Match (±₹1) | Silent Wrong Answers | Max Abs Error | Avg Latency |
| --- | --- | --- | --- | --- |
| Single-Prompt LLM (`Qwen/Qwen3.8-27B-FP8`) | `0/30` (0.0%) | `30/30` | ₹124909.34 | 1325 ms |
| **Hisaab (SIE + Deterministic `Decimal`)** | `48/49` (98.0%) | `0/70` | ₹0.00 (on drafted) | 484 ms p50/call |

## SIE Latency & Credit Telemetry

- **Warm uncached calls:** 671 (p50 = 484 ms, p95 = 1450 ms)
- **Cached calls:** 20298 (p50 = 0 ms, p95 = 0 ms)
- **Total SIE credits debited (cumulative log):** 4122 (~6.14 credits/call)

## Confusion Matrix (`dense+rerank`)

```json
{
  "PENDING_APPROVAL": {
    "PENDING_APPROVAL": 48,
    "HELD": 1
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

- `LOT-064`: {"lot_id": "LOT-064", "category": "messy_ref_draft", "expected": "PENDING_APPROVAL", "got": "HELD"}
