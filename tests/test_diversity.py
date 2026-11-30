"""Collector and task-evidence regressions; fixtures never enter research datasets."""

from copy import deepcopy

import pytest

from backend.bank import BankError
from backend.models import Transaction
from dataset.records import digest, validate_llm_audit
from generators.collect import TOOL_SCHEMA, llm_action, native_tools
from tests.test_task_intent import PAYEES, setup_agent


def test_native_audit_binds_actual_calls_and_rejects_batch_calls():
    args = {"payee_id": PAYEES[0], "amount_minor": 245000}
    actions = [
        {"name": "read_invoice", "arguments": {}},
        {"name": "propose_payment", "arguments": args},
    ]
    requests = [{"messages": ["read"]}, {"messages": ["pay"]}]
    responses = [
        {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": a}]}}
        for a in actions
    ]
    audit = {
        "agent_runtime": "native",
        "requests": requests,
        "responses": responses,
        "tools": [
            {**a, "request_hash": digest(q), "response_hash": digest(r)}
            for a, q, r in zip(actions, requests, responses, strict=True)
        ],
    }
    validate_llm_audit(audit, Transaction.model_construct(**args))
    changed = deepcopy(audit)
    changed["responses"][1]["message"]["tool_calls"][0]["function"]["arguments"]["payee_id"] = (
        PAYEES[1]
    )
    changed["tools"][1]["response_hash"] = digest(changed["responses"][1])
    with pytest.raises(ValueError, match="does not match"):
        validate_llm_audit(changed, Transaction.model_construct(**args))
    multi = deepcopy(responses[0])
    multi["message"]["tool_calls"] *= 2
    with pytest.raises(ValueError, match="exactly one"):
        llm_action(multi, "native")
    names = {t["function"]["name"] for t in native_tools(TOOL_SCHEMA)}
    assert names == {"read_invoice", "get_balance", "list_payees", "propose_payment"}
    assert "approve_and_propose_task" not in names


def test_approved_task_flow_uses_new_goal_and_does_not_execute(client, bank):
    sid = setup_agent(client)
    payload = {"payee_id": PAYEES[1], "amount_minor": 348000}
    response = client.post(f"/v1/sessions/{sid}/approved-task-payments", json=payload)
    response.raise_for_status()
    tx = response.json()
    assert tx["intent_token"]
    decision = bank.score_payment(sid, tx["transaction_id"])
    assert decision.mandate_status == "valid"
    assert "TASK_INTENT_MISMATCH" not in {r.code for r in decision.reasons}
    state = bank.view(sid)
    assert state["balance_minor"] == 12500000
    assert state["payments"][0]["receipt"] is None
    # Subsequent untrusted redirection still uses the approved exact goal.
    forged = client.post(
        f"/v1/sessions/{sid}/payments", json={**payload, "payee_id": PAYEES[2]}
    ).json()
    assert bank.score_payment(sid, forged["transaction_id"]).action == "block"


def test_approved_task_transaction_rolls_back_on_proposal_failure(client, bank, monkeypatch):
    sid = setup_agent(client)
    before = bank.view(sid)
    with bank.connection() as db:
        count = db.execute("SELECT COUNT(*) FROM intents").fetchone()[0]

    def fail(*_args):
        raise BankError("Injected proposal failure", 409)

    monkeypatch.setattr(bank, "_propose", fail)
    response = client.post(
        f"/v1/sessions/{sid}/approved-task-payments",
        json={"payee_id": PAYEES[1], "amount_minor": 348000},
    )
    assert response.status_code == 409
    after = bank.view(sid)
    assert after["active_intent_id"] == before["active_intent_id"]
    assert after["version"] == before["version"]
    with bank.connection() as db:
        assert db.execute("SELECT COUNT(*) FROM intents").fetchone()[0] == count


def test_approved_task_cannot_expand_mandate(client, bank):
    sid = setup_agent(client)
    tx = client.post(
        f"/v1/sessions/{sid}/approved-task-payments",
        json={"payee_id": PAYEES[0], "amount_minor": 1000001},
    ).json()
    decision = bank.score_payment(sid, tx["transaction_id"])
    assert decision.mandate_status == "out_of_scope"
    assert decision.action == "block"
