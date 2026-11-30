"""Paired live approval/rescore fixtures with identical active model weights."""

import argparse
import json
from pathlib import Path

from dataset.records import canonical
from scripts.smoke import call


def check(old_base, new_base):
    result = []
    versions = []
    for label, base in [("previous", old_base), ("retained", new_base)]:
        status, health = call(base, "/v1/health")
        assert status == 200
        versions.append(health["model_version"])
        for scenario in ["human", "legitimate-agent", "malicious-agent"]:
            status, state = call(base, f"/v1/demo/{scenario}", {})
            assert status == 200
            tx = state["payments"][0]["transaction"]
            path = f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}"
            _, original = call(base, path + "/score", {})
            if scenario == "malicious-agent":
                status, _ = call(
                    base, path + "/approve-step-up", {"decision_id": original["decision_id"]}
                )
                assert status == 409
            else:
                assert original["action"] == "step_up"
                status, _ = call(
                    base, path + "/approve-step-up", {"decision_id": original["decision_id"]}
                )
                assert status == 200
            _, rescored = call(base, path + "/score", {})
            body = {
                "decision_id": rescored["decision_id"],
                "idempotency_key": tx["idempotency_key"],
            }
            status, receipt = call(base, path + "/execute", body)
            first_status = status
            if scenario == "malicious-agent":
                assert status == 409
            elif label == "previous":
                assert status == 409
                assert (
                    call(base, path + "/approve-step-up", {"decision_id": rescored["decision_id"]})[
                        0
                    ]
                    == 200
                )
                status, receipt = call(base, path + "/execute", body)
                assert status == 200
            else:
                assert status == 200, receipt
                assert rescored["expires_at_ms"] == original["expires_at_ms"]
            if status == 200:
                assert call(base, path + "/execute", body)[1] == receipt
            _, after = call(base, f"/v1/sessions/{state['session_id']}")
            assert after["balance_minor"] == state["balance_minor"] - (
                tx["amount_minor"] if status == 200 else 0
            )
            approvals = sum(e.get("page") == "payment_step_up_approval" for e in after["events"])
            expected = 0 if scenario == "malicious-agent" else 2 if label == "previous" else 1
            assert approvals == expected
            result.append(
                dict(
                    flow=label,
                    scenario=scenario,
                    model_version=health["model_version"],
                    first_execute_status=first_status,
                    approval_events=approvals,
                    action=rescored["action"],
                    original_expiry_preserved=rescored["expires_at_ms"]
                    == original["expires_at_ms"],
                    passed=True,
                )
            )
    assert len(set(versions)) == 1
    return dict(
        status="passed",
        scope="Live fictional workflow fixtures, not research samples. Same active model weights; initial review policy unchanged.",
        results=result,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--old-base-url", default="http://127.0.0.1:8002")
    p.add_argument("--new-base-url", default="http://127.0.0.1:8004")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    assert not a.out.exists()
    result = check(a.old_base_url, a.new_base_url)
    a.out.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
