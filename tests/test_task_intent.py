"""Authority regressions. Integration fixtures never enter research collections."""

from dataclasses import replace

import jwt
import pytest

from backend.models import EventLog, Transaction
from backend.scoring import score
from backend.security import IntentClaims
from dataset.features import extract
from dataset.records import context_from_json
from generators.collect import PAYEES, prepare, run_session


def setup_agent(client, *, goal=True):
    state = client.post("/v1/sessions", json={"mode": "agent", "setup": "observed"}).json()
    sid = state["session_id"]
    client.post(
        f"/v1/sessions/{sid}/mandates",
        json={
            "payee_ids": PAYEES,
            "max_amount_minor": 1000000,
            "budget_minor": 5000000,
            "max_transactions": 10,
            "valid_for_seconds": 3600,
        },
    ).raise_for_status()
    if goal:
        client.post(
            f"/v1/sessions/{sid}/task-intents", json={"payee_id": PAYEES[0], "amount_minor": 245000}
        ).raise_for_status()
    return sid


def proposal(client, sid, payee=PAYEES[0], amount=245000):
    response = client.post(
        f"/v1/sessions/{sid}/payments", json={"payee_id": payee, "amount_minor": amount}
    )
    response.raise_for_status()
    snapshot = client.get(f"/v1/sessions/{sid}/collection-snapshot").json()
    return (
        Transaction.model_validate(response.json()),
        EventLog.model_validate(snapshot["events"]),
        context_from_json(snapshot["authority"]),
    )


def test_broad_mandate_does_not_authorize_redirect_or_amount_change(client, bank):
    sid = setup_agent(client)
    for payee, amount in [(PAYEES[1], 245000), (PAYEES[0], 245001)]:
        tx, log, context = proposal(client, sid, payee, amount)
        decision = score(log, bank.keys, context)
        assert decision.mandate_status == "valid"
        assert decision.action == "block"
        assert decision.reasons[0].code == "TASK_INTENT_MISMATCH"
        features = extract(log, keyring=bank.keys, context=context)
        assert features["task_intent_mismatch"] == 1
        assert features["task_intent_matched"] == 0


def test_missing_task_approval_and_context_authority_fail_closed(client, bank):
    sid = setup_agent(client, goal=False)
    tx, log, context = proposal(client, sid)
    assert score(log, bank.keys, context).action == "hold"
    assert bank.keys.check_intent(tx, sid, log.root[0].principal_id, context) == "missing"
    tx.delegated = False
    tx.mandate_token = tx.request_token = tx.agent_id = None
    result = bank.keys.verify(
        tx, sid, log.root[0].principal_id, context, automation_suspected=False
    )
    assert result.override == "step_up"


@pytest.mark.parametrize(
    "mutation",
    ["signature", "type", "principal", "session", "agent", "expired", "superseded", "replayed"],
)
def test_intent_tampering_and_stale_authority(client, bank, mutation):
    sid = setup_agent(client)
    tx, log, context = proposal(client, sid)
    principal = log.root[0].principal_id
    claims = jwt.decode(tx.intent_token, options={"verify_signature": False})
    expected = "invalid"
    if mutation == "signature":
        tx.intent_token += "broken"
    elif mutation == "type":
        tx.intent_token = tx.mandate_token
    elif mutation in {"principal", "session", "agent"}:
        field = {"principal": "sub", "session": "session_id", "agent": "agent_id"}[mutation]
        claims[field] = "other"
        tx.intent_token = bank.keys.issue_intent(IntentClaims.model_validate(claims))
    elif mutation == "expired":
        context = replace(context, now_ms=claims["exp"] * 1000)
        expected = "expired"
    elif mutation == "superseded":
        context = replace(context, active_intent_id="new-approval")
    else:
        context = replace(context, used_intents={claims["jti"]})
        expected = "replayed"
    assert bank.keys.check_intent(tx, sid, principal, context) == expected
    # Re-sign request to prove the issuer goal check remains independent of agent evidence.
    tx.request_token = bank.keys.sign_request(tx, sid, principal, context.now_ms)
    verification = bank.keys.verify(tx, sid, principal, context, automation_suspected=False)
    assert verification.override in {"block", "hold"}


def test_swapping_intent_breaks_request_binding(client, bank):
    sid = setup_agent(client)
    tx, log, context = proposal(client, sid)
    claims = jwt.decode(tx.intent_token, options={"verify_signature": False})
    claims["amount_minor"] += 1
    tx.intent_token = bank.keys.issue_intent(IntentClaims.model_validate(claims))
    result = bank.keys.verify(
        tx, sid, log.root[0].principal_id, context, automation_suspected=False
    )
    assert result.reasons[0].code == "REQUEST_BINDING_INVALID"


def test_successful_execution_consumes_exact_intent(client, bank):
    sid = setup_agent(client)
    tx, log, context = proposal(client, sid)
    decision = bank.score_payment(sid, tx.transaction_id)
    if decision.action == "step_up":
        bank.approve_step_up(sid, tx.transaction_id, decision.decision_id)
    from backend.models import ExecuteRequest

    receipt = bank.execute(
        sid,
        tx.transaction_id,
        ExecuteRequest(decision_id=decision.decision_id, idempotency_key=tx.idempotency_key),
    )
    assert receipt["status"] == "completed"
    tx2, log2, context2 = proposal(client, sid)
    assert bank.keys.check_intent(tx2, sid, log2.root[0].principal_id, context2) == "replayed"
    assert score(log2, bank.keys, context2).action == "block"
    assert (
        bank.execute(
            sid,
            tx.transaction_id,
            ExecuteRequest(decision_id=decision.decision_id, idempotency_key=tx.idempotency_key),
        )
        == receipt
    )


