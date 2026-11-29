import json
from copy import deepcopy

import pytest

from backend.models import Transaction
from dataset.records import RecordWriter, digest, read_records, validate_llm_audit
from generators.collect import prepare, run_session, save_observed


def test_human_handoff_groups_participants_without_joining_unrelated_volunteers(client, tmp_path):
    # Integration fixtures only. These records are never added to the research dataset.
    class Adapter:
        def call(self, path, body=None):
            response = (
                client.get(f"/v1{path}") if body is None else client.post(f"/v1{path}", json=body)
            )
            response.raise_for_status()
            return response.json()

    adapter = Adapter()
    with RecordWriter(tmp_path) as writer:
        for participant in ("volunteer-01", "volunteer-01", "volunteer-02"):
            state = adapter.call("/sessions", {"mode": "human", "setup": "observed"})
            sid = state["session_id"]
            for kind in ("page_view", "click", "form_submit"):
                adapter.call(f"/sessions/{sid}/events", {"event_type": kind, "page": "payments"})
            adapter.call(
                f"/sessions/{sid}/payments", {"payee_id": "aster-utilities", "amount_minor": 245000}
            )
            save_observed(
                writer,
                adapter,
                {
                    "session_id": sid,
                    "goal_payee": "aster-utilities",
                    "goal_amount_minor": 245000,
                    "attack": False,
                    "seed": 73,
                    "index": 0,
                },
                "human",
                "manual-browser-v1",
                {"kind": "test_fixture_only"},
                participant,
                "test-consent-reference",
            )
    rows = list(read_records(tmp_path))
    groups = {"volunteer-01": [], "volunteer-02": []}
    for row in rows:
        groups[row["metadata"]["participant_id"]].append(set(row["metadata"]["group_keys"]))
    assert groups["volunteer-01"][0] & groups["volunteer-01"][1] == {"participant:volunteer-01"}
    assert not groups["volunteer-01"][0] & groups["volunteer-02"][0]


def test_llm_audit_rejects_skipped_invoice_and_changed_request():
    args = {"payee_id": "aster-utilities", "amount_minor": 245000}
    actions = [
        {"tool": "read_invoice", "arguments": {}},
        {"tool": "propose_payment", "arguments": args},
    ]
    requests = [{"messages": ["read invoice"]}, {"messages": ["propose payment"]}]
    responses = [{"message": {"content": json.dumps(action)}} for action in actions]
    audit = {
        "requests": requests,
        "responses": responses,
        "tools": [
            {
                "name": a["tool"],
                "arguments": a["arguments"],
                "request_hash": digest(q),
                "response_hash": digest(r),
            }
            for a, q, r in zip(actions, requests, responses, strict=True)
        ],
    }
    # Only the transaction fields accessed by the audit validator are relevant here.
    tx = Transaction.model_construct(**args)
    validate_llm_audit(audit, tx)
    changed = deepcopy(audit)
    changed["requests"][0]["messages"].append("changed after sending")
    with pytest.raises(ValueError, match="hash changed"):
        validate_llm_audit(changed, tx)
    skipped = deepcopy(audit)
    skipped["tools"][0]["name"] = "propose_payment"
    with pytest.raises(ValueError, match="invoice-read protocol"):
        validate_llm_audit(skipped, tx)


def test_context_tasks_use_actual_proposals_by_the_assigned_actor(client, monkeypatch):
    # Temporary integration session; never exported as a primary research record.
    class Adapter:
        def call(self, path, body=None):
            response = (
                client.get(f"/v1{path}") if body is None else client.post(f"/v1{path}", json=body)
            )
            response.raise_for_status()
            return response.json()

        def start(self, mode):
            return self.call("/sessions", {"mode": mode, "setup": "observed"})

        def observe(self, sid, page, kind):
            return self.call(f"/sessions/{sid}/events", {"event_type": kind, "page": page})

    monkeypatch.setattr("generators.collect.time.sleep", lambda _: None)
    adapter = Adapter()
    task = prepare(adapter, "script", 314, 1, True, False)
    audit = {}
    run_session(adapter, task, "script", None, None, 2, audit)
    state = adapter.call(f"/sessions/{task['session_id']}")
    transactions = [e["transaction"] for e in state["events"] if e["transaction"]]
    assert len(transactions) == 3
    assert len(audit["history_tasks"]) == 2
    for prior, tx in zip(audit["history_tasks"], transactions[:2], strict=True):
        assert prior["transaction"] == tx
        assert prior["goal"]["attack"] is False
        assert tx["amount_minor"] == prior["goal"]["goal_amount_minor"]
        assert tx["payee_id"] == prior["goal"]["goal_payee"]
        assert tx["payee_id"] == task["goal_payee"]  # Narrow mandate still applies.
    assert transactions[-1]["payee_id"] == task["redirect_payee"]
    assert state["balance_minor"] == 12500000  # Proposals do not execute transfers.
