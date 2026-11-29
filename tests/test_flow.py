from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.bank import BankError
from backend.models import EventLog, ExecuteRequest, MandateCreate, PaymentCreate, SessionCreate


@pytest.mark.parametrize(
    "scenario,actor,action,identity,mandate",
    [
        ("human", "human", "allow", "not_applicable", "not_applicable"),
        ("legitimate-agent", "llm_agent", "allow", "verified", "valid"),
        ("malicious-agent", "llm_agent", "block", "verified", "out_of_scope"),
    ],
)
def test_demo_pipeline(client, scenario, actor, action, identity, mandate):
    response = client.post(f"/v1/demo/{scenario}")
    assert response.status_code == 200
    state = response.json()
    payment = state["payments"][0]
    decision = payment["decision"]
    assert (decision["agent_class"], decision["action"]) == (actor, action)
    assert (decision["identity_status"], decision["mandate_status"]) == (identity, mandate)
    assert 0 <= decision["trust_score"] <= 100
    assert decision["reasons"]
    assert decision["scoring_latency_ms"] > 0
    assert decision["calibration_status"] == "uncalibrated_rules"
    assert sum(decision["agent_class_probabilities"].values()) == pytest.approx(1)
    tx = payment["transaction"]
    result = client.post(
        f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/execute",
        json={"decision_id": decision["decision_id"], "idempotency_key": tx["idempotency_key"]},
    )
    assert result.status_code == (409 if action == "block" else 200)
    balance = client.get(f"/v1/sessions/{state['session_id']}").json()["balance_minor"]
    assert balance == 12_500_000 - (tx["amount_minor"] if action == "allow" else 0)
    if action == "block":
        assert decision["trust_score"] == 0
        assert decision["reasons"][0]["code"] == "MANDATE_PAYEE_OUT_OF_SCOPE"


def test_manual_payment_step_up_and_idempotency(client):
    session = client.post("/v1/sessions", json={"mode": "human"}).json()
    base = f"/v1/sessions/{session['session_id']}"
    new_payee = client.post(
        f"{base}/payees",
        json={
            "name": "Fictional Studio",
            "merchant_category": "services",
        },
    ).json()["payee_id"]
    tx = client.post(
        f"{base}/payments",
        json={
            "payee_id": new_payee,
            "amount_minor": 300_000,
        },
    ).json()
    path = f"{base}/payments/{tx['transaction_id']}"
    decision = client.post(f"{path}/score").json()
    assert decision["action"] == "step_up"
    execution = {"decision_id": decision["decision_id"], "idempotency_key": tx["idempotency_key"]}
    assert client.post(f"{path}/execute", json=execution).status_code == 409
    assert (
        client.post(
            f"{path}/approve-step-up",
            json={
                "decision_id": decision["decision_id"],
            },
        ).status_code
        == 200
    )
    first = client.post(f"{path}/execute", json=execution)
    second = client.post(f"{path}/execute", json=execution)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert client.get(base).json()["balance_minor"] == 12_200_000
    assert (
        client.post(
            f"{path}/execute",
            json={
                **execution,
                "idempotency_key": "changed-key",
            },
        ).status_code
        == 409
    )


def test_revocation_invalidates_saved_decision(client):
    state = client.post("/v1/demo/legitimate-agent").json()
    base = f"/v1/sessions/{state['session_id']}"
    payment = state["payments"][0]
    tx = payment["transaction"]
    assert client.post(f"{base}/mandates/{state['mandates'][0]['id']}/revoke").status_code == 200
    path = f"{base}/payments/{tx['transaction_id']}"
    assert (
        client.post(
            f"{path}/execute",
            json={
                "decision_id": payment["decision"]["decision_id"],
                "idempotency_key": tx["idempotency_key"],
            },
        ).status_code
        == 409
    )
    new_decision = client.post(f"{path}/score").json()
    assert new_decision["action"] == "block"
    assert new_decision["mandate_status"] == "revoked"
    assert (
        client.post(
            f"{path}/approve-step-up",
            json={
                "decision_id": new_decision["decision_id"],
            },
        ).status_code
        == 409
    )


def test_missing_authority_cannot_be_bypassed_by_step_up(client):
    state = client.post("/v1/sessions", json={"mode": "agent"}).json()
    base = f"/v1/sessions/{state['session_id']}"
    tx = client.post(
        f"{base}/payments",
        json={
            "amount_minor": 100_000,
            "payee_id": "aster-utilities",
        },
    ).json()
    path = f"{base}/payments/{tx['transaction_id']}"
    decision = client.post(f"{path}/score").json()
    assert decision["action"] == "step_up"
    assert (
        client.post(
            f"{path}/approve-step-up",
            json={
                "decision_id": decision["decision_id"],
            },
        ).status_code
        == 409
    )