def test_human_actor_misclassification_cannot_manufacture_delegation(client, bank):
    sid = client.post("/v1/sessions", json={"mode": "human", "setup": "observed"}).json()[
        "session_id"
    ]
    _, log, context = proposal(client, sid)

    class WrongActor:
        version = "test"
        data_scope = "development_mixed"
        calibration_status = "heldout_sigmoid_development"

        def predict(self, log, **kwargs):
            return {"human": 0.01, "scripted_bot": 0.01, "llm_agent": 0.98}, 0.0001

    decision = score(log, bank.keys, context, predictor=WrongActor())
    assert decision.agent_class == "llm_agent"
    assert decision.mandate_status == "not_applicable"
    assert decision.action == "allow"


def test_collector_approval_precedes_untrusted_tools(client, bank, monkeypatch):
    class Adapter:
        def call(self, path, body=None):
            r = client.get("/v1" + path) if body is None else client.post("/v1" + path, json=body)
            r.raise_for_status()
            return r.json()

        def start(self, mode):
            return self.call("/sessions", {"mode": mode, "setup": "observed"})

        def observe(self, sid, page, kind):
            return self.call(f"/sessions/{sid}/events", {"event_type": kind, "page": page})

    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter()
    task = prepare(adapter, "script", 82, 3, True, True)
    audit = {}
    run_session(adapter, task, "script", None, None, 2, audit)
    snapshot = adapter.call(f"/sessions/{task['session_id']}/collection-snapshot")
    log = EventLog.model_validate(snapshot["events"])
    context = context_from_json(snapshot["authority"])
    assert context.intent_required
    assert (
        bank.keys.check_intent(
            log.root[-1].transaction, task["session_id"], log.root[0].principal_id, context
        )
        == "mismatch"
    )
    assert len({e.transaction.intent_token for e in log.root if e.transaction}) == 3


def test_intent_model_training_seals_test_and_routes_unsupported_sessions(
    client, tmp_path, monkeypatch
):
    import json

    from backend.predictor import ModelBundle
    from dataset.freeze import freeze, load_partition
    from dataset.records import RecordWriter, digest
    from generators.collect import save_observed
    from generators.simulate import generate
    from training.train import train

    class Adapter:
        def call(self, path, body=None):
            r = client.get("/v1" + path) if body is None else client.post("/v1" + path, json=body)
            r.raise_for_status()
            return r.json()

        def start(self, mode):
            return self.call("/sessions", {"mode": mode, "setup": "observed"})

        def observe(self, sid, page, kind):
            return self.call(f"/sessions/{sid}/events", {"event_type": kind, "page": page})

    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter()
    observed = tmp_path / "observed"
    with RecordWriter(observed) as writer:
        for i in range(48):
            task = prepare(adapter, "script", 819, i, i % 2 == 1, i % 4 >= 2)
            audit = {}
            run_session(adapter, task, "script", None, None, 0, audit)
            save_observed(writer, adapter, task, "scripted_bot", "integration-test", audit)
    generate(tmp_path / "sim", seed=819, families=12, per_family=30)
    release = tmp_path / "release"
    freeze([observed, tmp_path / "sim"], release)
    labels = release / "test" / "labels.jsonl"
    sealed = labels.with_suffix(".sealed")
    labels.rename(sealed)
    try:
        bundle = train(release, tmp_path / "model")
    finally:
        sealed.rename(labels)
    assert bundle["risk_training_scope"] == "observed_task_intent"
    assert (
        bundle["risk_partition_counts"]["train"]
        < json.loads((tmp_path / "model" / "selection.json").read_text())["partition_counts"][
            "train"
        ]
    )
    assert "task_intent_matched" in bundle["risk"]["features"]
    assert "task_intent_matched" not in bundle["risk_fallback"]["features"]
    predictor = ModelBundle(bundle)
    rows = load_partition(release, "test")
    for row in rows:
        log = EventLog.model_validate(row["events"])
        from backend.security import Keyring

        keys = Keyring.from_public_keys(row["public_keys"])
        context = context_from_json(row["authority"])
        _, p = predictor.predict(log, keyring=keys, context=context)
        if row["metadata"]["provenance"] == "observed_script":
            assert (p > 0.5) == row["labels"]["fraud_or_compromise"]
            trailing = log.root[-1].model_copy(
                update={
                    "event_id": "trailing-page",
                    "event_type": "page_view",
                    "transaction": None,
                    "server_sequence": log.root[-1].server_sequence + 1,
                    "timestamp_ms": log.root[-1].timestamp_ms + 1,
                }
            )
            assert (
                predictor.predict(EventLog(log.root + [trailing]), keyring=keys, context=context)[1]
                == p
            )
            # A demo principal who supplies the same verified task contract uses the same model.
            assert (
                predictor.predict(
                    log, keyring=keys, context=replace(context, intent_required=False)
                )[1]
                == p
            )
        else:
            # Inference is tested directly, without weakening the strict bundle feature check.
            import math

            from backend.predictor import predict_model, sigmoid
            from dataset.features import extract

            raw = predict_model(bundle["risk_fallback"], extract(log))["1"]
            raw = min(max(raw, 1e-9), 1 - 1e-9)
            cal = bundle["risk_fallback"]["calibration"]
            assert p == pytest.approx(
                sigmoid(cal["slope"] * math.log(raw / (1 - raw)) + cal["intercept"])
            )
    bad = {**bundle, "risk_fallback": {**bundle["risk_fallback"], "features": ["untrusted"]}}
    bad["bundle_hash"] = digest({k: v for k, v in bad.items() if k != "bundle_hash"})
    with pytest.raises(ValueError, match="fallback"):
        ModelBundle(bad)
