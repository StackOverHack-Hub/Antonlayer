"""CPU handler timing, including parsing, state reads, signatures and response encoding."""

import argparse
import json
import os
import platform
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from backend.main import create_app
from dataset.records import canonical


def cpu_description():
    fallback = platform.processor() or "unavailable"
    if platform.system() == "Darwin":
        try:
            # macOS login services can omit /usr/sbin from PATH.
            return (
                subprocess.check_output(
                    ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], text=True, timeout=3
                ).strip()
                or fallback
            )
        except (OSError, subprocess.SubprocessError):
            # Optional hardware metadata must not discard measured results.
            return fallback
    return fallback


def percentiles(values):
    ordered = sorted(values)

    def percentile(q):
        position = (len(ordered) - 1) * q
        lower = int(position)
        upper = min(lower + 1, len(ordered) - 1)
        return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)

    return {
        "p50_ms": percentile(0.5),
        "p95_ms": percentile(0.95),
        "max_ms": max(ordered),
        "calls": len(ordered),
    }


def cold_start(model_path: Path):
    """Measure a fresh app and its first prediction before any fixture scoring."""
    with tempfile.TemporaryDirectory(prefix="antonlayer-cold-") as folder:
        start = perf_counter()
        app = create_app(Path(folder), model_path=model_path)
        initialization_ms = (perf_counter() - start) * 1000
        with TestClient(app) as client:
            state = client.post("/v1/sessions", json={"mode": "agent", "setup": "observed"}).json()
            sid = state["session_id"]
            response = client.post(
                f"/v1/sessions/{sid}/mandates",
                json={
                    "payee_ids": ["aster-utilities"],
                    "max_amount_minor": 1000000,
                    "budget_minor": 2000000,
                    "max_transactions": 10,
                    "valid_for_seconds": 3600,
                },
            )
            response.raise_for_status()
            response = client.post(
                f"/v1/sessions/{sid}/payments",
                json={"payee_id": "aster-utilities", "amount_minor": 245000},
            )
            response.raise_for_status()
            events = client.get(f"/v1/sessions/{sid}/events").json()
            response = client.post("/v1/score", json=events)
            response.raise_for_status()
            return {
                "app_initialization_ms": initialization_ms,
                "first_prediction_handler_ms": float(
                    response.headers["server-timing"].split("dur=")[1]
                ),
                "model_version": app.state.bank.predictor.version,
                "boundary": "fresh app/model/key initialization after Python imports; first prediction before any demo scoring; network excluded",
            }


def benchmark(model_path: Path, output: Path, *, calls=10000, warmup=100):
    if output.exists():
        raise FileExistsError("Benchmark results cannot be overwritten")
    if calls < 100:
        raise ValueError("At least 100 measured calls are required")
    start = perf_counter()
    startup = cold_start(model_path)
    with tempfile.TemporaryDirectory(prefix="antonlayer-benchmark-") as folder:
        app = create_app(Path(folder), model_path=model_path)
        with TestClient(app) as client:
            payloads = {}
            for name in ("human", "legitimate-agent", "malicious-agent"):
                response = client.post(f"/v1/demo/{name}")
                response.raise_for_status()
                payloads[name] = response.json()["events"]
            long_log = deepcopy(payloads["legitimate-agent"])
            target = long_log[-1]
            body = long_log[:-1]
            for i in range(2000 - len(long_log)):
                event = deepcopy(body[-1])
                event.update(
                    event_id=f"benchmark-extra-{i}",
                    server_sequence=len(body) + 1,
                    timestamp_ms=target["timestamp_ms"],
                    event_type="page_view",
                    transaction=None,
                    page="overview",
                )
                body.append(event)
            target["server_sequence"] = 2000
            body.append(target)
            payloads["maximum_2000_events"] = body
            encoded = {key: canonical(value) for key, value in payloads.items()}
            if max(map(len, encoded.values())) > 1048576:
                raise ValueError("Maximum workload exceeds the body cap")

            def measure(name):
                request_start = perf_counter()
                response = client.post(
                    "/v1/score", content=encoded[name], headers={"Content-Type": "application/json"}
                )
                response.raise_for_status()
                elapsed = (perf_counter() - request_start) * 1000
                handler = float(response.headers["server-timing"].split("dur=")[1])
                return handler, elapsed

            cold = measure("legitimate-agent")
            for i in range(warmup):
                measure("legitimate-agent" if i % 2 else "human")
            timing = {name: [] for name in payloads}
            roundtrips = []
            mix = (
                ["human"] * 5
                + ["legitimate-agent"] * 3
                + ["malicious-agent", "maximum_2000_events"]
            )
            for i in range(calls):
                name = mix[i % len(mix)]
                handler, elapsed = measure(name)
                timing[name].append(handler)
                roundtrips.append(elapsed)
            with ThreadPoolExecutor(max_workers=4) as pool:
                concurrency = list(pool.map(measure, ["legitimate-agent"] * 100))
            all_handlers = [value for values in timing.values() for value in values]
            result = {
                "method": "in-process ASGI handler, Server-Timing header",
                "includes": [
                    "JSON parsing",
                    "Pydantic validation",
                    "SQLite state reads",
                    "signature verification",
                    "feature extraction",
                    "model inference",
                    "policy",
                    "reasons",
                    "response encoding",
                ],
                "excludes": ["network transport"],
                "hardware": {
                    "platform": platform.platform(),
                    "architecture": platform.machine(),
                    "python": platform.python_version(),
                    "cpu": cpu_description(),
                    "logical_cpus": os.cpu_count(),
                },
                "warmup_calls": warmup,
                "measured_calls": calls,
                "first_replay_after_fixture_scoring_ms": cold[0],
                "cold_start": startup,
                "overall": percentiles(all_handlers),
                "by_workload": {name: percentiles(values) for name, values in timing.items()},
                "client_roundtrip_including_test_overhead": percentiles(roundtrips),
                "concurrency_4": percentiles([t[0] for t in concurrency]),
                "event_counts": {name: len(rows) for name, rows in payloads.items()},
                "payload_bytes": {name: len(body) for name, body in encoded.items()},
                "static_keys_and_model_cached": True,
                "target_features_precomputed": False,
                "model_version": app.state.bank.predictor.version,
                "data_scope": app.state.bank.predictor.data_scope,
                "elapsed_seconds": perf_counter() - start,
            }
            result["p95_below_100ms"] = result["overall"]["p95_ms"] < 100
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(canonical(result) + b"\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--calls", type=int, default=10000)
    parser.add_argument("--cold-only", action="store_true")
    args = parser.parse_args()
    if args.cold_only:
        if args.out.exists():
            raise FileExistsError("Cold measurements cannot be overwritten")
        result = cold_start(args.model)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(canonical(result) + b"\n")
        print(json.dumps(result, indent=2))
        return
    result = benchmark(args.model, args.out, calls=args.calls)
    print(
        json.dumps(
            {
                "overall": result["overall"],
                "maximum": result["by_workload"]["maximum_2000_events"],
                "p95_below_100ms": result["p95_below_100ms"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
