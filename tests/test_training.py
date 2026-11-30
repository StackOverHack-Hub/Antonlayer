import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from backend.main import create_app
from backend.predictor import ModelBundle, predict_model
from dataset.freeze import verify_release
from evaluation.evaluate import evaluate, loss
from training.train import fit_export, train


@pytest.fixture(scope="session")
def trained_run(frozen_dataset, tmp_path_factory):
    output = tmp_path_factory.mktemp("trained") / "run"
    # A training run must succeed even when test-label contents are inaccessible.
    path = frozen_dataset / "test" / "labels.jsonl"
    held = path.with_suffix(".sealed")
    path.rename(held)
    try:
        train(frozen_dataset, output)
    finally:
        held.rename(path)
    return output


def test_training_is_separate_from_test_and_calibration(trained_run, frozen_dataset):
    selection = json.loads((trained_run / "selection.json").read_text())
    assert selection["test_labels_opened"] is False
    bundle = ModelBundle.load(trained_run / "model.bundle.json")
    assert bundle.value["dataset_hash"] == verify_release(frozen_dataset)["dataset_hash"]
    assert bundle.value["selected_on"] == "validation_selection"
    assert bundle.value["calibrated_on"] == "validation_calibration"
    assert bundle.calibration_status == "heldout_sigmoid_development"
    assert "channel_tool_fraction" not in bundle.value["actor"]["features"]


def test_exported_logistic_matches_reference_inference():
    rng = np.random.default_rng(42)
    x = rng.normal(size=(80, 3))
    y = np.arange(80) % 3
    model = fit_export("logistic", x, y, ["a", "b", "c"], 42)
    scaler = StandardScaler().fit(x)
    reference = LogisticRegression(C=1, max_iter=1500, random_state=42).fit(scaler.transform(x), y)
    for row, expected in zip(
        x[:10], reference.predict_proba(scaler.transform(x[:10])), strict=True
    ):
        actual = predict_model(model, dict(zip(["a", "b", "c"], row, strict=True)))
        assert list(actual.values()) == pytest.approx(expected)


def test_exported_forest_matches_reference_at_thresholds():
    rng = np.random.default_rng(73)
    x = rng.normal(size=(80, 3))
    y = np.arange(80) % 3
    exported = fit_export("forest", x, y, ["a", "b", "c"], 42)
    reference = RandomForestClassifier(
        n_estimators=48, max_depth=6, min_samples_leaf=5, random_state=42, n_jobs=1
    ).fit(x, y)
    probes = x[:10].copy()
    threshold = reference.estimators_[0].tree_.threshold[0]
    feature = reference.estimators_[0].tree_.feature[0]
    probes[0, feature] = threshold
    for row, expected in zip(probes, reference.predict_proba(probes), strict=True):
        assert list(
            predict_model(exported, dict(zip(["a", "b", "c"], row, strict=True))).values()
        ) == pytest.approx(expected)


def test_tampered_model_bundle_is_rejected(trained_run, tmp_path):
    value = json.loads((trained_run / "model.bundle.json").read_text())
    value["risk"]["calibration"]["slope"] += 1
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="checksum"):
        ModelBundle.load(path)


def test_evaluation_reports_all_baselines_and_missing_humans(trained_run, frozen_dataset, tmp_path):
    report = evaluate(
        frozen_dataset, trained_run / "model.bundle.json", tmp_path / "report", repetitions=5
    )
    assert report["dataset"]["competition_data_gate_passed"] is False
    assert report["slices"]["consented_human"]["status"] == "unavailable"
    assert set(report["slices"]["all"]["policies"]) == {
        "allow_all",
        "rules",
        "mandate_only",
        "risk_only",
        "combined",
        "behaviour_review",
    }
    assert report["slices"]["all"]["reason_coverage"] == 1
    assert (tmp_path / "report" / "evaluation.png").exists()
    with pytest.raises(FileExistsError):
        evaluate(frozen_dataset, trained_run / "model.bundle.json", tmp_path / "report")


def test_trained_api_keeps_hard_mandate_override(trained_run, tmp_path):
    with TestClient(create_app(tmp_path, model_path=trained_run / "model.bundle.json")) as client:
        health = client.get("/v1/health").json()
        assert health["data_scope"] == "development_mixed"
        state = client.post("/v1/demo/malicious-agent").json()
        decision = state["payments"][0]["decision"]
        assert decision["action"] == "block"
        assert decision["mandate_status"] == "out_of_scope"
        assert decision["reasons"][0]["code"] == "MANDATE_PAYEE_OUT_OF_SCOPE"
        assert decision["calibration_status"] == "heldout_sigmoid_development"


def test_model_change_invalidates_previous_payment_decision(client, bank, trained_run):
    state = client.post("/v1/demo/human").json()
    payment = state["payments"][0]
    bank.predictor = ModelBundle.load(trained_run / "model.bundle.json")
    tx = payment["transaction"]
    result = client.post(
        f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/execute",
        json={
            "decision_id": payment["decision"]["decision_id"],
            "idempotency_key": tx["idempotency_key"],
        },
    )
    assert result.status_code == 409
    assert "model or policy changed" in result.json()["detail"]


def test_cost_matrix_uses_outcomes_not_predictions():
    assert loss(False, "block", 10000) == 500
    assert loss(True, "step_up", 10000) == 30
    assert loss(True, "hold", 10000) == 10
