from __future__ import annotations

import json
from pathlib import Path

from engine.match import match_variety


def fit_on_dev(dataset_path: Path = Path("data/synthetic/dataset.json"), out_path: Path = Path("config/thresholds.json")) -> dict:
    """Fit variety floor/accept/margin thresholds strictly on the 30-lot dev split (>=99% precision)."""
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    dev_lots = [l for l in data["lots"] if l["split"] == "dev" and l["category"] not in {"ask_grade", "explain"}]
    ambig_lots = [l for l in data["lots"] if l["split"] == "dev" and l["category"] == "ask_grade"]

    best_cfg = {"floor": 0.45, "accept": 0.775, "margin": 0.03}
    best_cov = -1.0

    for accept in [0.55, 0.65, 0.70, 0.74, 0.77, 0.775, 0.78, 0.79]:
        for margin in [0.03, 0.04, 0.05, 0.06, 0.08, 0.10]:
            floor = round(accept - 0.30, 2)
            thresh = {
                "variety": {"floor": floor, "accept": accept, "margin": margin},
                "farmer": {"floor": 0.42, "accept": 0.65, "margin": 0.08},
                "intent": {"min_score": 0.45},
            }
            accepted = 0
            correct = 0
            for lot in dev_lots:
                m = match_variety(lot["commodity_text"], thresholds=thresh)
                if m.outcome == "accepted":
                    accepted += 1
                    if m.chosen_id == lot["variety_code"]:
                        correct += 1
            # Ambiguous lots must not be falsely accepted
            false_accept_ambig = any(
                match_variety(lot["commodity_text"], thresholds=thresh).outcome == "accepted"
                for lot in ambig_lots
            )
            if accepted == 0 or false_accept_ambig:
                continue
            precision = correct / accepted
            coverage = accepted / len(dev_lots)
            if precision >= 0.99 and coverage > best_cov:
                best_cov = coverage
                best_cfg = {"floor": floor, "accept": accept, "margin": margin}

    final = {
        "variety": best_cfg,
        "farmer": {"floor": 0.42, "accept": 0.65, "margin": 0.08},
        "intent": {"min_score": 0.45},
    }
    out_path.write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
    return final


if __name__ == "__main__":
    cfg = fit_on_dev()
    print("Fitted thresholds on dev split:", cfg)
