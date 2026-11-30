"""ASGI timing of the invoice-reference head; fixtures are not research sessions."""

import argparse
import hashlib
import json
import tempfile
from copy import deepcopy
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import create_app
from dataset.records import canonical
from evaluation.benchmark import percentiles


def benchmark(model_path, calls=1000):
    with tempfile.TemporaryDirectory() as folder:
        app = create_app(Path(folder), model_path=model_path)
        with TestClient(app) as client:
            sid = client.post("/v1/sessions", json={"mode": "agent", "setup": "observed"}).json()[
                "session_id"
            ]
            client.post(
                f"/v1/sessions/{sid}/mandates",
                json={
                    "payee_ids": ["aster-utilities"],
                    "max_amount_minor": 1000000,
                    "budget_minor": 5000000,
                    "max_transactions": 10,
                    "valid_for_seconds": 3600,
                },
            ).raise_for_status()
            client.post(
                f"/v1/sessions/{sid}/task-intents",
                json={"payee_id": "aster-utilities", "amount_minor": 245000},
            ).raise_for_status()
            client.post(
                f"/v1/sessions/{sid}/events",
                json={
                    "event_type": "page_view",
                    "page": "overview",
                    "invoice_reference": {"payee_id": "aster-utilities", "amount_minor": 245000},
                },
            ).raise_for_status()
            client.post(
                f"/v1/sessions/{sid}/payments",
                json={"payee_id": "aster-utilities", "amount_minor": 245000},
            ).raise_for_status()
            short = client.get(f"/v1/sessions/{sid}/events").json()
            assert short[-1]["transaction"]["intent_token"] is not None
            short[-1]["transaction"]["intent_token"] = None
            maximum = deepcopy(short[:-2])
            for i in range(1998 - len(maximum)):
                maximum.append(
                    {
                        **short[-2],
                        "event_id": f"performance-reference-{i}",
                        "server_sequence": len(maximum) + 1,
                        "timestamp_ms": short[-2]["timestamp_ms"],
                        "invoice_reference": None,
                    }
                )
            maximum += [
                {**short[-2], "server_sequence": 1999},
                {**short[-1], "server_sequence": 2000},
            ]
            payloads = {
                "reference_short": canonical(short),
                "reference_2000_events": canonical(maximum),
            }
            samples = {name: [] for name in payloads}

            def measure(name):
                response = client.post(
                    "/v1/score",
                    content=payloads[name],
                    headers={"Content-Type": "application/json"},
                )
                response.raise_for_status()
                d = response.json()
                assert d["calibration_status"] == "heldout_sigmoid_development"
                assert d["action"] == "block"  # Missing goal authority retains priority.
                return float(response.headers["server-timing"].split("dur=")[1])

            for _ in range(50):
                measure("reference_short")
            for i in range(calls):
                name = "reference_2000_events" if i % 10 == 9 else "reference_short"
                samples[name].append(measure(name))
    return {
        "method": "In-process ASGI Server-Timing; 50 warmups; 90% short/10% maximum events",
        "feature_path": "Invoice-reference head present; no signed goal token. Missing-goal execution block asserted on every call.",
        "scope": "Synthetic performance probes, not research sessions or accuracy checks",
        "calls": calls,
        "by_workload": {name: percentiles(v) for name, v in samples.items()},
        "model_sha256": hashlib.sha256(Path(model_path).read_bytes()).hexdigest(),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--calls", type=int, default=1000)
    args = parser.parse_args()
    if args.calls < 100:
        parser.error("At least 100 calls required")
    print(json.dumps(benchmark(args.model, args.calls)))


if __name__ == "__main__":
    main()
