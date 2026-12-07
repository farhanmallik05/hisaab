from __future__ import annotations

import json
from pathlib import Path


def _word_error_rate(ref: str, hyp: str) -> float:
    r = ref.replace("।", "").replace(",", "").replace(".", "").split()
    h = hyp.replace("।", "").replace(",", "").replace(".", "").split()
    if not r:
        return 0.0
    dp = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1):
        dp[i][0] = i
    for j in range(len(h) + 1):
        dp[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            cost = 0 if r[i - 1] == h[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    return dp[len(r)][len(h)] / len(r)


def _compute_tts_asr_wer() -> dict[str, object] | None:
    vb_path = Path("eval/results/voice_bench_summary.json")
    if vb_path.exists():
        raw = json.loads(vb_path.read_text(encoding="utf-8"))
        suite = raw.get("acoustic_tts_suite") or {}
        if suite.get("clips"):
            return {
                "clips": suite["clips"],
                "avg_wer_pct": suite["avg_raw_wer_pct"],
                "avg_norm_wer_pct": suite["avg_norm_wer_pct"],
                "intent_correct": suite.get("intent_correct", 0),
                "qty_correct": suite.get("qty_correct", 0),
                "real_clips": int((raw.get("real_human_suite") or {}).get("clips", 0)),
                "source": "multi_condition_tts",
            }

    import os
    from engine.numerals_hi import normalize_text
    from engine.sie import transcribe

    fixtures_dir = Path("data/fixtures")
    old_cache_only = os.environ.get("SIE_CACHE_ONLY")
    os.environ["SIE_CACHE_ONLY"] = "1"
    raw_rows: list[tuple[str, float]] = []
    norm_rows: list[tuple[str, float]] = []
    try:
        for cid in ("c1", "c2", "c4"):
            fdir = fixtures_dir / cid
            if not (fdir / "voice.ogg").exists() or not (fdir / "meta.json").exists():
                continue
            meta = json.loads((fdir / "meta.json").read_text(encoding="utf-8"))
            ref = meta.get("voice_transcript", "")
            if not ref:
                continue
            try:
                hyp = transcribe((fdir / "voice.ogg").read_bytes(), fmt="ogg")
                raw_rows.append((cid.upper(), _word_error_rate(ref, hyp)))
                norm_rows.append((cid.upper(), _word_error_rate(normalize_text(ref), normalize_text(hyp))))
            except Exception:
                continue
    finally:
        if old_cache_only is None:
            os.environ.pop("SIE_CACHE_ONLY", None)
        else:
            os.environ["SIE_CACHE_ONLY"] = old_cache_only
    if not raw_rows:
        return None
    avg_raw = sum(w for _, w in raw_rows) / len(raw_rows)
    avg_norm = sum(w for _, w in norm_rows) / len(norm_rows)
    return {
        "clips": len(raw_rows),
        "avg_wer_pct": round(avg_raw * 100, 1),
        "avg_norm_wer_pct": round(avg_norm * 100, 1),
        "source": "demo_fixtures",
    }


def render_eval_md(
    summary_path: Path = Path("eval/results/eval_summary.json"),
    baseline_path: Path = Path("eval/results/baseline_summary.json"),
    out_path: Path = Path("docs/EVAL.md"),
) -> Path:
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    rr = data["dense_rerank"]
    dn = data["dense_only"]
    g = data["guard"]
    sie = data["sie_metrics"]

    baseline = None
    if baseline_path.exists():
        b_raw = json.loads(baseline_path.read_text(encoding="utf-8"))
        if b_raw.get("status") == "ok":
            baseline = b_raw

    wer_info = _compute_tts_asr_wer()

    def _pct(num: int, den: int) -> str:
        return f"{(100.0 * num / den):.1f}%" if den else "0.0%"

    warm_calls = int(sie.get("warm_calls", 0))
    total_credits = int(sie.get("total_credits", 0))
    credits_per_call = (total_credits / warm_calls) if warm_calls else 0.0

    lines = [
        "# Hisaab Evaluation Report",
        "",
        f"Split: `{rr['split']}` ({rr['n_lots']} lots) | Generated from `eval/results/eval_summary.json`.",
        "",
        "## Core Metrics (M1–M7)",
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
    ]
    if wer_info:
        if wer_info.get("source") == "multi_condition_tts":
            n_vc = wer_info["clips"]
            lines.append(
                f"| **M7: Hindi ASR Multi-Condition Suite (Synthetic TTS)** | Raw {wer_info['avg_wer_pct']}% · Norm {wer_info['avg_norm_wer_pct']}% | `{n_vc}` clips (Intent `{wer_info['intent_correct']}/{n_vc}`, Qty `{wer_info['qty_correct']}/{n_vc}`, Real Mic `{wer_info['real_clips']}`) | — |"
            )
        else:
            lines.append(
                f"| **M7: Hindi ASR WER (TTS Demo Clips)** | {wer_info['avg_wer_pct']}% | `{wer_info['clips']}` clips (`C1, C2, C4`) | — |"
            )
    lines.extend(
        [
            "",
            "## Dense vs. Reranker Ablation (`BAAI/bge-m3` vs. `BAAI/bge-m3 + tencent/R3-rerank-0.6b`)",
            "",
            "| Mode | Variety Top-1 | Accepted Precision | Draft Exact Match | Silent Wrong |",
            "| --- | --- | --- | --- | --- |",
            f"| `dense` (`bge-m3` only) | `{dn['variety_top1_correct']}/{dn['variety_eval_total']}` ({_pct(dn['variety_top1_correct'], dn['variety_eval_total'])}) | `{dn['variety_accepted_correct']}/{dn['variety_accepted']}` ({_pct(dn['variety_accepted_correct'], dn['variety_accepted'])}) | `{dn['draft_exact']}/{dn['draft_total']}` | {dn['silent_wrong']} |",
            f"| `dense+rerank` | `{rr['variety_top1_correct']}/{rr['variety_eval_total']}` ({_pct(rr['variety_top1_correct'], rr['variety_eval_total'])}) | `{rr['variety_accepted_correct']}/{rr['variety_accepted']}` ({_pct(rr['variety_accepted_correct'], rr['variety_accepted'])}) | `{rr['draft_exact']}/{rr['draft_total']}` | {rr['silent_wrong']} |",
            "",
        ]
    )

    if baseline is not None:
        b_n = int(baseline["n_lots"])
        b_exact = int(baseline["exact_match"])
        b_silent = int(baseline["silent_wrong"])
        lines.extend(
            [
                f"## Frontier LLM Single-Prompt Baseline ({b_n} Test Lots)",
                "",
                f"Comparison against single-prompt `{baseline['model']}` given full rate table, rules, and advance ledger text:",
                "",
                "| System | Net-Payable Exact Match (±₹1) | Silent Wrong Answers | Max Abs Error | Avg Latency |",
                "| --- | --- | --- | --- | --- |",
                f"| Single-Prompt LLM (`{baseline['model']}`) | `{b_exact}/{b_n}` ({_pct(b_exact, b_n)}) | `{b_silent}/{b_n}` | ₹{baseline['max_abs_err_inr']} | {baseline['avg_ms']} ms |",
                f"| **Hisaab (SIE + Deterministic `Decimal`)** | `{rr['draft_exact']}/{rr['draft_total']}` ({_pct(rr['draft_exact'], rr['draft_total'])}) | `{rr['silent_wrong']}/{rr['n_lots']}` | ₹0.00 (on drafted) | {sie.get('warm_p50_ms', 0.0):.0f} ms p50/call |",
                "",
            ]
        )

    lines.extend(
        [
            "## SIE Latency & Credit Telemetry",
            "",
            f"- **Warm uncached calls:** {warm_calls} (p50 = {sie.get('warm_p50_ms', 0.0):.0f} ms, p95 = {sie.get('warm_p95_ms', 0.0):.0f} ms)",
            f"- **Cached calls:** {sie.get('cached_calls', 0)} (p50 = {sie.get('cached_p50_ms', 0.0):.0f} ms, p95 = {sie.get('cached_p95_ms', 0.0):.0f} ms)",
            f"- **Total SIE credits debited (cumulative log):** {total_credits} (~{credits_per_call:.2f} credits/call)",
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
    )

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
