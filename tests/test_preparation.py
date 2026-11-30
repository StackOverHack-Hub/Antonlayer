"""First-payment support, unbiased frozen roles, calibrated inference and hold review."""

import math
from copy import deepcopy
from pathlib import Path

import pytest

from backend.decision_policy import REVIEW_HOLD_POLICY, REVIEW_POLICY, behaviour_review
from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.security import Keyring
from dataset.features import extract
from dataset.freeze import PARTITIONS, freeze, load_partition
from dataset.preparation_features import (
    PREPARATION_FEATURES,
    PREPARATION_VERSION,
    extract_preparation,
)
from dataset.records import digest
from generators.collect import prepare, run_session
from generators.simulate import generate
from tests.test_behaviour_v3 import Adapter


def test_first_preparation_has_local_baseline_and_ignores_authority(client, monkeypatch):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 1578, 0, False, True, "random")
    run_session(adapter, task, "script", None, None, 0, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    values = extract_preparation(log)
    assert values["phase_supported"] == 0 and values["preparation_observed_support"] == 1
    assert math.isfinite(values["decision_planning_ratio"])
    changed = log.model_copy(deep=True)
    for e in changed.root:
        e.client.control_channel = "browser"
        e.session_id = "renamed"
        e.principal_id = "new-principal"
        e.timestamp_ms += 123000
        if e.transaction:
            e.transaction.intent_token = None
            e.transaction.mandate_token = None
            e.transaction.request_token = None
            e.transaction.delegated = False
    future = changed.root[-2].model_copy(deep=True)
    future.timestamp_ms = changed.root[-1].timestamp_ms + 500
    changed.root.append(future)
    assert all(extract_preparation(changed)[c] == values[c] for c in PREPARATION_FEATURES)


def test_stratified_groups_populate_both_formats_in_all_roles(tmp_path):
    generate(tmp_path / "raw", seed=812, families=40, per_family=6)
    manifest = freeze(
        [tmp_path / "raw"],
        tmp_path / "release",
        split_strategy="stratified_groups",
        feature_version=PREPARATION_VERSION,
    )
    assert manifest["heldout_config"] is None and manifest["forced_test_groups"] == []
    groups = set()
    for role in PARTITIONS:
        rows = load_partition(tmp_path / "release", role)
        assert {r["metadata"]["evaluation_config"] for r in rows} == {"familiar", "invoice-note-v2"}
        current = {r["metadata"]["group_id"] for r in rows}
        assert not current & groups
        groups |= current


def test_hold_review_requires_real_approval_and_preserves_signature_failure(
    client, bank, monkeypatch
):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 1579, 2, False, True, "recurring")
    run_session(adapter, task, "script", None, None, 2, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    assert behaviour_review(log, "hold", REVIEW_POLICY) == ("hold", None)
    assert behaviour_review(log, "hold", REVIEW_HOLD_POLICY) == (
        "step_up",
        "RISK_REVIEW_CONFIRMATION_REQUIRED",
    )
    from backend.scoring import score

    class HoldModel:
        value = {
            "decision_policy": REVIEW_HOLD_POLICY,
            "actor_assessment_version": "selective-actor-v1",
        }
        version = "test"
        data_scope = "development_mixed"
        calibration_status = "heldout_sigmoid_development"

        def predict(self, *_, **__):
            return {"human": 0.6, "llm_agent": 0.2, "scripted_bot": 0.2}, 0.3

    with bank.connection() as db:
        context = bank.context(db, task["session_id"])
    log.root[-1].transaction.intent_token = None
    d = score(log, bank.keys, context, predictor=HoldModel())
    # Missing exact task authority still overrides approval review.
    assert d.action == "block"
    assert d.actor_assessment == "unresolved"


def test_calibrated_actor_json_inference_and_legacy_risk_route():
    p = Path("artifacts/behaviour-models-20261129-v7/model.bundle.json")
    if not p.exists():
        pytest.skip("Optional development parent absent")
    parent = ModelBundle.load(p)
    value = deepcopy(parent.value)
    value["feature_version"] = PREPARATION_VERSION
    from dataset.preparation_features import ACTOR_LOGIT_FEATURES

    value["actor_calibration"] = {
        "kind": "logistic",
        "features": ACTOR_LOGIT_FEATURES,
        "classes": ["human", "llm_agent", "scripted_bot"],
        "mean": [0] * 3,
        "scale": [1] * 3,
        "coef": [[0] * 3] * 3,
        "intercept": [0] * 3,
    }
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    model = ModelBundle(value)
    from generators.simulate import sample

    log = EventLog.model_validate(sample(822, 3, 0, Keyring.synthetic(822))["events"])
    assert model.predict(log)[0] == pytest.approx(
        {"human": 1 / 3, "llm_agent": 1 / 3, "scripted_bot": 1 / 3}
    )
    assert model.predict(log)[1] == parent.predict(log)[1]
    assert extract(log)["prior_transactions"] == extract_preparation(log)["prior_transactions"]


def test_hold_becomes_bound_approval_with_no_automatic_execution(client, bank):
    class HoldModel:
        value = {
            "decision_policy": REVIEW_HOLD_POLICY,
            "actor_assessment_version": "selective-actor-v1",
        }
        version = "hold-test"
        data_scope = "development_mixed"
        calibration_status = "heldout_sigmoid_development"

        def predict(self, *_args, **_kwargs):
            return {"human": 0.6, "scripted_bot": 0.2, "llm_agent": 0.2}, 0.3

    sid = client.post("/v1/sessions", json={"mode": "human", "setup": "observed"}).json()[
        "session_id"
    ]
    for _ in range(2):
        client.post(
            f"/v1/sessions/{sid}/payments",
            json={"payee_id": "aster-utilities", "amount_minor": 10000},
        ).raise_for_status()
    bank.predictor = HoldModel()
    tx = client.post(
        f"/v1/sessions/{sid}/payments", json={"payee_id": "aster-utilities", "amount_minor": 245000}
    ).json()
    base = f"/v1/sessions/{sid}/payments/{tx['transaction_id']}"
    decision = client.post(base + "/score").json()
    assert decision["action"] == "step_up" and decision["actor_assessment"] == "unresolved"
    assert any(r["code"] == "RISK_REVIEW_CONFIRMATION_REQUIRED" for r in decision["reasons"])
    body = {"decision_id": decision["decision_id"], "idempotency_key": tx["idempotency_key"]}
    assert client.post(base + "/execute", json=body).status_code == 409
    client.post(
        base + "/approve-step-up", json={"decision_id": decision["decision_id"]}
    ).raise_for_status()
    first = client.post(base + "/execute", json=body)
    first.raise_for_status()
    assert client.post(base + "/execute", json=body).json() == first.json()


def test_first_payment_uses_observed_model_but_signed_context_keeps_task_model(
    client, bank, monkeypatch
):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    path = Path("artifacts/behaviour-models-20261129-v7/model.bundle.json")
    if not path.exists():
        pytest.skip("Optional development parent absent")
    parent = ModelBundle.load(path)
    value = deepcopy(parent.value)
    value["feature_version"] = PREPARATION_VERSION
    from dataset.features import BEHAVIOUR_RISK_FEATURES

    columns = BEHAVIOUR_RISK_FEATURES
    value["risk_observed"] = {
        "kind": "logistic",
        "features": columns,
        "classes": ["0", "1"],
        "mean": [0] * len(columns),
        "scale": [1] * len(columns),
        "coef": [[0] * len(columns)],
        "intercept": [0],
        "calibration": {"slope": 0, "intercept": math.log(9)},
    }
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    model = ModelBundle(value)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 1613, 0, False, True, "random")
    run_session(adapter, task, "script", None, None, 0, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    assert extract_preparation(log)["phase_supported"] == 0
    assert model.predict(log)[1] == pytest.approx(0.9)
    with bank.connection() as db:
        context = bank.context(db, task["session_id"])
    assert (
        model.predict(log, keyring=bank.keys, context=context)[1]
        == parent.predict(log, keyring=bank.keys, context=context)[1]
    )
    log.root[0].page = "other-client-start"
    assert model.predict(log)[1] == parent.predict(log)[1]


def test_retest_preserves_development_bytes_and_excludes_opened_test(tmp_path):
    from dataset.freeze import freeze_retest, verify_release

    generate(tmp_path / "old", seed=1812, families=16, per_family=6)
    generate(tmp_path / "fresh", seed=1813, families=16, per_family=6)
    old = freeze(
        [tmp_path / "old"],
        tmp_path / "reference",
        feature_version=PREPARATION_VERSION,
        split_strategy="stratified_groups",
    )
    new = freeze_retest(tmp_path / "reference", [tmp_path / "fresh"], tmp_path / "retest")
    assert verify_release(tmp_path / "retest") == new
    assert new["counts"]["test"] == 96
    assert new["reference_release_hash"] == old["dataset_hash"]
    assert not set(new["excluded_reference_test_samples"]) & set(new["memberships"])
    for role in PARTITIONS[:-1]:
        for name in ("events", "labels", "metadata"):
            assert (tmp_path / "reference" / role / f"{name}.jsonl").read_bytes() == (
                tmp_path / "retest" / role / f"{name}.jsonl"
            ).read_bytes()
    with pytest.raises(ValueError, match="overlaps"):
        freeze_retest(tmp_path / "reference", [tmp_path / "old"], tmp_path / "overlap")
    assert not (tmp_path / "overlap").exists()


def test_temperature_preserves_class_and_llm_gate_preserves_script_risk(client, monkeypatch):
    from dataset.preparation_features import ACTOR_LOGIT_FEATURES

    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    parent = ModelBundle.load(Path("artifacts/behaviour-models-20261129-v7/model.bundle.json"))
    value = deepcopy(parent.value)
    value["feature_version"] = PREPARATION_VERSION
    value["actor_calibration"] = {
        "kind": "logistic",
        "features": ACTOR_LOGIT_FEATURES,
        "classes": ["human", "llm_agent", "scripted_bot"],
        "mean": [0.0, 0.0, 0.0],
        "scale": [1.0, 1.0, 1.0],
        "coef": [[float(i == j) / 2 for j in range(3)] for i in range(3)],
        "intercept": [0.0, 0.0, 0.0],
    }
    value["risk_observed_llm_gate"] = 0.8
    from dataset.features import BEHAVIOUR_RISK_FEATURES

    cols = BEHAVIOUR_RISK_FEATURES
    value["risk_observed"] = {
        "kind": "logistic",
        "features": cols,
        "classes": ["0", "1"],
        "mean": [0] * len(cols),
        "scale": [1] * len(cols),
        "coef": [[0] * len(cols)],
        "intercept": [0],
        "calibration": {"slope": 0.0, "intercept": math.log(99)},
    }
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    model = ModelBundle(value)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 1814, 0, False, True, "random")
    run_session(adapter, task, "script", None, None, 0, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    old_actor, old_risk = parent.predict(log)
    new_actor, new_risk = model.predict(log)
    assert old_actor["llm_agent"] < 0.8
    assert new_risk == old_risk
    assert max(new_actor, key=new_actor.get) == max(old_actor, key=old_actor.get)
    assert max(new_actor.values()) < max(old_actor.values())


def test_conservative_ensemble_keeps_parent_flags_and_learned_gate(client, bank, monkeypatch):
    from dataset.features import ACTOR_FEATURES, BEHAVIOUR_RISK_FEATURES

    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    parent = ModelBundle.load(Path("artifacts/behaviour-models-20261129-v7/model.bundle.json"))
    value = deepcopy(parent.value)
    value.update(
        feature_version=PREPARATION_VERSION,
        risk_observed_actor_gate="llm_argmax",
        risk_observed_conservative=True,
    )
    cols = BEHAVIOUR_RISK_FEATURES
    value["risk_observed"] = {
        "kind": "logistic",
        "features": cols,
        "classes": ["0", "1"],
        "mean": [0] * len(cols),
        "scale": [1] * len(cols),
        "coef": [[0] * len(cols)],
        "intercept": [0],
        "calibration": {"slope": 0.0, "intercept": -100.0},
    }
    adapter = Adapter(client)
    task = prepare(adapter, "script", 1815, 0, False, True, "random")
    run_session(adapter, task, "script", None, None, 0, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    old_actor, old_risk = parent.predict(log)
    assert max(old_actor, key=old_actor.get) != "llm_agent"
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    assert ModelBundle(value).predict(log)[1] == old_risk
    # Force the learned gate to LLM, then check both branch orderings.
    value["actor"] = {
        "kind": "logistic",
        "features": ACTOR_FEATURES,
        "classes": ["human", "llm_agent", "scripted_bot"],
        "mean": [0] * len(ACTOR_FEATURES),
        "scale": [1] * len(ACTOR_FEATURES),
        "coef": [[0] * len(ACTOR_FEATURES) for _ in range(3)],
        "intercept": [-10, 10, -10],
    }
    for intercept in [-100.0, 100.0]:
        value["risk_observed"]["calibration"]["intercept"] = intercept
        value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
        score = ModelBundle(value).predict(log)[1]
        assert score >= old_risk
        if intercept < 0:
            assert score == old_risk
        else:
            assert score > 0.99
    from backend.scoring import score as score_decision

    with bank.connection() as db:
        context = bank.context(db, task["session_id"])
    decision = score_decision(log, bank.keys, context, predictor=ModelBundle(value))
    assert decision.calibration_status == "conservative_max_of_calibrated_branches_development"
