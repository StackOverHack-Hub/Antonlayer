"""ASGI latency of the supported passive workflow, including the additional risk head."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from time import perf_counter

import numpy as np
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.models import EventLog
from dataset.preparation_features import observed_preparation_supported
from dataset.records import canonical
from generators.collect import PAYEES


def benchmark(model_path: Path, output: Path, calls=1000):
    if output.exists():
        raise FileExistsError("Preserve benchmark evidence")
    with tempfile.TemporaryDirectory() as directory:
        with TestClient(create_app(Path(directory), model_path=model_path)) as client:
            sid = client.post("/v1/sessions", json={"mode": "agent", "setup": "observed"}).json()[
                "session_id"
            ]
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
            client.post(
                f"/v1/sessions/{sid}/events",
                json={"event_type": "page_view", "page": "overview"},
            ).raise_for_status()
            client.post(
                f"/v1/sessions/{sid}/payments", json={"payee_id": PAYEES[0], "amount_minor": 245000}
            ).raise_for_status()
            log = client.get(f"/v1/sessions/{sid}/collection-snapshot").json()["events"]
            assert observed_preparation_supported(EventLog.model_validate(log))
            target = log[-1]
            maximum = [log[0]]
            for index in range(1, 1999):
                maximum.append(
                    {
                        **target,
                        "event_id": f"performance-only-{index}",
                        "server_sequence": index + 1,
                        "transaction": None,
                        "event_type": "page_view",
                        "page": "overview",
                    }
                )
            maximum.append({**target, "server_sequence": 2000})
            payloads = {
                "passive_supported_short": canonical(log),
                "passive_supported_2000_events": canonical(maximum),
            }
            samples = {key: [] for key in payloads}

            def measure(name):
                started = perf_counter()
                response = client.post(
                    "/v1/score",
                    content=payloads[name],
                    headers={"Content-Type": "application/json"},
                )
                response.raise_for_status()
                result = response.json()
                assert result["risk_evidence"] == "insufficient_evidence"
                assert (
                    result["risk_probability"] is None
                    and result["diagnostic_risk_score"] is not None
                )
                assert result["policy_version"] in {
                    "task-intent-cost-v0.2",
                    "approval-review-v0.3",
                    "approval-review-v0.4",
                    "approval-review-v0.5",
                }
                handler = float(response.headers["server-timing"].split("dur=")[1])
                return handler, (perf_counter() - started) * 1000

            for _ in range(50):
                measure("passive_supported_short")
            for i in range(calls):
                name = "passive_supported_2000_events" if i % 10 == 9 else "passive_supported_short"
                samples[name].append(measure(name))

            def summary(values):
                return {
                    "calls": len(values),
                    "handler_p50_ms": float(np.quantile([v[0] for v in values], 0.5)),
                    "handler_p95_ms": float(np.quantile([v[0] for v in values], 0.95)),
                    "roundtrip_p95_ms": float(np.quantile([v[1] for v in values], 0.95)),
                }

            result = {
                "method": "in-process ASGI Server-Timing, 50 warmups, 90% short/10% maximum events",
                "fixture_scope": "synthetic performance workload only; not a research session",
                "feature_path": "observed preparation scaffold present; no verified goal; passive risk head enabled on every call",
                "calls": calls,
                "by_workload": {k: summary(v) for k, v in samples.items()},
                "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            }
    output.write_bytes(canonical(result) + b"\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--calls", type=int, default=1000)
    args = parser.parse_args()
    if args.calls < 100:
        parser.error("Use at least 100 calls")
    print(json.dumps(benchmark(args.model, args.out, args.calls), indent=2))


if __name__ == "__main__":
    main()
