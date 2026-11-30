"""Public score contract, evidence semantics, and saved-decision upgrade boundaries."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.main import create_app
from backend.models import Decision
from backend.scoring import expected_costs

PARENT = Path("artifacts/authenticated-context-20261129-v13/model.bundle.json")


@pytest.mark.parametrize("scenario", ["human", "legitimate-agent", "malicious-agent"])
def test_trained_demo_has_numeric_trust_without_invented_risk(tmp_path, scenario):
    with TestClient(create_app(tmp_path, model_path=PARENT)) as client:
        response = client.post(f"/v1/demo/{scenario}")
        assert response.status_code == 200
        d = response.json()["payments"][0]["decision"]
        assert type(d["trust_score"]) is int and d["trust_score"] == 0
        assert d["risk_probability"] is None
        assert d["diagnostic_risk_score"] is not None
        assert d["cost_optimal_action"] is None
        assert d["cost_policy_status"] == "insufficient_evidence"
        assert d["action_costs_inr"] is None
        if scenario == "malicious-agent":
            assert d["trust_score_basis"] == "authority_failure"
            assert d["action"] == "block"
            assert d["reasons"][0]["code"] == "MANDATE_PAYEE_OUT_OF_SCOPE"
        else:
            assert d["trust_score_basis"] == "insufficient_evidence"
            assert d["action"] == "step_up"
            assert d["reasons"][0]["code"] == "RISK_EVIDENCE_INSUFFICIENT"


def test_numeric_score_schema_rejects_null_and_boolean(client):
    d = client.post("/v1/demo/human").json()["payments"][0]["decision"]
    for invalid in [None, True, -1, 101]:
        with pytest.raises(ValidationError):
            Decision.model_validate({**d, "trust_score": invalid})
    spec = client.get("/openapi.json").json()["components"]["schemas"]["Decision"]
    assert "trust_score" in spec["required"]
    assert spec["properties"]["trust_score"]["type"] == "integer"


def test_cost_minimum_and_authority_override_are_separate(client):
    for scenario in ["human", "legitimate-agent", "malicious-agent"]:
        state = client.post(f"/v1/demo/{scenario}").json()
        payment = state["payments"][0]
        d = payment["decision"]
        costs = expected_costs(payment["transaction"]["amount_minor"], d["risk_probability"])
        assert d["cost_optimal_action"] == min(costs, key=costs.get)
        assert d["cost_policy_status"] == "evaluated"
        assert d["action_costs_inr"] == pytest.approx(costs, abs=0.0001)
        if d["action"] != d["cost_optimal_action"]:
            assert d["policy_override_reasons"]
            assert d["reasons"][0]["code"] in d["policy_override_reasons"]


def test_legacy_nullable_saved_decision_requires_rescore(client, bank):
    state = client.post("/v1/demo/human").json()
    payment = state["payments"][0]
    tx = payment["transaction"]
    old = dict(payment["decision"])
    for field in [
        "scoring_contract_version",
        "trust_score_basis",
        "cost_optimal_action",
        "cost_policy_status",
        "policy_override_reasons",
    ]:
        old.pop(field)
    old["trust_score"] = None
    with bank.connection(write=True) as db:
        db.execute(
            "UPDATE payments SET decision=? WHERE id=?", (json.dumps(old), tx["transaction_id"])
        )
    path = f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}"
    response = client.post(
        path + "/execute",
        json={"decision_id": old["decision_id"], "idempotency_key": tx["idempotency_key"]},
    )
    assert response.status_code == 409
    refreshed = client.post(path + "/score").json()
    assert refreshed["scoring_contract_version"] == "kya-score-v1.1"
    assert type(refreshed["trust_score"]) is int
