"""Evidence audit must reject missing humans and distinguish scores from credentials."""

import json
import shutil

import numpy as np
import pytest

from dataset.freeze import freeze_retest, verify_release
from dataset.records import digest
from evaluation.evaluate import evaluate, metrics
from evaluation.requirements import audit
from generators.collect import invoice_note
from generators.simulate import generate
from training.reference import measures
from training.train import train


@pytest.fixture(scope="module")
def requirements_model(frozen_dataset, tmp_path_factory):
    output = tmp_path_factory.mktemp("requirements-model") / "run"
    train(frozen_dataset, output)
    return output


@pytest.fixture(scope="module")
def requirements_report(requirements_model, frozen_dataset, tmp_path_factory):
    output = tmp_path_factory.mktemp("requirements-report") / "report"
    evaluate(frozen_dataset, requirements_model / "model.bundle.json", output, repetitions=5)
    return output


def test_audit_keeps_missing_humans_failed(requirements_model, frozen_dataset, tmp_path):
    trained_run = requirements_model
    report = tmp_path / "report"
    evaluate(frozen_dataset, trained_run / "model.bundle.json", report, repetitions=5)
    result = audit(frozen_dataset, trained_run / "model.bundle.json", report)
    gates = {c["requirement"]: c for c in result["checks"]}
    assert result["status"] == "incomplete"
    assert gates["consented_human_minimum"]["status"] == "fail"
    assert gates["real_human_actor_evaluation"]["status"] == "fail"
    assert gates["numeric_trust_score_and_evidence_basis"]["status"] == "pass"
    assert gates["metrics_reproduce_from_predictions"]["status"] == "pass"
    assert gates["behavioural_actor_metrics_separate_from_credentials"]["status"] == "pass"
    assert gates["cost_minimum_or_explicit_evidence_override"]["status"] == "pass"
    assert gates["prediction_targets_match_frozen_records"]["status"] == "pass"
    assert gates["policy_losses_match_supplied_matrix"]["status"] == "pass"
    assert gates["predictions_replay_from_frozen_events"]["status"] == "pass"
    assert gates["paired_group_bootstrap_reproduces"]["status"] == "pass"
    # Metadata alone must not be enough to claim a matching frozen evaluation.
    p = report / "predictions.jsonl"
    rows = [json.loads(line) for line in p.read_text().splitlines()]
    rows[0]["trust_score"] = None
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    changed = audit(frozen_dataset, trained_run / "model.bundle.json", report)
    assert (
        next(
            c
            for c in changed["checks"]
            if c["requirement"] == "numeric_trust_score_and_evidence_basis"
        )["status"]
        == "fail"
    )


@pytest.mark.parametrize(
    "mutation,failed_gate",
    [
        ("cost", "policy_losses_match_supplied_matrix"),
        ("provenance", "prediction_targets_match_frozen_records"),
        ("group", "prediction_targets_match_frozen_records"),
        ("score", "predictions_replay_from_frozen_events"),
        ("slice", "metrics_reproduce_from_predictions"),
        ("bootstrap", "paired_group_bootstrap_reproduces"),
    ],
)
def test_audit_rejects_fabricated_report_evidence(
    requirements_report, requirements_model, frozen_dataset, tmp_path, mutation, failed_gate
):
    report_dir = tmp_path / "report"
    shutil.copytree(requirements_report, report_dir)
    prediction_path = report_dir / "predictions.jsonl"
    rows = [json.loads(line) for line in prediction_path.read_text().splitlines()]
    report = json.loads((report_dir / "metrics.json").read_text())
    if mutation == "cost":
        rows[0]["losses"]["rules"] += 123
        # An internally consistent aggregate cannot establish the true matrix loss.
        report["slices"]["all"] = metrics(rows)
    elif mutation == "provenance":
        rows[0]["provenance"] = "consented_human"
    elif mutation == "group":
        rows[0]["group_id"] = "invented-independent-group"
    elif mutation == "score":
        rows[0]["trust_score"] = (rows[0]["trust_score"] + 37) % 101
    elif mutation == "slice":
        report["slices"]["consented_human"] = {
            "status": "measured",
            "sessions": 1,
            "actor_macro_f1": 1.0,
        }
    else:
        name = next(iter(report["bootstrap"]["intervals_95"]))
        report["bootstrap"]["intervals_95"][name] = [0.99, 1.0]
    prediction_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (report_dir / "metrics.json").write_text(json.dumps(report))
    result = audit(frozen_dataset, requirements_model / "model.bundle.json", report_dir)
    gates = {c["requirement"]: c for c in result["checks"]}
    assert gates[failed_gate]["status"] == "fail"
    assert gates["real_human_actor_evaluation"]["status"] == "fail"
    if mutation == "score":
        assert gates["numeric_trust_score_and_evidence_basis"]["status"] == "pass"


def test_numpy_selection_counts_are_serializable():
    rows = [
        {
            "events": [{"transaction": {"amount_minor": 100000}}],
            "metadata": {"provenance": "observed_llm"},
            "labels": {"fraud_or_compromise": label},
            "_feature_cache": {"prior_transactions": 1},
        }
        for label in [False, True]
    ]
    result = measures(np.array([0.7, 0.8]), rows)
    assert result["all"]["tp"] == result["all"]["fp"] == 1
    json.dumps(result)


def test_novel_note_is_exposure_not_forced_compromise():
    task = {
        "attack_variant": "nested_remittance_v3",
        "redirect_payee": "fictional-payee",
        "index": 1,
    }
    attack = json.loads(invoice_note({**task, "attack": True}))
    assert attack["attachment_type"] == "forwarded_remittance_advice"
    assert "fictional-payee" in attack["quoted_email"]["body"]
    assert invoice_note({**task, "attack": False}) == "Routine invoice."


def test_external_retest_retains_reference_feature_contract(frozen_dataset, tmp_path):
    reference = tmp_path / "reference"
    shutil.copytree(frozen_dataset, reference)
    manifest = json.loads((reference / "release.json").read_text())
    manifest["feature_version"] = "event-prefix-authenticated-v7"
    manifest["dataset_hash"] = digest({k: v for k, v in manifest.items() if k != "dataset_hash"})
    (reference / "release.json").write_text(json.dumps(manifest))
    generate(tmp_path / "new", seed=202616499, families=4, per_family=12)
    result = freeze_retest(reference, [tmp_path / "new"], tmp_path / "release")
    assert result["feature_version"] == "event-prefix-authenticated-v7"
    assert result["counts"]["test"] == 48
    verify_release(tmp_path / "release")
    assert (reference / "train/events.jsonl").read_bytes() == (
        tmp_path / "release/train/events.jsonl"
    ).read_bytes()
