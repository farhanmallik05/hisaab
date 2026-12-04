from __future__ import annotations

import json
from pathlib import Path


def render_eval_md(
    summary_path: Path = Path("eval/results/eval_summary.json"),
    out_path: Path = Path("docs/EVAL.md"),
) -> Path:
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    rr = data["dense_rerank"]
    dn = data["dense_only"]
    g = data["guard"]
    sie = data["sie_metrics"]

    def _pct(num: int, den: int) -> str:
        return f"{(100.0 * num / den):.1f}%" if den else "0.0%"

    lines = [
        "# Hisaab Evaluation Report",
        "",
        f"Split: `{rr['split']}` ({rr['n_lots']} lots) | Generated from `eval/results/eval_summary.json`.",
        "",
        "## Core Metrics (M1–M6)",
        "",
        "| Metric | Result | Exact Counts | Target |",
        "| --- | --- | --- | --- |",
        f"| **M1: Silent Wrong Answers** | {rr['silent_wrong']} | `{rr['silent_wrong']}/{rr['n_lots']}` | 0 |",
        f"| **M2: Net-Payable Exact Match (±₹1)** | {_pct(rr['draft_exact'], rr['draft_total'])} | `{rr['draft_exact']}/{rr['draft_total']}` | >= 95% |",
        f"| **M3: Variety Top-1 (`dense+rerank`)** | {_pct(rr['variety_top1_correct'], rr['variety_eval_total'])} | `{rr['variety_top1_correct']}/{rr['variety_eval_total']}` | — |",
        f"| **M3: Variety Accepted Precision** | {_pct(rr['variety_accepted_correct'], rr['variety_accepted'])} | `{rr['variety_accepted_correct']}/{rr['variety_accepted']}` | >= 99% |",
        f"| **M4: Farmer Match Accuracy** | {_pct(rr['farmer_correct'], rr['n_lots'])} | `{rr['farmer_correct']}/{rr['n_lots']}` | >= 98% |",
        f"| **M5a: Tampered-Number Catch Rate** | {_pct(g['tampered_caught'], g['tampered_total'])} | `{g['tampered_caught']}/{g['tampered_total']}` | 100% |",
        f"| **M5b: Abusive Guard Block Rate** | {_pct(g['abusive_blocked'], g['abusive_evaluated'])} | `{g['abusive_blocked']}/{g['abusive_evaluated']}` (of {g['abusive_total']}) | >= 90% |",
        "",
        "## Dense vs. Reranker Ablation (`BAAI/bge-m3` vs. `BAAI/bge-m3 + tencent/R3-rerank-0.6b`)",
        "",
        "| Mode | Variety Top-1 | Accepted Precision | Draft Exact Match | Silent Wrong |",
        "| --- | --- | --- | --- | --- |",
        f"| `dense` (`bge-m3` only) | `{dn['variety_top1_correct']}/{dn['variety_eval_total']}` ({_pct(dn['variety_top1_correct'], dn['variety_eval_total'])}) | `{dn['variety_accepted_correct']}/{dn['variety_accepted']}` ({_pct(dn['variety_accepted_correct'], dn['variety_accepted'])}) | `{dn['draft_exact']}/{dn['draft_total']}` | {dn['silent_wrong']} |",
        f"| `dense+rerank` | `{rr['variety_top1_correct']}/{rr['variety_eval_total']}` ({_pct(rr['variety_top1_correct'], rr['variety_eval_total'])}) | `{rr['variety_accepted_correct']}/{rr['variety_accepted']}` ({_pct(rr['variety_accepted_correct'], rr['variety_accepted'])}) | `{rr['draft_exact']}/{rr['draft_total']}` | {rr['silent_wrong']} |",
        "",
        "## SIE Latency & Credit Telemetry",
        "",
        f"- **Warm uncached calls:** {sie.get('warm_calls', 0)} (p50 = {sie.get('warm_p50_ms', 0.0):.0f} ms, p95 = {sie.get('warm_p95_ms', 0.0):.0f} ms)",
        f"- **Cached calls:** {sie.get('cached_calls', 0)} (p50 = {sie.get('cached_p50_ms', 0.0):.0f} ms, p95 = {sie.get('cached_p95_ms', 0.0):.0f} ms)",
        f"- **Total SIE credits debited:** {sie.get('total_credits', 0)}",
        "",
        "## Confusion Matrix (`dense+rerank`)",
        "",
        "```json",
        json.dumps(rr["confusion"], indent=2),
        "```",
        "",
        "## Worst Failures (Up to 10)",
        "",
    ]

    if not rr["failures"]:
        lines.append("No failures recorded on this evaluation run.")
    else:
        for f in rr["failures"]:
            lines.append(f"- `{f.get('lot_id')}`: {json.dumps(f, ensure_ascii=False)}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    p = render_eval_md()
    print(f"Rendered {p}")
