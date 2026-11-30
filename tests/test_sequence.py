"""Passive sequence inputs cannot read identity or invoice claims."""

from copy import deepcopy
from pathlib import Path

import pytest

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.security import Keyring
from dataset.records import digest
from dataset.sequence_features import SEQUENCE_FEATURES, SEQUENCE_VERSION, extract_sequence
from generators.simulate import sample


def test_sequence_ignores_producer_claims_and_uses_only_prefix():
    row = sample(202615099, 9, 2, Keyring.synthetic(202615099))
    original = EventLog.model_validate(row["events"])
    changed = original.model_copy(deep=True)
    for e in changed.root:
        e.client.control_channel = "browser"
        e.event_id = "renamed"
        e.timestamp_ms += 100000
        e.invoice_reference = None
        if e.transaction:
            e.transaction.delegated = False
            e.transaction.agent_id = None
            e.transaction.request_token = None
            e.transaction.mandate_token = None
            e.transaction.intent_token = None
    assert extract_sequence(original) == extract_sequence(changed)
    assert set(SEQUENCE_FEATURES) <= extract_sequence(original).keys()


def test_sequence_parent_mode_keeps_original_predictions():
    parent = ModelBundle.load(
        Path("artifacts/authenticated-context-20261129-v13/model.bundle.json")
    )
    b = deepcopy(parent.value)
    b.update(feature_version=SEQUENCE_VERSION, sequence_mode="parent", risk_parent_actor=b["actor"])
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    new = ModelBundle(b)
    for i in range(12):
        log = EventLog.model_validate(
            sample(202615098, 9, i, Keyring.synthetic(202615098))["events"]
        )
        assert new.predict(log) == parent.predict(log)
    b["sequence_mode"] = "replace"
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    with pytest.raises(ValueError, match="declared mode"):
        ModelBundle(b)
