"""Post-study speed repair with exact decision equivalence; no model refit or selection."""

import hashlib
import json
import zipfile
from pathlib import Path

from backend.decision_policy import REVIEW_POLICY, behaviour_review
from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.freeze import PARTITIONS, load_partition
from dataset.records import canonical, digest
from evaluation.benchmark import benchmark
from evaluation.benchmark_intent import benchmark as intent_benchmark
from evaluation.evaluate import evaluate_rows
from scripts.analyze_behaviour_guarded import BehaviourOnly, operational_checks
from scripts.analyze_behaviour_models import ablation_model
from scripts.verify_joint_study import main as verify_study

ROOT = Path(__file__).resolve().parents[1]
RUN = "behaviour-models-20261129-v7"


def read(path):
    return json.loads(path.read_text())


def main():
    root = ROOT / "reports" / RUN
    output = root / "performance"
    if output.exists():
        raise FileExistsError("Preserve performance evidence")
    protocol_path = ROOT / "data/collection-protocols" / (RUN + "-performance.json")
    protocol = read(protocol_path)
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(model_path)
    assert model.value["bundle_hash"] == protocol["bundle_hash"]
    original = {}
    with zipfile.ZipFile(root / "source-snapshot.zip") as archive:
        source = archive.read("backend/decision_policy.py")
    assert hashlib.sha256(source).hexdigest() == protocol["before_source_sha256"]
    exec(compile(source, "archived-decision-policy", "exec"), original)
    assert REVIEW_POLICY == original["REVIEW_POLICY"]
    dataset = ROOT / "data/releases" / RUN
    count = 0
    print(
        "Checking every frozen trace against the archived confirmation implementation", flush=True
    )
    for role in PARTITIONS:
        for row in load_partition(dataset, role):
            log = EventLog.model_validate(row["events"])
            for action in ["allow", "step_up", "hold", "block"]:
                assert behaviour_review(log, action, REVIEW_POLICY) == original["behaviour_review"](
                    log, action, REVIEW_POLICY
                ), row["sample_id"]
            count += 1
    test = load_partition(dataset, "test")
    metadata = read(model_path.parent / "actor-metadata-ablation.json")
    baseline_path = ROOT / "artifacts/behaviour-guarded-20261129-v6/model.bundle.json"
    baseline = ModelBundle.load(baseline_path)
    old_metadata = read(baseline_path.parent / "actor-metadata-ablation.json")
    saved = {}
    for line in (root / "behaviour-comparisons.jsonl").read_text().splitlines():
        row = json.loads(line)
        saved.setdefault(row.pop("variant"), []).append(row)
    for name, predictor, diagnostic in [
        ("baseline_behaviour", BehaviourOnly(baseline), old_metadata),
        ("new_behaviour", BehaviourOnly(model), metadata),
        ("new_full", model, metadata),
        (
            "same_data_legacy_features",
            BehaviourOnly(ablation_model(model, read(model_path.parent / "joint-ablation.json"))),
            metadata,
        ),
    ]:
        assert evaluate_rows(test, predictor, diagnostic) == saved[name], name
    old_saved = [
        json.loads(line)
        for line in (ROOT / "reports/behaviour-guarded-20261129-v6/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    assert (
        evaluate_rows(
            load_partition(ROOT / "data/releases/behaviour-guarded-20261129-v6", "test"),
            baseline,
            old_metadata,
        )
        == old_saved
    )
    output.mkdir()
    operational_checks(model_path, output)
    print(
        "Exact confirmation and point prediction equivalence passed. Measuring latency.", flush=True
    )
    latency = benchmark(model_path, output / "latency.json", calls=10000)
    intent = intent_benchmark(model_path, output / "latency-intent.json", calls=1000)
    result = {
        "kind": "post_evaluation_performance_only",
        "protocol_hash": protocol["protocol_hash"],
        "bundle_hash": model.value["bundle_hash"],
        "dataset_hash": model.value["dataset_hash"],
        "confirmation_policy_unchanged": True,
        "frozen_traces_checked": count,
        "base_actions_checked_per_trace": 4,
        "original_and_new_point_predictions_exact": True,
        "model_features_weights_calibration_and_thresholds_unchanged": True,
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ["backend/decision_policy.py", "scripts/check_review_performance.py"]
        },
        "previous_latency_intent": read(root / "latency-intent.json"),
        "latency": latency,
        "latency_intent": intent,
    }
    (output / "equivalence.json").write_bytes(canonical(result) + b"\n")
    with zipfile.ZipFile(root / "source-snapshot.zip", "a", zipfile.ZIP_DEFLATED) as archive:
        for name in result["source_sha256"]:
            archive.write(ROOT / name, "post-evaluation-performance/" + name)
        archive.write(protocol_path, "post-evaluation-performance/protocol.json")
    with (root / "interpretation.md").open("a") as stream:
        stream.write(
            "\n## Post-evaluation performance repair\n\nThe original maximum-length signed-task benchmark had p95 55.875 ms. The documented project gate is p95 below 100 ms. Confirmation previously extracted every model feature to read two history facts. The optimized function reads those facts directly. Its rules, reasons, model features, model weights, calibration, and thresholds are unchanged. All four base actions match the archived implementation on all "
            + str(count)
            + " frozen traces. Previous and new published point predictions replay exactly. Original benchmark measurements remain in the root report. Updated measurements are in performance/latency.json and performance/latency-intent.json.\n\nCollection shared the host with development checks. Host load was not fixed. There are no fraudulent-human controls, and no consented human sessions.\n"
        )
    verify_study()
    verification = read(root / "verification.json")
    verification["post_evaluation_performance"] = {
        "model_and_decision_equivalence": True,
        "files_sha256": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(output.rglob("*"))
            if p.is_file()
        },
        "source_sha256": result["source_sha256"],
    }
    (root / "verification.json").write_bytes(canonical(verification) + b"\n")
    print(
        json.dumps(
            {
                "status": "passed",
                "standard_p95_ms": latency.get("handler", latency),
                "intent": intent["by_workload"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
