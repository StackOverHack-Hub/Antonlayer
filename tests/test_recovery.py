"""The passive score floor cannot lose detections through actor-routing changes."""

from copy import deepcopy
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.security import Keyring
from dataset.features import ACTOR_FEATURES
from dataset.preparation_features import PREPARATION_FEATURES
from dataset.records import digest
from dataset.reference_features import RECOVERY_VERSION, extract_reference
from generators.collect import prepare, run_session
from generators.simulate import sample
from tests.test_behaviour_v3 import Adapter

PARENT = Path("artifacts/authenticated-context-20261129-v13/model.bundle.json")


def recovered(parent, logit=-20):
    b = deepcopy(parent.value)
    b.update(
        feature_version=RECOVERY_VERSION,
        risk_parent_actor=deepcopy(b["actor"]),
        risk_recovery_mode="parent_floor",
    )
    b["actor"] = {
        "kind": "logistic",
        "features": ACTOR_FEATURES,
        "classes": ["human", "llm_agent", "scripted_bot"],
        "mean": [0.0] * len(ACTOR_FEATURES),
        "scale": [1.0] * len(ACTOR_FEATURES),
        "coef": [[0.0] * len(ACTOR_FEATURES) for _ in range(3)],
        "intercept": [20.0, 0.0, 0.0],
    }
    b.pop("actor_calibration", None)
    b["risk_recovery"] = {
        "kind": "logistic",
        "features": PREPARATION_FEATURES,
        "classes": ["0", "1"],
        "mean": [0.0] * len(PREPARATION_FEATURES),
        "scale": [1.0] * len(PREPARATION_FEATURES),
        "coef": [[0.0] * len(PREPARATION_FEATURES)],
        "intercept": [logit],
        "calibration": {"slope": 1.0, "intercept": 0.0},
    }
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    return ModelBundle(b)


def test_parent_risk_routing_is_frozen_when_actor_changes(client, bank, monkeypatch):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 202614099, 1, True, True, "payee_change")
    run_session(adapter, task, "script", None, None, 2, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    parent = ModelBundle.load(PARENT)
    low = recovered(parent)
    high = recovered(parent, 20)
    assert low.predict(log)[1] == parent.predict(log)[1]
    assert high.predict(log)[1] >= parent.predict(log)[1]
    with bank.connection() as db:
        ctx = bank.context(db, task["session_id"])
    assert (
        high.predict(log, keyring=bank.keys, context=ctx)[1]
        == parent.predict(log, keyring=bank.keys, context=ctx)[1]
    )


def test_passive_actor_and_risk_do_not_read_producer_claims_or_tokens():
    keys = Keyring.synthetic(202614098)
    row = next(
        sample(202614098, 9, i, keys)
        for i in range(1, 60)
        if sample(202614098, 9, i, keys)["metadata"]["hard_mode"]
        and not sample(202614098, 9, i, keys)["labels"]["fraud_or_compromise"]
    )
    original = EventLog.model_validate(row["events"])
    anonymous = original.model_copy(deep=True)
    for e in anonymous.root:
        e.client.control_channel = "browser"
        if e.transaction:
            e.transaction.delegated = False
            e.transaction.agent_id = None
            e.transaction.mandate_token = None
            e.transaction.request_token = None
            e.transaction.intent_token = None
    assert extract_reference(original) == extract_reference(anonymous)
    parent = ModelBundle.load(PARENT)
    new = recovered(parent, 20)
    assert new.predict(original) == new.predict(anonymous)
    assert new.predict(original)[1] == parent.predict(original)[1]  # No observed-workflow scaffold.
