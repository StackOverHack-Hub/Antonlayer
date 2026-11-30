"""Audit the Problem 2 evidence. Missing human data must keep the gate failed."""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from backend.predictor import ModelBundle
from backend.scoring import expected_costs
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest
from evaluation.evaluate import bootstrap, evaluate_rows, loss, metrics


def audit(dataset: Path, model: Path, report_dir: Path):
    manifest = verify_release(dataset)
    predictor = ModelBundle.load(model)
    report = json.loads((report_dir / "metrics.json").read_text())
    rows = [
        json.loads(line) for line in (report_dir / "predictions.jsonl").read_text().splitlines()
    ]
    latency_file = report_dir / "latency.json"
    latency = json.loads(latency_file.read_text()) if latency_file.exists() else {}
    metadata = {
        role: [
            json.loads(line)
            for line in (dataset / role / "metadata.jsonl").read_text().splitlines()
        ]
        for role in PARTITIONS
    }
    frozen_test = load_partition(dataset, "test")
    test = {r["sample_id"]: r for r in frozen_test}
    counts = Counter(r["provenance"] for members in metadata.values() for r in members)
    observed = sum(n for source, n in counts.items() if source != "simulated_trace")
    humans = counts["consented_human"]
    checks = []

    def check(name, passed, evidence):
        checks.append(
            {"requirement": name, "status": "pass" if passed else "fail", "evidence": evidence}
        )

    check("observed_session_minimum", observed >= 1000, {"required": 1000, "actual": observed})
    check("consented_human_minimum", humans >= 50, {"required": 50, "actual": humans})
    human_rows = [
        r for members in metadata.values() for r in members if r["provenance"] == "consented_human"
    ]
    check(
        "human_consent_and_group_references",
        bool(human_rows)
        and all(
            r.get("participant_id")
            and r.get("consent_ref")
            and f"participant:{r['participant_id']}" in r["group_keys"]
            for r in human_rows
        ),
        "Opaque references attest collection; the operator must verify actual identity and written consent.",
    )
    by_key = {}
    leaks = set()
    for role, members in metadata.items():
        for r in members:
            for key in r["group_keys"]:
                if key in by_key and by_key[key] != role:
                    leaks.add(key)
                by_key[key] = role
    check("independent_split_groups", not leaks, {"leaked_group_keys": len(leaks)})
    development_configs = {
        r["evaluation_config"] for role in PARTITIONS[:-1] for r in metadata[role]
    }
    unseen = [
        r
        for r in metadata["test"]
        if r["evaluation_config"] not in development_configs
        and r["provenance"] != "simulated_trace"
    ]
    unseen_ids = {r["sample_id"] for r in unseen}
    unseen_labels = {bool(test[sid]["labels"]["fraud_or_compromise"]) for sid in unseen_ids}
    check(
        "unseen_observed_configuration_with_controls",
        bool(unseen) and unseen_labels == {False, True},
        {
            "observed_sessions": len(unseen),
            "configurations": sorted({r["evaluation_config"] for r in unseen}),
            "both_risk_outcomes": unseen_labels == {False, True},
        },
    )
    expected_ids = {r["sample_id"] for r in metadata["test"]}
    actual_ids = [r["sample_id"] for r in rows]
    same_model = report.get("bundle_hash") == predictor.value["bundle_hash"]
    same_dataset = report.get("dataset", {}).get("dataset_hash") == manifest["dataset_hash"]
    check(
        "model_dataset_and_prediction_identity",
        same_model
        and same_dataset
        and len(actual_ids) == len(set(actual_ids))
        and set(actual_ids) == expected_ids,
        {
            "same_model": same_model,
            "same_dataset": same_dataset,
            "test_sessions": len(expected_ids),
            "prediction_rows": len(rows),
        },
    )
    classes = {r["labels"]["actor_class"] for r in frozen_test}
    check(
        "all_three_actor_classes_in_test",
        classes == {"human", "scripted_bot", "llm_agent"},
        sorted(classes),
    )
    check(
        "real_human_actor_evaluation",
        any(r["provenance"] == "consented_human" for r in metadata["test"]),
        {
            "human_test_sessions": sum(
                r["provenance"] == "consented_human" for r in metadata["test"]
            )
        },
    )
    target_errors = []
    metadata_fields = ("group_id", "provenance", "evaluation_config", "hard_mode")
    for row in rows:
        target = test.get(row["sample_id"])
        if target is None or not (
            all(row.get(k) == target["metadata"][k] for k in metadata_fields)
            and row["actor_true"] == target["labels"]["actor_class"]
            and row["fraud_true"] == target["labels"]["fraud_or_compromise"]
            and row["amount_minor"] == target["events"][-1]["transaction"]["amount_minor"]
        ):
            target_errors.append(row["sample_id"])
    check(
        "prediction_targets_match_frozen_records",
        bool(rows) and not target_errors,
        {"mismatches": len(target_errors), "first_mismatches": target_errors[:5]},
    )
    required_score = bool(rows) and all(
        type(r.get("trust_score")) is int
        and 0 <= r["trust_score"] <= 100
        and r.get("trust_score_basis")
        in {"risk_estimate", "authority_failure", "insufficient_evidence"}
        and r.get("scoring_contract_version") == "kya-score-v1.1"
        for r in rows
    )
    check(
        "numeric_trust_score_and_evidence_basis", required_score, {"checked_predictions": len(rows)}
    )
    reasons_ok = bool(rows) and all(
        r.get("has_reasons")
        and r.get("reason_codes")
        and (
            not r.get("policy_override_reasons")
            or r["reason_codes"][0] in r["policy_override_reasons"]
        )
        for r in rows
    )
    check("ranked_reason_coverage", reasons_ok, {"checked_predictions": len(rows)})
    summary = report.get("slices", {}).get("all", {})
    slices = {
        "all": rows,
        "familiar": [r for r in rows if r["evaluation_config"] != manifest["heldout_config"]],
        "unseen_configuration": [
            r for r in rows if r["evaluation_config"] == manifest["heldout_config"]
        ],
        "hard_mode": [r for r in rows if r["hard_mode"]],
    }
    for source in ("simulated_trace", "observed_script", "observed_llm", "consented_human"):
        slices[source] = [r for r in rows if r["provenance"] == source]
    slice_errors = [
        name
        for name, subset in slices.items()
        if report.get("slices", {}).get(name) != metrics(subset)
    ]
    check(
        "metrics_reproduce_from_predictions",
        bool(rows) and not slice_errors,
        {"slices_checked": list(slices), "mismatched_slices": slice_errors},
    )
    bootstrap_report = report.get("bootstrap", {})
    repetitions = bootstrap_report.get("repetitions", 0)
    valid_repetitions = type(repetitions) is int and 1 <= repetitions <= 10000
    check(
        "paired_group_bootstrap_reproduces",
        bool(rows)
        and valid_repetitions
        and bootstrap_report == bootstrap(rows, repetitions=repetitions),
        {"groups": len({r["group_id"] for r in rows}), "repetitions": repetitions},
    )
    check(
        "behavioural_actor_metrics_separate_from_credentials",
        summary.get("actor_metric_basis") == "behavioural_three_class_prediction"
        and "actor_with_origin_macro_f1" in summary,
        {"basis": summary.get("actor_metric_basis")},
    )
    ranking = [summary.get(k) for k in ["risk_roc_auc", "risk_pr_auc_average_precision"]]
    check(
        "fraud_ranking_metrics",
        all(isinstance(v, (int, float)) and math.isfinite(v) for v in ranking),
        ranking,
    )
    public = [r for r in rows if r.get("public_risk_probability") is not None]
    check(
        "risk_abstentions_disclosed",
        bool(rows)
        and all(
            r.get("risk_diagnostic_only") == (r.get("public_risk_probability") is None)
            for r in rows
        )
        and "public_risk_calibration" in summary,
        {"public_estimates": len(public), "diagnostic_only": len(rows) - len(public)},
    )
    cost_errors = []
    for r in rows:
        p = r.get("public_risk_probability")
        if p is None:
            ok = (
                r.get("cost_policy_status") == "insufficient_evidence"
                and r.get("cost_optimal_action") is None
            )
        else:
            costs = expected_costs(r["amount_minor"], p)
            ok = r.get("cost_policy_status") == "evaluated" and r.get("cost_optimal_action") == min(
                costs, key=costs.get
            )
            ok = ok and all(
                abs(r.get("action_costs_inr", {}).get(a, math.inf) - c) <= 0.000051
                for a, c in costs.items()
            )
            ok = ok and (
                r["actions"]["combined"] == r["cost_optimal_action"]
                or bool(r.get("policy_override_reasons"))
            )
        if not ok:
            cost_errors.append(r["sample_id"])
    check(
        "cost_minimum_or_explicit_evidence_override",
        bool(rows) and not cost_errors,
        {"mismatches": len(cost_errors), "first_mismatches": cost_errors[:5]},
    )
    loss_errors = []
    for row in rows:
        target = test.get(row["sample_id"])
        actions, losses = row.get("actions", {}), row.get("losses", {})
        correct = target is not None and bool(actions) and set(actions) == set(losses)
        for policy, action in actions.items():
            if target is None or action not in {"allow", "step_up", "hold", "block"}:
                correct = False
                continue
            expected = loss(
                target["labels"]["fraud_or_compromise"],
                action,
                target["events"][-1]["transaction"]["amount_minor"],
            )
            value = losses.get(policy)
            correct = (
                correct
                and type(value) in {int, float}
                and math.isfinite(value)
                and math.isclose(value, expected, rel_tol=1e-12, abs_tol=1e-9)
            )
        if not correct:
            loss_errors.append(row["sample_id"])
    check(
        "policy_losses_match_supplied_matrix",
        bool(rows) and not loss_errors,
        {"mismatches": len(loss_errors), "first_mismatches": loss_errors[:5]},
    )
    policies = summary.get("policies", {})
    check(
        "required_cost_baselines_and_friction",
        not target_errors
        and not loss_errors
        and bool(rows)
        and {"allow_all", "rules", "combined"} <= policies.keys()
        and all(
            "cost_per_1000_inr" in policies[p] and "legitimate_action_rates" in policies[p]
            for p in ["allow_all", "rules", "combined"]
            if p in policies
        ),
        list(policies),
    )
    replay_errors = []
    replay_detail = None
    try:
        metadata_model = json.loads((model.parent / "actor-metadata-ablation.json").read_text())
        if digest(metadata_model) != predictor.value["metadata_ablation_hash"]:
            raise ValueError("Metadata ablation checksum differs from the model bundle")
        replay = {r["sample_id"]: r for r in evaluate_rows(frozen_test, predictor, metadata_model)}
        replay_errors = [r["sample_id"] for r in rows if r != replay.get(r["sample_id"])]
        replay_ok = (
            bool(rows)
            and len(rows) == len(replay)
            and set(actual_ids) == set(replay)
            and not replay_errors
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        replay_ok = False
        replay_detail = f"{type(error).__name__}: {error}"
    check(
        "predictions_replay_from_frozen_events",
        replay_ok,
        {
            "checked_predictions": len(rows),
            "mismatches": len(replay_errors),
            "first_mismatches": replay_errors[:5],
            "error": replay_detail,
        },
    )
    check(
        "separate_training_calibration_and_selection",
        predictor.value.get("calibrated_on") == "validation_calibration"
        and predictor.value.get("selected_on") == "validation_selection",
        {
            "calibrated_on": predictor.value.get("calibrated_on"),
            "selected_on": predictor.value.get("selected_on"),
        },
    )
    p95 = latency.get("overall", {}).get("p95_ms")
    required_timing = {
        "JSON parsing",
        "Pydantic validation",
        "SQLite state reads",
        "signature verification",
        "feature extraction",
        "model inference",
        "policy",
        "reasons",
        "response encoding",
    }
    check(
        "laptop_cpu_latency",
        latency.get("model_version") == predictor.version
        and latency.get("measured_calls", 0) >= 10000
        and isinstance(p95, (int, float))
        and p95 < 100
        and required_timing <= set(latency.get("includes", []))
        and "maximum_2000_events" in latency.get("by_workload", {})
        and "concurrency_4" in latency,
        {
            "p95_ms": p95,
            "calls": latency.get("measured_calls"),
            "hardware": latency.get("hardware"),
        },
    )
    return {
        "version": 2,
        "status": "complete" if all(c["status"] == "pass" for c in checks) else "incomplete",
        "dataset_hash": manifest["dataset_hash"],
        "bundle_hash": predictor.value["bundle_hash"],
        "model_version": predictor.version,
        "audit_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "checks": checks,
        "limits": "This audit checks recorded evidence. It does not certify consent, identity, legal compliance, or bank transferability.",
    }


def write_audit(result, output: Path):
    if output.exists() or output.with_suffix(".md").exists():
        raise FileExistsError("Preserve requirement audit evidence")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(canonical(result) + b"\n")
    lines = [
        "# Problem 2 requirement audit",
        "",
        f"Status: **{result['status']}**.",
        "",
        "| Requirement | Status | Evidence |",
        "| --- | --- | --- |",
    ]
    lines += [
        f"| {c['requirement']} | {c['status']} | {json.dumps(c['evidence'], ensure_ascii=False)} |"
        for c in result["checks"]
    ]
    lines += ["", result["limits"], ""]
    output.with_suffix(".md").write_text("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--report-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = audit(a.dataset, a.model, a.report_dir)
    write_audit(result, a.out)
    print(
        json.dumps(
            {
                "status": result["status"],
                "failed": [c["requirement"] for c in result["checks"] if c["status"] != "pass"],
            }
        )
    )
    raise SystemExit(0 if result["status"] == "complete" else 1)


if __name__ == "__main__":
    main()
