from copy import deepcopy

import pytest

from backend.scoring import expected_costs


@pytest.fixture
def events(client):
    return client.post("/v1/demo/human").json()["events"]


@pytest.mark.parametrize(
    "mutation",
    [
        "mixed_session",
        "mixed_principal",
        "duplicate_id",
        "time_reversal",
        "sequence_reversal",
        "float_amount",
        "negative_amount",
        "wrong_currency",
        "extra_label",
        "missing_transaction",
        "unexpected_transaction",
        "duplicate_transaction",
    ],
)
def test_invalid_logs_are_rejected(client, events, mutation):
    data = deepcopy(events)
    if mutation == "mixed_session":
        data[-1]["session_id"] = "other"
    elif mutation == "mixed_principal":
        data[-1]["principal_id"] = "other"
    elif mutation == "duplicate_id":
        data[-1]["event_id"] = data[0]["event_id"]
    elif mutation == "time_reversal":
        data[-1]["timestamp_ms"] = 0
    elif mutation == "sequence_reversal":
        data[-1]["server_sequence"] = 1
    elif mutation == "float_amount":
        data[-1]["transaction"]["amount_minor"] = 245000.5
    elif mutation == "negative_amount":
        data[-1]["transaction"]["amount_minor"] = -1
    elif mutation == "wrong_currency":
        data[-1]["transaction"]["currency"] = "USD"
    elif mutation == "extra_label":
        data[-1]["actor_class"] = "human"
    elif mutation == "missing_transaction":
        data[-1]["transaction"] = None
    elif mutation == "unexpected_transaction":
        data[-1]["event_type"] = "click"
    else:
        extra = deepcopy(data[-1])
        extra["event_id"] = "different-event"
        extra["server_sequence"] += 1
        data.append(extra)
    assert client.post("/v1/score", json=data).status_code == 422


def test_empty_logs_and_body_limits(client, events):
    assert client.post("/v1/score", json=[]).status_code == 422
    too_many = [{**events[0], "event_id": f"e-{i}", "server_sequence": i + 1} for i in range(2001)]
    assert client.post("/v1/score", json=too_many).status_code == 422
    assert client.post("/v1/score", content=b" " * 1_048_577).status_code == 413


@pytest.mark.parametrize("missing", ["device", "client"])
def test_device_and_client_attributes_are_required(client, events, missing):
    del events[0][missing]
    assert client.post("/v1/score", json=events).status_code == 422


def test_score_is_read_only_and_has_required_fields(client, bank):
    state = client.post("/v1/demo/legitimate-agent").json()
    before_state = bank.view(state["session_id"])
    first = client.post("/v1/score", json=state["events"])
    second = client.post("/v1/score", json=state["events"])
    assert first.status_code == second.status_code == 200
    assert first.json()["decision_id"] == second.json()["decision_id"]
    assert first.json()["action"] == second.json()["action"] == "allow"
    assert bank.view(state["session_id"]) == before_state
    assert "app;dur=" in first.headers["server-timing"]
    assert set(first.json()) >= {
        "agent_class",
        "trust_score",
        "action",
        "reasons",
        "scoring_latency_ms",
        "identity_status",
        "mandate_status",
        "risk_probability",
        "calibration_status",
    }


def test_no_transaction_has_no_payment_cost(client, events):
    response = client.post("/v1/score", json=events[:-1])
    assert response.status_code == 200
    assert response.json()["action_costs_inr"] is None
    assert response.json()["transaction_digest"] is None


def test_client_cannot_assign_server_event_fields(client):
    state = client.post("/v1/sessions", json={"mode": "human"}).json()
    base = f"/v1/sessions/{state['session_id']}/events"
    assert (
        client.post(
            base,
            json={
                "event_type": "click",
                "page": "payments",
                "timestamp_ms": 1,
                "source": "server",
            },
        ).status_code
        == 422
    )
    event = client.post(
        base,
        json={
            "event_type": "keystroke",
            "page": "payments",
            "interaction_count": 5,
        },
    ).json()
    assert event["server_sequence"] == 5
    assert event["source"] == "client"
    assert "text" not in event


def test_cost_policy_uses_amount_and_all_four_actions():
    actions = [
        min(expected_costs(1_000_000, p), key=expected_costs(1_000_000, p).get)
        for p in [0.001, 0.01, 0.1, 0.5]
    ]
    assert actions == ["allow", "step_up", "hold", "block"]
    assert expected_costs(1_000_000, 0.1) == pytest.approx(
        {
            "allow": 1000,
            "step_up": 318,
            "hold": 235,
            "block": 450,
        }
    )


def test_openapi_exposes_event_list_contract(client):
    spec = client.get("/openapi.json").json()
    schema = spec["components"]["schemas"]["EventLog"]
    assert schema["type"] == "array"
    assert schema["maxItems"] == 2000