def test_execution_requires_the_matching_saved_decision(client):
    state = client.post("/v1/demo/human").json()
    tx = state["payments"][0]["transaction"]
    path = f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/execute"
    assert (
        client.post(
            path,
            json={
                "decision_id": "invented-decision",
                "idempotency_key": tx["idempotency_key"],
            },
        ).status_code
        == 409
    )


def test_hold_does_not_permit_approval_or_execution(client):
    state = client.post("/v1/sessions", json={"mode": "human"}).json()
    base = f"/v1/sessions/{state['session_id']}"
    tx = client.post(
        f"{base}/payments",
        json={
            "payee_id": "aster-utilities",
            "amount_minor": 2_500_000,
        },
    ).json()
    path = f"{base}/payments/{tx['transaction_id']}"
    decision = client.post(f"{path}/score").json()
    assert decision["action"] == "hold"
    assert (
        client.post(
            f"{path}/approve-step-up",
            json={
                "decision_id": decision["decision_id"],
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{path}/execute",
            json={
                "decision_id": decision["decision_id"],
                "idempotency_key": tx["idempotency_key"],
            },
        ).status_code
        == 409
    )
    assert client.get(base).json()["balance_minor"] == state["balance_minor"]


def test_payee_name_is_validated_after_trimming(client):
    sid = client.post("/v1/sessions", json={"mode": "human"}).json()["session_id"]
    assert client.post(f"/v1/sessions/{sid}/payees", json={"name": "   "}).status_code == 422


def test_atomic_execution_does_not_overspend_shared_mandate(bank):
    state = bank.create_session(SessionCreate(mode="agent"))
    sid = state["session_id"]
    bank.issue_mandate(
        sid,
        MandateCreate(
            payee_ids=["aster-utilities"],
            max_amount_minor=100_000,
            budget_minor=150_000,
            max_transactions=5,
            valid_for_seconds=600,
        ),
    )
    payments = [
        bank.propose(
            sid,
            PaymentCreate(
                amount_minor=100_000,
                payee_id="aster-utilities",
            ),
        )
        for _ in range(2)
    ]
    decisions = [bank.score_payment(sid, tx.transaction_id) for tx in payments]

    def execute(index):
        tx, decision = payments[index], decisions[index]
        try:
            bank.execute(
                sid,
                tx.transaction_id,
                ExecuteRequest(
                    decision_id=decision.decision_id,
                    idempotency_key=tx.idempotency_key,
                ),
            )
            return True
        except BankError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(execute, [0, 1]))
    assert sum(outcomes) == 1
    loser = outcomes.index(False)
    decision = bank.score_payment(sid, payments[loser].transaction_id)
    assert decision.action == "block"
    assert decision.reasons[0].code == "MANDATE_BUDGET_EXCEEDED"
    assert bank.view(sid)["balance_minor"] == 12_400_000


def test_frequency_limit_is_enforced(bank):
    sid = bank.create_session(SessionCreate(mode="agent"))["session_id"]
    bank.issue_mandate(
        sid,
        MandateCreate(
            payee_ids=["aster-utilities"],
            max_amount_minor=500_000,
            budget_minor=1_000_000,
            max_transactions=1,
            valid_for_seconds=600,
        ),
    )
    first = bank.propose(sid, PaymentCreate(amount_minor=100_000, payee_id="aster-utilities"))
    decision = bank.score_payment(sid, first.transaction_id)
    bank.execute(
        sid,
        first.transaction_id,
        ExecuteRequest(
            decision_id=decision.decision_id,
            idempotency_key=first.idempotency_key,
        ),
    )
    second = bank.propose(sid, PaymentCreate(amount_minor=100_000, payee_id="aster-utilities"))
    assert (
        bank.score_payment(sid, second.transaction_id).reasons[0].code
        == "MANDATE_FREQUENCY_EXCEEDED"
    )


def test_state_survives_application_restart(client, tmp_path):
    from backend.main import create_app

    state = client.post("/v1/demo/human").json()
    restarted = create_app(tmp_path).state.bank
    assert restarted.view(state["session_id"])["events"] == state["events"]
    assert restarted.score_log(EventLog(state["events"])).action == "allow"
