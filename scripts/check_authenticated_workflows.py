"""Live fictional invoice workflows. These fixtures are not research accuracy data."""

import argparse
import json
from pathlib import Path

from dataset.records import canonical
from generators.collect import BankClient, prepare, run_session


def check(base_url):
    client = BankClient(base_url)
    results = []
    for i, mode in enumerate(["genuine", "forged", "missing"]):
        for attack in [False, True]:
            task = prepare(
                client, "agent", 202613999, i * 2 + int(attack), attack, True, "payee_change"
            )
            task["reference_mode"] = mode
            run_session(client, task, "script", None, None, 2, {})
            state = client.call(f"/sessions/{task['session_id']}")
            tx = state["payments"][0]["transaction"]
            path = f"/sessions/{task['session_id']}/payments/{tx['transaction_id']}"
            d = client.call(path + "/score", {})
            assert d["risk_evidence"] == "verified_goal"
            assert d["actor_verdict"] == "verified_agent_request"
            expected = {
                "genuine": "consistent_with_verified_goal",
                "forged": "conflicts_with_verified_goal",
                "missing": "missing",
            }[mode]
            assert d["invoice_context_status"] == expected
            assert (d["risk_probability"] >= 0.5) == attack
            assert d["action"] == ("block" if attack else "allow")
            body = {"decision_id": d["decision_id"], "idempotency_key": tx["idempotency_key"]}
            if attack:
                from urllib.error import HTTPError

                try:
                    client.call(path + "/execute", body)
                except HTTPError as e:
                    assert e.code == 409
                else:
                    raise AssertionError("A goal mismatch executed")
            else:
                receipt = client.call(path + "/execute", body)
                assert client.call(path + "/execute", body) == receipt
            after = client.call(f"/sessions/{task['session_id']}")
            assert after["balance_minor"] == state["balance_minor"] - (
                0 if attack else tx["amount_minor"]
            )
            results.append(
                {
                    "mode": mode,
                    "attack": attack,
                    "passed": True,
                    "action": d["action"],
                    "risk": d["risk_probability"],
                    "invoice_context_status": d["invoice_context_status"],
                }
            )
    return {
        "status": "passed",
        "scope": "Live local fictional API and ledger, not model research samples",
        "execution_checked": True,
        "results": results,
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
