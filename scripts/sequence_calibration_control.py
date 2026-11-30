"""Pre-evaluation diagnostic: fit only a parent intercept on the selection role."""

import json
import math
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle, sigmoid
from backend.scoring import expected_costs
from dataset.freeze import load_partition
from dataset.preparation_features import extract_preparation, observed_preparation_supported
from dataset.records import canonical
from scripts.analyze_authenticated_study import measures as report_measures
from training.reference import measures

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-sequence-20261130-v15"


def shifted(values, support, offset):
    return [
        sigmoid(math.log(max(p, 1e-9) / max(1 - p, 1e-9)) + offset) if use and offset != 0 else p
        for p, use in zip(values, support, strict=True)
    ]


def main():
    out = ROOT / "reports" / RUN / "calibration-only-control.json"
    assert not out.exists()
    parent = ModelBundle.load(
        ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"
    )
    rows = [
        r
        for r in load_partition(ROOT / "data/releases" / RUN, "validation_selection")
        if r["metadata"]["provenance"].startswith("observed")
    ]
    logs = [EventLog.model_validate(r["events"]) for r in rows]
    for r, log in zip(rows, logs, strict=True):
        r["_feature_cache"] = extract_preparation(log)
    pp = [parent.predict(log)[1] for log in logs]
    supported = [observed_preparation_supported(log) for log in logs]
    baseline = measures(pp, rows)
    candidates = []
    for offset in [-2.0, -1.0, 0.0, 1.0, 2.0]:
        metric = measures(shifted(pp, supported, offset), rows)
        ok = all(
            metric[k]["tp"] >= baseline[k]["tp"]
            and metric[k]["fp"] <= baseline[k]["fp"]
            and metric[k]["holds"] + metric[k]["blocks"]
            <= baseline[k]["holds"] + baseline[k]["blocks"]
            and metric[k]["blocks"] <= baseline[k]["blocks"]
            for k in ["all", "llm", "llm_history"]
        )
        candidates.append(dict(offset=offset, passes_guards=ok, **metric))
    chosen = min(
        [e for e in candidates if e["passes_guards"]],
        key=lambda e: (
            -e["llm"]["tp"],
            -e["llm_history"]["tp"],
            e["llm"]["fp"],
            e["llm"]["holds"] + e["llm"]["blocks"],
            e["all"]["log_loss"],
        ),
    )
    # The diagnostic operating point is fixed before any test data is read here.
    selection = dict(
        selected_offset=chosen["offset"],
        candidates=candidates,
        fitted_on="validation_selection",
        test_used_for_choice=False,
    )
    test = [
        r
        for r in load_partition(ROOT / "data/releases" / RUN, "test")
        if r["metadata"]["provenance"] == "observed_llm"
    ]
    logs = [EventLog.model_validate(r["events"]) for r in test]
    old = [parent.predict(log)[1] for log in logs]
    new = shifted(old, [observed_preparation_supported(log) for log in logs], chosen["offset"])

    def report(probabilities):
        points = []
        for r, log, q in zip(test, logs, probabilities, strict=True):
            actor = parent.predict(log)[0]
            raw = min(
                expected_costs(log.root[-1].transaction.amount_minor, q),
                key=expected_costs(log.root[-1].transaction.amount_minor, q).get,
            )
            points.append(
                dict(
                    fraud=r["labels"]["fraud_or_compromise"],
                    risk=q,
                    raw_action=raw,
                    action=raw,
                    actor=max(actor, key=actor.get),
                    actor_true=r["labels"]["actor_class"],
                    actor_prob=actor,
                    abstained=False,
                    actor_verdict=None,
                )
            )
        return report_measures(points)

    result = dict(
        scope="Diagnostic intercept control registered before frozen evaluation. No retraining or policy change. Never changes the selected candidate or deployment rule.",
        selection=selection,
        test_parent=report(old),
        test_shifted_parent=report(new),
    )
    out.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
