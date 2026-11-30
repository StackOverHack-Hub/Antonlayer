"""Post-evaluation passive diagnostic. This script never fits or selects a model."""

import argparse
import hashlib
import json
from pathlib import Path

from sklearn.metrics import average_precision_score, roc_auc_score

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import expected_costs
from dataset.freeze import load_partition, verify_release
from dataset.records import canonical
from evaluation.evaluate import loss


def diagnose(dataset, model, output):
    if output.exists():
        raise FileExistsError("Preserve diagnostic evidence")
    manifest = verify_release(dataset)
    predictor = ModelBundle.load(model)
    points = []
    for row in load_partition(dataset, "test"):
        # No keyring or authority context: the primary signed-goal path is unavailable.
        _, p = predictor.predict(EventLog.model_validate(row["events"]))
        amount = row["events"][-1]["transaction"]["amount_minor"]
        costs = expected_costs(amount, p)
        action = min(costs, key=costs.get)
        points.append(
            {
                "source": row["metadata"]["provenance"],
                "risk": p,
                "fraud": row["labels"]["fraud_or_compromise"],
                "action": action,
                "loss_inr": loss(row["labels"]["fraud_or_compromise"], action, amount),
            }
        )
    slices = {}
    for source in ["all", "observed_llm", "observed_script", "consented_human"]:
        rows = points if source == "all" else [r for r in points if r["source"] == source]
        y, p = [int(r["fraud"]) for r in rows], [r["risk"] for r in rows]
        good = [r for r in rows if not r["fraud"]]
        slices[source] = {
            "sessions": len(rows),
            "compromises": sum(y),
            "tp_at_0_5": sum(r["fraud"] and r["risk"] >= 0.5 for r in rows),
            "fp_at_0_5": sum(not r["fraud"] and r["risk"] >= 0.5 for r in rows),
            "roc_auc": float(roc_auc_score(y, p)) if len(set(y)) == 2 else None,
            "pr_auc_average_precision": float(average_precision_score(y, p))
            if len(set(y)) == 2
            else None,
            "cost_per_1000_inr": 1000 * sum(r["loss_inr"] for r in rows) / len(rows)
            if rows
            else None,
            "legitimate_review_rate": sum(r["action"] != "allow" for r in good) / len(good)
            if good
            else None,
        }
    result = {
        "scope": "Post-evaluation descriptive diagnostic on fixed weights. The .5 threshold is descriptive, not fitted. No model or policy selection follows these results.",
        "limits": "The passive conservative score is diagnostic, not a calibrated fraud posterior. Goal-aware primary metrics also measure the explicit signed-task deviation feature. This diagnostic cannot establish human accuracy.",
        "dataset_hash": manifest["dataset_hash"],
        "bundle_hash": predictor.value["bundle_hash"],
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "slices": slices,
    }
    output.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    diagnose(args.dataset, args.model, args.out)


if __name__ == "__main__":
    main()
