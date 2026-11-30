"""Measured preparation phases, strict contracts and portable ensemble inference."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model
from backend.security import Keyring
from dataset.joint_features import JOINT_ACTOR_FEATURES, PHASE_FEATURES, extract_joint
from dataset.records import digest
from generators.simulate import sample
from training.joint import fit_joint


def phase_log():
    row = sample(481, 2, 0, Keyring.synthetic(481))
    template = row["events"][-1]
    events = []
    for index, duration in enumerate((1000, 1200, 2400)):
        base = index * 5000
        before = deepcopy(row["events"][0])
        before.update(timestamp_ms=base, event_type="page_view", page="overview", transaction=None)
        before["event_id"] = f"before-{index}"
        before["server_sequence"] = 2 * index + 1
        after = deepcopy(template)
        after["event_id"] = f"after-{index}"
        after["server_sequence"] = 2 * index + 2
        after["timestamp_ms"] = base + duration
        after["transaction"]["transaction_id"] = f"phase-{index}"
        events.extend([before, after])
    return EventLog.model_validate(events)


def test_phase_comparison_uses_measured_prior_preparation():
    log = phase_log()
    f = extract_joint(log)
    assert f["phase_supported"] == 1
    assert f["phase_duration_ratio"] == pytest.approx(np.log1p(2400 / 1100))
    assert set(PHASE_FEATURES) <= set(f)
    # Remove prior preparation. Consecutive prior payments must use the background model.
    log.root = [log.root[i] for i in (1, 3, 4, 5)]
    assert extract_joint(log)["phase_supported"] == 0


def test_joint_features_ignore_goal_authority_source_and_future_events():
    log = phase_log()
    original = extract_joint(log)
    changed = log.model_copy(deep=True)
    for event in changed.root:
        event.client.control_channel = "tool"
        event.session_id = "renamed-session"
        event.principal_id = "renamed-principal"
        event.timestamp_ms += 777777
        if event.transaction:
            event.transaction.intent_token = "invalid-goal"
            event.transaction.request_token = "invalid-request"
            event.transaction.mandate_token = "invalid-mandate"
            event.transaction.delegated = not event.transaction.delegated
    future = changed.root[-2].model_copy(deep=True)
    future.timestamp_ms = changed.root[-1].timestamp_ms + 10000
    changed.root.append(future)
    assert all(extract_joint(changed)[c] == original[c] for c in JOINT_ACTOR_FEATURES)


@pytest.mark.parametrize(
    "kind,cls", [("forest", RandomForestClassifier), ("extra", ExtraTreesClassifier)]
)
def test_joint_ensemble_export_matches_sklearn_float32_thresholds(kind, cls):
    rng = np.random.default_rng(821)
    x = rng.normal(size=(150, 4))
    y = np.arange(150) % 3
    weights = rng.uniform(1, 4, len(y))
    exported = fit_joint(kind, x, y, list("abcd"), 42, weights=weights, actor=True)
    reference = cls(
        n_estimators=96, max_depth=10, min_samples_leaf=10, random_state=42, n_jobs=1
    ).fit(x, y, sample_weight=weights)
    probes = x[:10].copy()
    tree = reference.estimators_[0].tree_
    probes[0, tree.feature[0]] = tree.threshold[0]
    for row, expected in zip(probes, reference.predict_proba(probes), strict=True):
        assert list(
            predict_model(exported, dict(zip("abcd", row, strict=True))).values()
        ) == pytest.approx(expected)


def test_temporal_model_requires_joint_contract_and_supported_route():
    parent_path = Path("artifacts/behaviour-guarded-20261129-v6/model.bundle.json")
    if not parent_path.exists():
        pytest.skip("Optional development parent absent")
    parent = ModelBundle.load(parent_path)
    value = deepcopy(parent.value)
    value["risk_temporal"] = deepcopy(value["risk_fallback"])
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    with pytest.raises(ValueError, match="temporal"):
        ModelBundle(value)
    value["feature_version"] = "event-prefix-joint-v4"
    value["risk_temporal"] = {
        "kind": "logistic",
        "features": PHASE_FEATURES,
        "classes": ["0", "1"],
        "mean": [0] * len(PHASE_FEATURES),
        "scale": [1] * len(PHASE_FEATURES),
        "coef": [[0] * len(PHASE_FEATURES)],
        "intercept": [0],
        "calibration": {"slope": 0.0, "intercept": 0.0},
    }
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    model = ModelBundle(value)
    assert model.predict(phase_log())[1] == 0.5
    row = sample(471, 2, 0, Keyring.synthetic(471))
    log = EventLog.model_validate(row["events"])
    assert extract_joint(log)["phase_supported"] == 0
    assert model.predict(log)[1] == parent.predict(log)[1]
