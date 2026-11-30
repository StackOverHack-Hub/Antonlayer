"""One explicit principal confirmation preserves the existing execution checks."""

from pathlib import Path

import pytest

from backend.predictor import ModelBundle


def proposal(client, bank, amount=245000):
    bank.predictor = ModelBundle.load(
        Path("artifacts/authenticated-context-20261129-v13/model.bundle.json")
    )
    sid = client.post("/v1/sessions", json={"mode": "human", "setup": "observed"}).json()[
        "session_id"
    ]
    tx = client.post(
        f"/v1/sessions/{sid}/payments", json={"payee_id": "aster-utilities", "amount_minor": amount}
    ).json()
    base = f"/v1/sessions/{sid}/payments/{tx['transaction_id']}"
    d = client.post(base + "/score", json={}).json()
    assert d["action"] == "step_up"
    return (
        sid,
        base,
        {
            "decision_id": d["decision_id"],
            "idempotency_key": tx["idempotency_key"],
            "confirm_reviewed_payment": True,
        },
    )


def test_confirmation_is_one_atomic_payment_action(client, bank):
    sid, base, body = proposal(client, bank)
    old = {k: v for k, v in body.items() if k != "confirm_reviewed_payment"}
    assert client.post(base + "/execute", json=old).status_code == 409
    before = client.get(f"/v1/sessions/{sid}").json()
    response = client.post(base + "/confirm", json=body)
    assert response.status_code == 200, response.text
    assert client.post(base + "/confirm", json=body).json() == response.json()
    after = client.get(f"/v1/sessions/{sid}").json()
    assert after["balance_minor"] == before["balance_minor"] - 245000
    assert sum(e.get("page") == "payment_step_up_approval" for e in after["events"]) == 1


@pytest.mark.parametrize("value", [False, None, 1, "yes"])
def test_confirmation_requires_explicit_true(client, bank, value):
    sid, base, body = proposal(client, bank)
    body["confirm_reviewed_payment"] = value
    assert client.post(base + "/confirm", json=body).status_code == 422
    assert not any(
        e.get("page") == "payment_step_up_approval"
        for e in client.get(f"/v1/sessions/{sid}").json()["events"]
    )


def test_confirmation_keeps_stale_decision_and_digest_checks(client, bank):
    sid, base, body = proposal(client, bank)
    with bank.connection(write=True) as db:
        db.execute("UPDATE sessions SET version=version+1 WHERE id=?", (sid,))
    r = client.post(base + "/confirm", json=body)
    assert r.status_code == 409, r.text
    assert not any(
        e.get("page") == "payment_step_up_approval"
        for e in client.get(f"/v1/sessions/{sid}").json()["events"]
    )


def test_confirmation_cannot_override_blocked_authority(client, bank):
    bank.predictor = ModelBundle.load(
        Path("artifacts/authenticated-context-20261129-v13/model.bundle.json")
    )
    state = client.post("/v1/demo/malicious-agent", json={}).json()
    payment = state["payments"][0]
    tx = payment["transaction"]
    d = payment["decision"]
    r = client.post(
        f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/confirm",
        json={
            "decision_id": d["decision_id"],
            "idempotency_key": tx["idempotency_key"],
            "confirm_reviewed_payment": True,
        },
    )
    assert r.status_code == 409, r.text
    after = client.get(f"/v1/sessions/{state['session_id']}").json()
    assert after["balance_minor"] == state["balance_minor"]
    assert not any(e.get("page") == "payment_step_up_approval" for e in after["events"])


def test_failed_execution_does_not_commit_approval(client, bank):
    sid, base, body = proposal(client, bank)
    with bank.connection(write=True) as db:
        db.execute("UPDATE sessions SET balance_minor=1 WHERE id=?", (sid,))
    assert client.post(base + "/confirm", json=body).status_code == 409
    with bank.connection() as db:
        assert (
            db.execute(
                "SELECT approved_digest FROM payments WHERE session_id=?", (sid,)
            ).fetchone()["approved_digest"]
            is None
        )
