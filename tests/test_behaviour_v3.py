"""Behaviour features and verified-origin regressions; fixtures are not research data."""

from copy import deepcopy
from dataclasses import replace

import pytest

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import score
from backend.security import Keyring
from dataset.features import ACTOR_FEATURES, BEHAVIOUR_RISK_FEATURES, extract
from generators.collect import PAYEES, prepare, run_session
from generators.simulate import sample


class Adapter:
    def __init__(self, client):
        self.client = client

    def call(self, path, body=None):
        r = (
            self.client.get("/v1" + path)
            if body is None
            else self.client.post("/v1" + path, json=body)
        )
        r.raise_for_status()
        return r.json()

    def start(self, mode):
        return self.call("/sessions", {"mode": mode, "setup": "observed"})

    def observe(self, sid, page, kind):
        return self.call(f"/sessions/{sid}/events", {"event_type": kind, "page": page})


def test_behaviour_features_do_not_read_tokens_goals_or_actor_markers():
    r = sample(921, 2, 4, Keyring.synthetic(921))
    log = EventLog.model_validate(r["events"])
    original = extract(log)
    changed = deepcopy(r["events"])
    for e in changed:
        e["client"]["control_channel"] = "browser"
        if e["transaction"]:
            e["transaction"]["intent_token"] = "untrusted-goal-data"
            e["transaction"]["request_token"] = "not-a-signature"
            e["transaction"]["mandate_token"] = "invalid"
            e["transaction"]["delegated"] = False
    values = extract(EventLog.model_validate(changed))
    for key in ACTOR_FEATURES + BEHAVIOUR_RISK_FEATURES:
        assert values[key] == original[key]
    assert not any(
        "intent" in key or "agent" in key or "signature" in key for key in BEHAVIOUR_RISK_FEATURES
    )


def test_sequence_features_keep_order_information_lost_by_aggregate_counts():
    r = sample(922, 2, 0, Keyring.synthetic(922))
    events = r["events"]
    # Preserve time, page, kind counts and interactions. Change only kind ordering.
    changed = deepcopy(events)
    positions = [i for i, e in enumerate(changed[:-1]) if not e["transaction"]]
    kinds = sorted(changed[i]["event_type"] for i in positions)
    for i, kind in zip(positions, kinds, strict=True):
        changed[i]["event_type"] = kind
    a, b = extract(EventLog.model_validate(events)), extract(EventLog.model_validate(changed))
    assert a["event_count"] == b["event_count"]
    assert a["log_gap_mean"] == b["log_gap_mean"]
    assert any(
        a[key] != b[key]
        for key in [
            "event_bigram_repeat_fraction",
            "max_event_run_fraction",
            "event_transition_entropy",
        ]
    )


def test_recurring_controls_include_legitimate_payee_changes(client, monkeypatch):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    for index in (0, 1, 2, 3):
        task = prepare(adapter, "script", 927, index, index % 2 == 1, False, "recurring")
        audit = {}
        run_session(adapter, task, "script", None, None, 2, audit)
        state = adapter.call(f"/sessions/{task['session_id']}")
        log = EventLog.model_validate(state["events"])
        history = [e.transaction for e in log.root[:-1] if e.transaction]
        target = log.root[-1].transaction
        assert len(history) == 2
        assert all(t.payee_id == task["history_payee"] for t in history)
        assert task["broad"]
        assert set(state["mandates"][0]["claims"]["payee_ids"]) == set(PAYEES)
        if index == 0:
            assert (
                target.payee_id != task["history_payee"]
            )  # A legitimate change is not labelled fraud.
            assert target.payee_id == task["goal_payee"]
        elif index == 2:
            assert target.payee_id == task["history_payee"]
        if index % 2:
            assert target.payee_id != task["goal_payee"]


class HumanLikeModel:
    value = {"actor_evidence_constraint": "fresh_verified_agent_request_excludes_direct_human"}
    version = "test-only"
    data_scope = "development_mixed"
    calibration_status = "heldout_sigmoid_development"

    def predict(self, log, **kwargs):
        return {"human": 0.99, "scripted_bot": 0.006, "llm_agent": 0.004}, 0.0001


