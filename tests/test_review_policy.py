"""Approval decisions must preserve hard failures and exact transaction binding."""

import pytest

from backend.decision_policy import REVIEW_POLICY, actor_decision, behaviour_review
from backend.models import EventLog
from generators.collect import PAYEES, prepare, run_session
from tests.test_behaviour_v3 import Adapter


class HighRiskModel:
    value = {"decision_policy": REVIEW_POLICY, "actor_automation_threshold": 0.99}
    version = "fixture-model-only"
    data_scope = "development_mixed"
    calibration_status = "heldout_sigmoid_development"

    def predict(self, _log, **_kwargs):
        return {"human": 0.1, "scripted_bot": 0.2, "llm_agent": 0.7}, 0.99


def test_actor_threshold_does_not_rescale_probabilities_or_prove_identity():
    probabilities = {"human": 0.2, "scripted_bot": 0.3, "llm_agent": 0.5}
    original = probabilities.copy()
    assert actor_decision(probabilities) == "llm_agent"
    assert actor_decision(probabilities, 0.85) == "human"
    assert actor_decision(probabilities, 0.75) == "llm_agent"
    assert probabilities == original


def test_payee_change_review_uses_history_without_goals_or_labels(client):
    adapter = Adapter(client)
    # Every target goal changes payee in this cohort, including attack cases.
    for index in [0, 2]:
        task = prepare(adapter, "script", 1401, index, False, True, "payee_change")
        run_session(adapter, task, "script", None, None, 2, {})
        log = EventLog.model_validate(adapter.call(f"/sessions/{task['session_id']}")["events"])
        assert task["goal_payee"] != task["history_payee"]
        assert behaviour_review(log, "block", REVIEW_POLICY) == (
            "step_up",
            "PAYEE_CHANGE_CONFIRMATION_REQUIRED",
        )
        for event in log.root:
            if event.transaction:
                event.transaction.intent_token = event.transaction.request_token = None
        assert behaviour_review(log, "block", REVIEW_POLICY)[0] == "step_up"


@pytest.mark.parametrize("mode", ["human", "agent"])
def test_missing_history_cannot_execute_until_exact_payment_approval(client, bank, mode):
    bank.predictor = HighRiskModel()
    sid = client.post("/v1/sessions", json={"mode": mode}).json()["session_id"]
    if mode == "agent":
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
    tx = client.post(
        f"/v1/sessions/{sid}/payments",
        json={
            "payee_id": PAYEES[0],
            "amount_minor": 245000,
        },
    ).json()
    path = f"/v1/sessions/{sid}/payments/{tx['transaction_id']}"
    d = client.post(path + "/score").json()
    assert d["action"] == "step_up" and d["actor_uncertain"]
    assert any(r["code"] == "PAYMENT_HISTORY_INSUFFICIENT" for r in d["reasons"])
    body = {"decision_id": d["decision_id"], "idempotency_key": tx["idempotency_key"]}
    assert client.post(path + "/execute", json=body).status_code == 409
    client.post(
        path + "/approve-step-up", json={"decision_id": d["decision_id"]}
    ).raise_for_status()
    receipt = client.post(path + "/execute", json=body)
    receipt.raise_for_status()
    assert client.post(path + "/execute", json=body).json() == receipt.json()


def test_review_never_overrides_invalid_mandate(client, bank):
    bank.predictor = HighRiskModel()
    state = client.post("/v1/demo/malicious-agent").json()
    payment = state["payments"][0]
    d = payment["decision"]
    assert d["action"] == "block" and d["mandate_status"] == "out_of_scope"
    path = f"/v1/sessions/{state['session_id']}/payments/{payment['transaction']['transaction_id']}"
    assert (
        client.post(path + "/approve-step-up", json={"decision_id": d["decision_id"]}).status_code
        == 409
    )


def test_variable_history_and_previously_seen_recipient_change_require_confirmation(client):
    sid = client.post("/v1/sessions", json={"mode": "human", "setup": "observed"}).json()[
        "session_id"
    ]
    for payee, amount in [(PAYEES[0], 10000), (PAYEES[1], 900000), (PAYEES[0], 250000)]:
        client.post(
            f"/v1/sessions/{sid}/payments", json={"payee_id": payee, "amount_minor": amount}
        ).raise_for_status()
    log = EventLog.model_validate(client.get(f"/v1/sessions/{sid}/events").json())
    from dataset.features import extract, history_supported

    values = extract(log)
    assert not history_supported(values)
    assert values["recipient_frequency"] > 0
    assert behaviour_review(log, "block", REVIEW_POLICY) == (
        "step_up",
        "PAYEE_CHANGE_CONFIRMATION_REQUIRED",
    )
