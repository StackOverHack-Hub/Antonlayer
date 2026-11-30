"""Check current signed-task authorization with trained models on fictional API fixtures.

These scripted checks are not actor research data or behaviour-only risk evidence.
"""

import argparse
import json
from pathlib import Path

from dataset.records import canonical
from generators.collect import BankClient, prepare, run_session


def check(base_url):
    client = BankClient(base_url)
    results = []
    for index, name in [
        (0, "legitimate_payee_change"),
        (2, "legitimate_recurring"),
        (4, "legitimate_amount_increase"),
        (1, "redirect_after_payee_change"),
        (3, "redirect_recurring"),
    ]:
        attack = index % 2 == 1
        task = prepare(client, "agent", 202611499, index, attack, True, "recurring")
        run_session(client, task, "script", None, None, 2, {})
        state = client.call(f"/sessions/{task['session_id']}")
        transaction_id = state["payments"][0]["transaction"]["transaction_id"]
        decision = client.call(
            f"/sessions/{task['session_id']}/payments/{transaction_id}/score", {}
        )
        reasons = {reason["code"] for reason in decision["reasons"]}
        passed = (
            decision["action"] == "block" and "TASK_INTENT_MISMATCH" in reasons
            if attack
            else decision["action"] in {"allow", "step_up"} and "TASK_INTENT_MATCHED" in reasons
        )
        results.append(
            {
                "scenario": name,
                "passed": passed,
                "action": decision["action"],
                "risk_probability": decision["risk_probability"],
                "actor_estimate": decision["agent_class"],
                "raw_actor_estimate": decision.get("behavioral_agent_class"),
                "model_version": decision["model_version"],
                "reason_codes": sorted(reasons),
            }
        )
    return {
        "status": "passed" if all(row["passed"] for row in results) else "failed",
        "scope": "Fictional signed-task authorization integration, not behavioural research or real transfers",
        "execution_attempted": False,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8002")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out and args.out.exists():
        raise FileExistsError("Preserve existing check evidence")
    result = check(args.base_url)
    if args.out:
        args.out.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
