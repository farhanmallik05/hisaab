from __future__ import annotations

import json
import os
import re
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx

import engine.sie as sie_mod
from engine.rules import load_open_advances
from engine.rates import DEFAULT_RATE_ROWS


def _load_dotenv() -> None:
    env_path = Path(".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def _extract_last_number(text: str) -> Decimal | None:
    cleaned = text.replace(",", "").replace("₹", "")
    matches = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    if not matches:
        return None
    try:
        return Decimal(matches[-1])
    except InvalidOperation:
        return None


def _call_baseline_llm(prompt: str, model: str) -> tuple[str, int | None]:
    """Call OpenAI-compatible LLM_API_KEY if set, else SIE Serverless chat_completions."""
    api_key = os.getenv("LLM_API_KEY")
    if api_key:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0},
            timeout=30.0,
        )
        resp.raise_for_status()
        body = resp.json()
        return body["choices"][0]["message"]["content"].strip(), None

    msgs = [{"role": "user", "content": prompt}]
    fp = json.dumps([model, msgs], ensure_ascii=False).encode()
    res = sie_mod._run(
        "baseline",
        model,
        fp,
        lambda: sie_mod._get_client().chat_completions(
            model=model,
            messages=msgs,
            max_completion_tokens=256,
            temperature=0,
            include_reasoning=False,
        ),
        lambda r: {
            "content": r["choices"][0]["message"]["content"],
            "credits": (r.get("request") or {}).get("credits_debited"),
        },
    )
    return str(res["content"]).strip(), res.get("credits")


def run_baseline(
    dataset_path: Path = Path("data/synthetic/dataset.json"),
    limit: int = 30,
    out_path: Path = Path("eval/results/baseline_summary.json"),
) -> dict[str, Any]:
    """Run single-prompt frontier LLM baseline on 30 test lots."""
    _load_dotenv()
    if not os.getenv("LLM_API_KEY") and not os.getenv("SIE_API_KEY") and os.getenv("SIE_CACHE_ONLY") != "1":
        return {"status": "skipped", "reason": "Neither LLM_API_KEY nor SIE_API_KEY set", "n_lots": 0}

    model = os.getenv("LLM_MODEL") or ("gpt-4o-mini" if os.getenv("LLM_API_KEY") else "Qwen/Qwen3.8-27B-FP8")
    rates_table = "\n".join(f"- {c}: {v} ({g}) = Rs {r}/qtl" for c, v, g, r in DEFAULT_RATE_ROWS)

    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    test_lots = [l for l in data["lots"] if l["split"] == "test" and l["expected_status"] == "PENDING_APPROVAL"][:limit]

    exact = 0
    silent_wrong = 0
    unparsed = 0
    total_ms = 0
    total_credits = 0
    max_abs_err = Decimal("0.00")

    for idx, lot in enumerate(test_lots, 1):
        advs = load_open_advances(lot["farmer_id"])
        adv_str = (
            "; ".join(f"{a.advance_id}: Rs {a.principal_inr} dated {a.date.isoformat()}" for a in advs)
            if advs
            else "None"
        )
        prompt = (
            "You are a mandi accountant. Compute exact net payable in INR (settle date 2026-12-03).\n"
            f"Rates:\n{rates_table}\n"
            "Rules:\n"
            "- Moisture <=12.0%: 0 cut. 12.0-14.0%: 1% of gross per % above 12.0%. >14.0%: HOLD.\n"
            "- Adjusted = Gross - Moisture cut.\n"
            "- Seller fees: 2% commission on Adjusted, Rs 4.00/qtl hamali, Rs 1.50/qtl tulai (1% market fee is buyer-paid, do NOT subtract).\n"
            "- Recover all open advances + 1.5%/month simple interest (principal * 0.015 * days/30).\n"
            f"Lot: Commodity='{lot['commodity_text']}', Net={lot['net_kg']} kg, Moisture={lot['moisture_pct']}%, Open Advances={adv_str}.\n"
            "Reply ONLY with the final numeric net payable (no explanation)."
        )
        t0 = time.perf_counter()
        raw, credits = _call_baseline_llm(prompt, model)
        total_ms += int((time.perf_counter() - t0) * 1000)
        if credits is not None:
            total_credits += int(credits)

        pred = _extract_last_number(raw)
        exp = Decimal(lot["expected_net_payable"])
        if pred is None:
            unparsed += 1
            silent_wrong += 1
        else:
            err = abs(pred - exp)
            if err > max_abs_err:
                max_abs_err = err
            if err <= Decimal("1.00"):
                exact += 1
            else:
                silent_wrong += 1

        if idx % 10 == 0 or idx == len(test_lots):
            print(f"[baseline {model}] {idx}/{len(test_lots)} lots (exact={exact})", flush=True)

    summary = {
        "status": "ok",
        "model": model,
        "n_lots": len(test_lots),
        "exact_match": exact,
        "silent_wrong": silent_wrong,
        "unparsed": unparsed,
        "max_abs_err_inr": str(max_abs_err),
        "avg_ms": int(total_ms / max(1, len(test_lots))),
        "total_credits": total_credits,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_baseline(), indent=2))
