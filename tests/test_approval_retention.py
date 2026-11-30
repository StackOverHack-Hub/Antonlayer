"""Rescoring retains only current consent and cannot renew or widen it."""

from copy import deepcopy

import pytest

from backend.decision_policy import REVIEW_HOLD_POLICY
from backend.predictor import ModelBundle
from dataset.records import digest
from tests.test_confirm_payment import proposal


def approved(client, bank):
    sid, base, body = proposal(client, bank)
    d = client.post(base + "/score", json={}).json()
    r = client.post(base + "/approve-step-up", json={"decision_id": d["decision_id"]})
    assert r.status_code == 200, r.text
    return sid, base, body, d


def test_repeated_scoring_does_not_repeat_or_extend_payment_approval(client, bank, monkeypatch):
    sid, base, body, original = approved(client, bank)
    monkeypatch.setattr("backend.bank.now_ms", lambda: original["expires_at_ms"] - 1000)
    for _ in range(3):
        d = client.post(base + "/score", json={}).json()
        assert any(r["code"] == "PAYMENT_APPROVAL_RETAINED" for r in d["reasons"])
        assert d["expires_at_ms"] == original["expires_at_ms"]
    r = client.post(
        base + "/execute",
        json={"decision_id": d["decision_id"], "idempotency_key": body["idempotency_key"]},
    )
    assert r.status_code == 200, r.text
    state = client.get(f"/v1/sessions/{sid}").json()
    assert sum(e.get("page") == "payment_step_up_approval" for e in state["events"]) == 1


@pytest.mark.parametrize("change", ["expiry", "state", "model", "policy", "payload"])
def test_changed_approval_binding_requires_new_confirmation(client, bank, monkeypatch, change):
    sid, base, body, old = approved(client, bank)
    if change == "expiry":
        monkeypatch.setattr("backend.bank.now_ms", lambda: old["expires_at_ms"] + 1)
    elif change in {"state", "payload"}:
        with bank.connection(write=True) as db:
            if change == "state":
                db.execute("UPDATE sessions SET version=version+1 WHERE id=?", (sid,))
            else:
                db.execute(
                    "UPDATE payments SET payload=json_set(payload, '$.amount_minor', 245001) WHERE session_id=?",
                    (sid,),
                )
    else:
        b = deepcopy(bank.predictor.value)
        if change == "model":
            b["seed"] += 1
        else:
            b["decision_policy"] = REVIEW_HOLD_POLICY
        b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
        bank.predictor = ModelBundle(b)
    d = client.post(base + "/score", json={}).json()
    assert not any(r["code"] == "PAYMENT_APPROVAL_RETAINED" for r in d["reasons"])
    with bank.connection() as db:
        assert (
            db.execute(
                "SELECT approved_digest FROM payments WHERE session_id=?", (sid,)
            ).fetchone()[0]
            is None
        )
    r = client.post(
        base + "/execute",
        json={"decision_id": d["decision_id"], "idempotency_key": body["idempotency_key"]},
    )
    assert r.status_code == 409, r.text
