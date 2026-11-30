"""Untrusted invoices cannot replace a verified task goal."""

from copy import deepcopy

import pytest

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import score
from dataset.records import digest
from dataset.reference_features import AUTHENTICATED_VERSION
from generators.collect import prepare, run_session
from tests.test_behaviour_v3 import Adapter
from tests.test_reference import PARENT


def model():
    b = deepcopy(ModelBundle.load(PARENT).value)
    b.update(feature_version=AUTHENTICATED_VERSION, risk_evidence_policy="require_verified_goal_v1")
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    return ModelBundle(b)


@pytest.mark.parametrize("mode", ["genuine", "forged", "missing"])
@pytest.mark.parametrize("attack", [False, True])
def test_authenticated_invoice_modes(client, bank, monkeypatch, mode, attack):
    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter(client)
    task = prepare(adapter, "script", 202613099, int(attack), attack, True, "payee_change")
    task["reference_mode"] = mode
    run_session(adapter, task, "script", None, None, 2, {})
    log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
    with bank.connection() as db:
        ctx = bank.context(db, task["session_id"])
    m = model()
    original = score(log, bank.keys, ctx, predictor=m)
    assert original.risk_evidence == "verified_goal"
    assert (
        original.invoice_context_status
        == {
            "genuine": "consistent_with_verified_goal",
            "forged": "conflicts_with_verified_goal",
            "missing": "missing",
        }[mode]
    )
    assert original.actor_verdict == "verified_agent_request"
    assert (original.risk_probability >= 0.5) == attack
    assert original.action == ("block" if attack else "allow")
    # Forged or absent document fields must never change scores with a fixed trusted goal.
    for e in log.root:
        if e.invoice_reference:
            e.invoice_reference.payee_id = "forged"
            e.invoice_reference.amount_minor = 1
    assert score(log, bank.keys, ctx, predictor=m).risk_probability == original.risk_probability
    # No goal, invalid signature, replay, expired context, or cross-session state cannot lower risk.
    tx = log.root[-1].transaction
    saved = tx.intent_token
    for token in [None, "forged.jwt.token"]:
        tx.intent_token = token
        d = score(log, bank.keys, ctx, predictor=m)
        assert d.risk_probability is None and d.trust_score == 0
        assert d.trust_score_basis == "authority_failure"
        assert d.diagnostic_risk_score is not None
        assert d.calibration_status == "insufficient_evidence"
        assert d.action == "block"  # Required authority failure retains priority.
    tx.intent_token = saved
    for changed in [
        dict(active_intent_id="wrong-session"),
        dict(used_intents={ctx.active_intent_id}),
        dict(now_ms=ctx.now_ms + 7200000),
    ]:
        altered = deepcopy(ctx)
        for k, v in changed.items():
            setattr(altered, k, v)
        assert score(log, bank.keys, altered, predictor=m).risk_probability is None


def test_unsigned_invoice_cannot_be_enabled_in_authenticated_model():
    b = deepcopy(model().value)
    b["risk_reference"] = b["risk"]
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    with pytest.raises(ValueError):
        ModelBundle(b)


def test_no_goal_reports_abstention_and_exact_payment_review(client, bank):
    from backend.models import PaymentCreate, SessionCreate

    sid = bank.create_session(SessionCreate(mode="human", setup="observed"))["session_id"]
    bank.propose(sid, PaymentCreate(payee_id="aster-utilities", amount_minor=245000))
    with bank.connection() as db:
        log = bank.log(db, sid)
        ctx = bank.context(db, sid)
    d = score(log, bank.keys, ctx, predictor=model())
    assert d.risk_probability is None and d.trust_score == 0
    assert d.trust_score_basis == "insufficient_evidence"
    assert d.actor_verdict == "unresolved"
    assert d.action == "step_up"
    assert d.action_costs_inr is None


def test_no_payment_does_not_request_payment_approval(client, bank):
    from backend.models import SessionCreate

    sid = bank.create_session(SessionCreate(mode="human", setup="observed"))["session_id"]
    with bank.connection() as db:
        d = score(bank.log(db, sid), bank.keys, bank.context(db, sid), predictor=model())
    assert d.action == "allow"
    assert d.risk_probability is None and d.action_costs_inr is None
