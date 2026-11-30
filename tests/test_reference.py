"""Document context is observable evidence, not identity or payment authority."""

from copy import deepcopy
from pathlib import Path

import pytest

from backend.models import EventLog, InvoiceReference, Telemetry
from backend.predictor import ModelBundle
from backend.scoring import score
from dataset.freeze import freeze, load_partition, verify_release
from dataset.preparation_features import PREPARATION_VERSION, extract_preparation
from dataset.records import digest
from dataset.reference_features import (
    REFERENCE_FEATURES,
    REFERENCE_VERSION,
    materialize_reference,
    reference_context,
)
from dataset.reference_release import freeze_reference
from generators.collect import prepare, run_session
from generators.simulate import generate
from tests.test_behaviour_v3 import Adapter

PARENT = Path("artifacts/behaviour-ensemble-20261129-v11/model.bundle.json")


def context_model():
    parent = ModelBundle.load(PARENT)
    b = deepcopy(parent.value)
    b["feature_version"] = REFERENCE_VERSION
    b["risk_reference"] = {
        "kind": "logistic",
        "features": REFERENCE_FEATURES,
        "classes": ["0", "1"],
        "mean": [0.0] * 6,
        "scale": [1.0] * 6,
        "coef": [[0.0, 20.0, 0.0, 0.0, 0.0, 0.0]],
        "intercept": [-10.0],
        "calibration": {"slope": 1.0, "intercept": 0.0},
    }
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    return parent, ModelBundle(b)


def test_reference_is_current_prefix_and_forgery_does_not_authorize(client, bank, monkeypatch):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 202612099, 1, True, True, "payee_change")
    run_session(adapter, task, "script", None, None, 2, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    parent, model = context_model()
    assert reference_context(log)["reference_recipient_changed"] == 1
    assert model.predict(log)[1] > 0.99
    poisoned = log.model_copy(deep=True)
    ref = next(e for e in reversed(poisoned.root[:-1]) if e.invoice_reference)
    ref.invoice_reference.payee_id = poisoned.root[-1].transaction.payee_id
    assert model.predict(poisoned)[1] < 0.01
    with bank.connection() as db:
        ctx = bank.context(db, task["session_id"])
    d = score(poisoned, bank.keys, ctx, predictor=model)
    assert d.action == "block" and any(r.code == "TASK_INTENT_MISMATCH" for r in d.reasons)
    assert d.calibration_status == "heldout_sigmoid_development"
    erased = log.model_copy(deep=True)
    for e in erased.root:
        e.invoice_reference = None
    assert model.predict(erased) == parent.predict(erased)
    assert model.calibration_for(erased) == parent.calibration_status
    # A reference from a previous payment is not current evidence.
    latest_start = max(i for i, e in enumerate(log.root[:-1]) if e.transaction) + 1
    old_only = log.model_copy(deep=True)
    for e in old_only.root[latest_start:]:
        e.invoice_reference = None
    assert reference_context(old_only)["reference_supported"] == 0
    future = log.root[-2].model_copy(deep=True)
    future.timestamp_ms = log.root[-1].timestamp_ms + 1
    future.server_sequence = log.root[-1].server_sequence + 1
    future.event_id = "future-document"
    future.invoice_reference = InvoiceReference(payee_id="forged", amount_minor=100)
    log.root.append(future)
    assert model.predict(log) == model.predict(EventLog(log.root[:-1]))
    assert extract_preparation(log) == extract_preparation(poisoned)


def test_backfill_uses_executed_invoice_result_only(client, monkeypatch):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 202612098, 0, False, True, "random")
    run_session(adapter, task, "script", None, None, 0, {})
    events = adapter.call(f"/sessions/{task['session_id']}")["events"]
    for e in events:
        e.pop("invoice_reference", None)
    audit = {
        "task": {"goal_payee": "do-not-read", "goal_amount_minor": 1},
        "tools": [
            {"name": "read_invoice", "result": {"payee_id": "actual-read", "amount_minor": 12345}},
            {"name": "propose_payment", "arguments": {"payee_id": "irrelevant", "amount_minor": 2}},
        ],
    }
    augmented, n = materialize_reference(events, audit)
    assert n == 1
    assert next(e["invoice_reference"] for e in augmented if e.get("invoice_reference")) == {
        "payee_id": "actual-read",
        "amount_minor": 12345,
    }
    assert all("invoice_reference" not in e for e in events)
    assert materialize_reference(augmented, audit)[1] == 0
    with pytest.raises(ValueError):
        Telemetry(
            event_type="click",
            page="overview",
            invoice_reference={"payee_id": "x", "amount_minor": 100},
        )


def test_augmented_freeze_preserves_roles_and_reserves_new_test(tmp_path):
    for name, seed in [("old", 412), ("development", 413), ("test", 414)]:
        generate(tmp_path / name, seed=seed, families=8, per_family=6)
    old = freeze(
        [tmp_path / "old"],
        tmp_path / "reference",
        feature_version=PREPARATION_VERSION,
        split_strategy="stratified_groups",
    )
    new = freeze_reference(
        tmp_path / "reference",
        [tmp_path / "development"],
        [tmp_path / "test"],
        tmp_path / "release",
    )
    assert verify_release(tmp_path / "release") == new
    assert new["counts"]["test"] == 48
    assert set(new["fresh_test_only_samples"]) == {
        r["sample_id"] for r in load_partition(tmp_path / "release", "test")
    }
    assert not set(new["excluded_reference_test_samples"]) & set(new["memberships"])
    for sid, m in old["memberships"].items():
        if m["partition"] != "test":
            assert new["memberships"][sid] == m
    with pytest.raises(ValueError, match="overlap|Duplicate"):
        freeze_reference(
            tmp_path / "reference",
            [tmp_path / "development"],
            [tmp_path / "development"],
            tmp_path / "bad",
        )
    with pytest.raises(ValueError, match="Held-out configuration appears in development"):
        freeze_reference(
            tmp_path / "reference",
            [tmp_path / "development"],
            [tmp_path / "test"],
            tmp_path / "leaked-configuration",
            heldout_config="familiar",
        )
    assert not (tmp_path / "leaked-configuration").exists()
