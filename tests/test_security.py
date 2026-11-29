import json

import jwt
import pytest

from backend.models import Transaction


def alter_transaction(state, bank, *, mandate_payload=None, resign=False):
    events = state["events"]
    tx = Transaction.model_validate(events[-1]["transaction"])
    if mandate_payload is not None:
        tx.mandate_token = jwt.encode(
            mandate_payload,
            bank.keys.issuer_key,
            algorithm="EdDSA",
            headers={"kid": "local-issuer", "typ": "antonlayer-mandate+jwt"},
        )
    else:
        tx.amount_minor += 1
    if resign:
        tx.request_token = bank.keys.sign_request(
            tx, state["session_id"], state["principal_id"], events[-1]["timestamp_ms"]
        )
    events[-1]["transaction"] = tx.model_dump(mode="json")
    return events


def test_request_signature_binds_the_payment(client, bank):
    state = client.post("/v1/demo/legitimate-agent").json()
    events = alter_transaction(state, bank)
    decision = client.post("/v1/score", json=events).json()
    assert decision["action"] == "block"
    assert decision["reasons"][0]["code"] == "REQUEST_BINDING_INVALID"


def test_invalid_signature_cannot_be_replaced_by_a_boolean(client):
    state = client.post("/v1/demo/legitimate-agent").json()
    tx = state["events"][-1]["transaction"]
    tx["request_token"] = "not.a.signature"
    result = client.post("/v1/score", json=state["events"]).json()
    assert result["action"] == "block"
    assert result["identity_status"] == "invalid"
    tx["signature_valid"] = True
    assert client.post("/v1/score", json=state["events"]).status_code == 422


@pytest.mark.parametrize(
    "condition,code",
    [
        ("expired", "MANDATE_EXPIRED"),
        ("extra_constraint", "MANDATE_CONSTRAINT_UNSUPPORTED"),
        ("wrong_principal", "MANDATE_BINDING_INVALID"),
    ],
)
def test_signed_mandate_constraints(client, bank, condition, code):
    state = client.post("/v1/demo/legitimate-agent").json()
    claims = state["mandates"][0]["claims"]
    if condition == "expired":
        claims.update(exp=claims["iat"] - 1, nbf=claims["iat"] - 100, iat=claims["iat"] - 100)
    elif condition == "extra_constraint":
        claims["unknown_required_limit"] = 10
    else:
        claims["sub"] = "another-principal"
    events = alter_transaction(state, bank, mandate_payload=claims, resign=True)
    decision = client.post("/v1/score", json=events).json()
    assert decision["action"] in {"hold", "block"}
    assert decision["trust_score"] == 0
    assert decision["reasons"][0]["code"] == code


def test_used_nonce_is_detected_without_consuming_new_nonces(client, bank):
    state = client.post("/v1/demo/legitimate-agent").json()
    payment = state["payments"][0]
    tx = payment["transaction"]
    client.post(
        f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/execute",
        json={
            "decision_id": payment["decision"]["decision_id"],
            "idempotency_key": tx["idempotency_key"],
        },
    ).raise_for_status()
    result = client.post("/v1/score", json=state["events"]).json()
    assert result["action"] == "block"
    assert result["reasons"][0]["code"] == "REQUEST_REPLAYED"


def test_scope_enforcement_ignores_statistical_low_risk(client):
    state = client.post("/v1/demo/malicious-agent").json()
    decision = state["payments"][0]["decision"]
    assert decision["identity_status"] == "verified"
    assert decision["risk_probability"] < 0.1
    assert decision["action"] == "block"


def test_decision_expiry_is_enforced(client, bank):
    state = client.post("/v1/demo/human").json()
    payment = state["payments"][0]
    tx = payment["transaction"]
    saved = payment["decision"]
    saved["expires_at_ms"] = 1
    with bank.connection(write=True) as db:
        db.execute(
            "UPDATE payments SET decision=? WHERE id=?", (json.dumps(saved), tx["transaction_id"])
        )
    result = client.post(
        f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/execute",
        json={
            "decision_id": saved["decision_id"],
            "idempotency_key": tx["idempotency_key"],
        },
    )
    assert result.status_code == 409


def test_issuer_signature_is_required_even_with_valid_agent_signature(client, bank):
    state = client.post("/v1/demo/legitimate-agent").json()
    events = state["events"]
    tx = Transaction.model_validate(events[-1]["transaction"])
    tx.mandate_token = jwt.encode(
        state["mandates"][0]["claims"],
        bank.keys.agent_key,
        algorithm="EdDSA",
        headers={"kid": "local-issuer", "typ": "antonlayer-mandate+jwt"},
    )
    tx.request_token = bank.keys.sign_request(
        tx,
        state["session_id"],
        state["principal_id"],
        events[-1]["timestamp_ms"],
    )
    events[-1]["transaction"] = tx.model_dump(mode="json")
    result = client.post("/v1/score", json=events).json()
    assert result["action"] == "block"
    assert result["reasons"][0]["code"] == "MANDATE_SIGNATURE_INVALID"