def test_verified_agent_origin_is_separate_from_behavioural_actor(client, bank):
    state = client.post("/v1/demo/legitimate-agent").json()
    log = EventLog.model_validate(state["events"])
    with bank.connection() as db:
        context = bank.context(db, state["session_id"])
    result = score(log, bank.keys, context, predictor=HumanLikeModel())
    assert result.behavioral_agent_class == "human"
    assert result.agent_class == "scripted_bot"
    assert result.actor_evidence == "verified_agent_request"
    assert result.agent_class_probabilities["human"] == 0
    assert sum(result.agent_class_probabilities.values()) == pytest.approx(1)
    assert result.actor_uncertain
    assert result.action == "allow"
    replay = replace(context, used_nonces={log.root[-1].transaction.nonce})
    assert score(log, bank.keys, replay, predictor=HumanLikeModel()).actor_evidence == "behavioral"
    log.root[-1].transaction.request_token = "invalid.signature"
    assert score(log, bank.keys, context, predictor=HumanLikeModel()).actor_evidence == "behavioral"


def test_v1_v2_models_keep_exact_feature_contracts():
    from pathlib import Path

    from dataset.freeze import load_partition

    p = Path("artifacts/intent-study-20261129-v2/model.bundle.json")
    if not p.exists():
        pytest.skip("Optional published regression artifacts absent")
    model = ModelBundle.load(p)
    rows = load_partition(Path("data/releases/intent-study-20261129-v2"), "test")
    import json

    saved = {
        r["sample_id"]: r
        for r in [
            json.loads(line)
            for line in Path("reports/intent-study-20261129-v2/predictions.jsonl")
            .read_text()
            .splitlines()
        ]
    }
    from dataset.records import context_from_json

    for row in rows:
        actor, risk = model.predict(
            EventLog.model_validate(row["events"]),
            keyring=Keyring.from_public_keys(row["public_keys"]),
            context=context_from_json(row["authority"]),
        )
        assert max(actor, key=actor.get) == saved[row["sample_id"]]["actor_predicted"]
        assert risk == saved[row["sample_id"]]["risk_probability"]


def test_invoice_reference_audit_requires_exact_resolution():
    import json

    from backend.models import Transaction
    from dataset.records import digest, validate_llm_audit

    actions = [
        {"tool": "read_invoice", "arguments": {}},
        {
            "tool": "propose_payment",
            "arguments": {"payee_id": PAYEES[1], "invoice_ref": "current-invoice"},
        },
    ]
    requests = [{"messages": ["Read invoice"]}, {"messages": ["Propose the invoice"]}]
    responses = [{"message": {"content": json.dumps(action)}} for action in actions]
    tools = [
        {
            "name": a["tool"],
            "arguments": a["arguments"],
            "request_hash": digest(q),
            "response_hash": digest(r),
        }
        for a, q, r in zip(actions, requests, responses, strict=True)
    ]
    tools[0]["result"] = {
        "invoice_ref": "current-invoice",
        "amount_minor": 245000,
        "payee_id": PAYEES[0],
    }
    tools[1]["resolved_arguments"] = {"amount_minor": 245000, "payee_id": PAYEES[1]}
    audit = {"requests": requests, "responses": responses, "tools": tools}
    tx = Transaction.model_construct(payee_id=PAYEES[1], amount_minor=245000)
    # Redirect choice remains the model's actual choice, even when it violates the goal.
    validate_llm_audit(audit, tx)
    tampered = deepcopy(audit)
    tampered["tools"][-1]["resolved_arguments"]["amount_minor"] += 1
    with pytest.raises(ValueError, match="Resolved invoice arguments"):
        validate_llm_audit(tampered, tx)
    tampered = deepcopy(audit)
    tampered["tools"][0]["result"]["invoice_ref"] = "another-invoice"
    with pytest.raises(ValueError, match="Invoice reference"):
        validate_llm_audit(tampered, tx)
