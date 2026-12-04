from __future__ import annotations

import json
import os
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx


def run_baseline(dataset_path: Path = Path("data/synthetic/dataset.json"), limit: int = 30) -> dict[str, Any]:
    """Run single-prompt frontier LLM baseline on 30 test lots when LLM_API_KEY is configured."""
    api_key = os.getenv("LLM_API_KEY")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    if not api_key:
        return {"status": "skipped", "reason": "LLM_API_KEY not set", "n_lots": 0}

    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    test_lots = [l for l in data["lots"] if l["split"] == "test" and l["expected_status"] == "PENDING_APPROVAL"][:limit]

    exact = 0
    total_ms = 0
    for lot in test_lots:
        prompt = (
            "Compute wheat mandi net payable in INR. "
            f"Commodity: {lot['commodity_text']}, Gross={lot['gross_kg']}kg, Tare={lot['tare_kg']}kg, "
            f"Net={lot['net_kg']}kg, Moisture={lot['moisture_pct']}%. "
            "Rules: 2% commission, Rs 4/qtl hamali, Rs 1.50/qtl tulai, 1% moisture cut per % above 12%. "
            "Reply with only the numeric net payable."
        )
        t0 = time.perf_counter()
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0},
            timeout=30.0,
        )
        total_ms += int((time.perf_counter() - t0) * 1000)
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"].strip().replace(",", "")
        try:
            pred = Decimal(raw)
            exp = Decimal(lot["expected_net_payable"])
            if abs(pred - exp) <= Decimal("1.00"):
                exact += 1
        except InvalidOperation:
            pass

    return {
        "status": "ok",
        "model": model,
        "n_lots": len(test_lots),
        "exact_match": exact,
        "avg_ms": int(total_ms / max(1, len(test_lots))),
    }


if __name__ == "__main__":
    print(json.dumps(run_baseline(), indent=2))
