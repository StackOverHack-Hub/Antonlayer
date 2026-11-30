"""Check history-domain isolation, frozen development groups and provider recovery."""

from copy import deepcopy
from urllib.error import HTTPError, URLError

import pytest

from backend.lab import JobRequest
from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import PROFILE_SUPPORT, extract, history_supported
from dataset.freeze import freeze
from dataset.records import digest, read_records
from generators.local_transport import ProviderUnavailable, model_json
from generators.simulate import generate


def test_training_only_groups_never_reach_validation_or_test(tmp_path):
    generate(tmp_path / "raw", seed=1201, families=12, per_family=30)
    rows = list(read_records(tmp_path / "raw"))
    chosen = rows[0]
    related = {
        r["metadata"]["sample_id"]
        for r in rows
        if set(r["metadata"]["group_keys"]) & set(chosen["metadata"]["group_keys"])
    }
    m = freeze(
        [tmp_path / "raw"], tmp_path / "release", training_only={chosen["metadata"]["sample_id"]}
    )
    assert related <= set(m["training_only_samples"])
    assert all(m["memberships"][sid]["partition"] == "train" for sid in m["training_only_samples"])
    assert m["counts"]["test"] > 0
    with pytest.raises(ValueError, match="Training-only"):
        JobRequest(kind="freeze", name="check", collections=["a"], training_collections=["b"])


def test_history_support_uses_prior_consistency_and_has_explicit_boundaries():
    f = {"prior_transactions": 2, "dominant_payee_share": 0.75, "prior_amount_cv": 0.25}
    assert history_supported(f)
    for key, value in [
        ("prior_transactions", 1),
        ("dominant_payee_share", 0.74),
        ("prior_amount_cv", 0.26),
    ]:
        assert not history_supported({**f, key: value})
    assert history_supported({**f, "new_payee": 1, "task_intent_mismatch": 1})


def test_local_provider_retries_identical_stateless_request_and_stops_on_exhaustion():
    audit, calls = {}, []
    body = {"messages": [{"role": "user", "content": "test fixture"}]}

    def send(url, payload):
        calls.append((url, deepcopy(payload)))
        if len(calls) < 3:
            raise URLError("fixture disconnect")
        return {"ok": True}

    assert model_json(send, "http://127.0.0.1:11434/api/chat", body, audit, delays=(0, 0)) == {
        "ok": True
    }
    assert len(calls) == 3 and all(c == calls[0] for c in calls)
    assert len(audit["transport_failures"]) == 2

    def unavailable(_url, _body):
        raise URLError("fixture unavailable")

    with pytest.raises(ProviderUnavailable):
        model_json(unavailable, "local", body, {}, delays=(0,))

    def bad_request(_url, _body):
        raise HTTPError("local", 422, "fixture invalid request", {}, None)

    errors = {}
    with pytest.raises(HTTPError):
        model_json(bad_request, "local", body, errors, delays=(0,))
    assert errors["transport_failures"] == []


def test_unsupported_history_preserves_background_probabilities(client):
    from pathlib import Path

    from generators.collect import prepare, run_session
    from tests.test_behaviour_v3 import Adapter

    base = ModelBundle.load(Path("artifacts/intent-study-20261129-v2/model.bundle.json"))
    path = Path("artifacts/behaviour-study-20261129-v3/model.bundle.json")
    if not path.exists():
        pytest.skip("Optional study artifact absent")
    value = deepcopy(ModelBundle.load(path).value)
    value["risk_background"] = deepcopy(base.value["risk_fallback"])
    value["risk_profile_support"] = dict(PROFILE_SUPPORT)
    value["risk_fallback"]["calibration"] = {"slope": 0, "intercept": -10}
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    routed = ModelBundle(value)
    adapter = Adapter(client)
    for profile, history in [("random", 0), ("recurring", 2)]:
        task = prepare(adapter, "script", 1203, 2, False, False, profile)
        run_session(adapter, task, "script", None, None, history, {})
        log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
        assert history_supported(extract(log)) == (profile == "recurring")
        probability = routed.predict(log)[1]
        if profile == "random":
            assert probability == base.predict(log)[1]
        else:
            assert probability == pytest.approx(0.0000453978687)
