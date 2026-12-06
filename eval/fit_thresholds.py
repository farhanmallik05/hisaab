from __future__ import annotations

import json
from pathlib import Path

from engine.match import match_variety


def _fit_mode(dev_lots: list[dict], ambig_lots: list[dict], mode: str, accept_grid: list[float]) -> dict[str, float]:
    best_cfg = {"floor": 0.40, "accept": accept_grid[-1], "margin": 0.05}
    best_cov = -1.0
    for accept in accept_grid:
        for margin in [0.03, 0.04, 0.05, 0.06, 0.08, 0.10]:
            floor = round(max(0.20, accept - 0.30), 2)
            key = "variety_dense" if mode == "dense" else "variety"
            thresh = {
                "variety": {"floor": floor, "accept": accept, "margin": margin},
                key: {"floor": floor, "accept": accept, "margin": margin},
                "farmer": {"floor": 0.42, "accept": 0.65, "margin": 0.08},
                "intent": {"min_score": 0.45},
            }
            accepted = 0
            correct = 0
            for lot in dev_lots:
                m = match_variety(lot["commodity_text"], mode=mode, thresholds=thresh)
                if m.outcome == "accepted":
                    accepted += 1
                    if m.chosen_id == lot["variety_code"]:
                        correct += 1
            false_accept_ambig = any(
                match_variety(lot["commodity_text"], mode=mode, thresholds=thresh).outcome == "accepted"
                for lot in ambig_lots
            )
            if accepted == 0 or false_accept_ambig:
                continue
            precision = correct / accepted
            coverage = accepted / len(dev_lots)
            if precision >= 0.99 and coverage > best_cov:
                best_cov = coverage
                best_cfg = {"floor": floor, "accept": accept, "margin": margin}
    return best_cfg


def fit_on_dev(dataset_path: Path = Path("data/synthetic/dataset.json"), out_path: Path = Path("config/thresholds.json")) -> dict:
    """Fit variety floor/accept/margin thresholds strictly on the 30-lot dev split (>=99% precision)."""
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    dev_lots = [l for l in data["lots"] if l["split"] == "dev" and l["category"] not in {"ask_grade", "explain"}]
    ambig_lots = [l for l in data["lots"] if l["split"] == "dev" and l["category"] == "ask_grade"]

    rerank_cfg = _fit_mode(dev_lots, ambig_lots, "dense+rerank", [0.55, 0.65, 0.70, 0.74, 0.77, 0.775, 0.78, 0.79])
    dense_cfg = _fit_mode(dev_lots, ambig_lots, "dense", [0.48, 0.52, 0.56, 0.60, 0.64, 0.68, 0.72])

    final = {
        "variety": rerank_cfg,
        "variety_dense": dense_cfg,
        "farmer": {"floor": 0.42, "accept": 0.65, "margin": 0.08},
        "intent": {"min_score": 0.45},
    }
    out_path.write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
    return final


if __name__ == "__main__":
    cfg = fit_on_dev()
    print("Fitted thresholds on dev split:", cfg)
