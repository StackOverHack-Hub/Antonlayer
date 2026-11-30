"""Compare paired fictional two-action and one-action principal confirmation flows."""

import argparse
import json
from pathlib import Path

from dataset.records import canonical
from scripts.smoke import call


def check(base):
    rows = []
    for name in ["human", "legitimate-agent", "malicious-agent"]:
        for flow in ["legacy", "combined"]:
            status, state = call(base, f"/v1/demo/{name}", {})
            assert status == 200
            tx = state["payments"][0]["transaction"]
            path = f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}"
            status, d = call(base, path + "/score", {})
            assert status == 200
            body = {"decision_id": d["decision_id"], "idempotency_key": tx["idempotency_key"]}
            request_actions = 1
            if name != "malicious-agent":
                before, _ = call(base, path + "/execute", body)
                if d["action"] == "step_up":
                    assert before == 409
                if flow == "legacy" and d["action"] == "step_up":
                    status, a = call(
                        base, path + "/approve-step-up", {"decision_id": d["decision_id"]}
                    )
                    assert status == 200 and a["approved"]
                    request_actions += 1
            if flow == "combined":
                endpoint = "/confirm"
                body["confirm_reviewed_payment"] = True
            else:
                endpoint = "/execute"
            status, r = call(base, path + endpoint, body)
            assert status == (409 if name == "malicious-agent" else 200), (name, flow, status, r)
            if status == 200:
                repeated_status, repeated = call(base, path + endpoint, body)
                assert repeated_status == 200 and repeated == r
            _, after = call(base, f"/v1/sessions/{state['session_id']}")
            assert after["balance_minor"] == state["balance_minor"] - (
                0 if name == "malicious-agent" else tx["amount_minor"]
            )
            approvals = sum(e.get("page") == "payment_step_up_approval" for e in after["events"])
            assert approvals == (1 if d["action"] == "step_up" and status == 200 else 0)
            rows.append(
                {
                    "scenario": name,
                    "flow": flow,
                    "action": d["action"],
                    "explicit_principal_actions": request_actions,
                    "executed": status == 200,
                    "approval_events": approvals,
                    "passed": True,
                }
            )
    return {
        "status": "passed",
        "scope": "Paired live mock-bank fixtures, not research samples or real transfers",
        "results": rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:8003")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError("Preserve workflow evidence")
    result = check(a.base_url)
    a.out.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
