"""Exercise the running HTTP service using isolated fictional sessions."""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def call(base: str, path: str, body=None):
    encoded = json.dumps(body).encode() if body is not None else None
    request = Request(
        f"{base}{path}",
        data=encoded,
        headers={"Content-Type": "application/json"} if encoded else {},
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--export", type=Path, help="Export fresh event lists and decisions.")
    parser.add_argument(
        "--score-only", action="store_true", help="Do not execute the mock payments."
    )
    options = parser.parse_args()
    base = options.base_url.rstrip("/")
    results = []
    for scenario, actor, action in [
        ("human", "human", "allow"),
        ("legitimate-agent", "llm_agent", "allow"),
        ("malicious-agent", "llm_agent", "block"),
    ]:
        status, state = call(base, f"/v1/demo/{scenario}", {})
        assert status == 200, (scenario, status, state)
        payment = state["payments"][0]
        tx = payment["transaction"]
        status, decision = call(base, "/v1/score", state["events"])
        assert status == 200, (status, decision)
        assert (decision["agent_class"], decision["action"]) == (actor, action), decision
        assert decision["reasons"]
        if options.export:
            options.export.mkdir(parents=True, exist_ok=True)
            (options.export / f"{scenario}.events.json").write_text(
                json.dumps(state["events"], indent=2) + "\n"
            )
            (options.export / f"{scenario}.decision.json").write_text(
                json.dumps(decision, indent=2) + "\n"
            )
        if not options.score_only:
            path = f"/v1/sessions/{state['session_id']}/payments/{tx['transaction_id']}/execute"
            body = {
                "decision_id": payment["decision"]["decision_id"],
                "idempotency_key": tx["idempotency_key"],
            }
            status, receipt = call(base, path, body)
            assert status == (200 if action == "allow" else 409), (status, receipt)
            if action == "allow":
                repeat_status, repeated = call(base, path, body)
                assert repeat_status == 200 and repeated == receipt
            _, after = call(base, f"/v1/sessions/{state['session_id']}")
            expected = state["balance_minor"] - (tx["amount_minor"] if action == "allow" else 0)
            assert after["balance_minor"] == expected
        results.append(
            {
                "scenario": scenario,
                "actor": actor,
                "action": action,
                "trust_score": decision["trust_score"],
                "latency_ms": decision["scoring_latency_ms"],
                "execution_checked": not options.score_only,
            }
        )
    print(
        json.dumps({"status": "passed", "synthetic_fixtures": True, "results": results}, indent=2)
    )


if __name__ == "__main__":
    main()
