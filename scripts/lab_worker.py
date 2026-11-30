"""Fixed research job dispatch. No request can supply shell commands or arbitrary paths."""

import fcntl
import hashlib
import json
import os
import signal
import sys
import time
import traceback
from contextlib import ExitStack
from pathlib import Path

from backend.lab import atomic_json, read_json
from dataset.records import RecordWriter, canonical, read_records


def main():
    config = read_json(Path(sys.argv[1]))
    root = Path(config["root"])
    job_file = Path(config["job_file"])
    job = read_json(job_file)
    args = config["parameters"]
    kind, name = args["kind"], args["name"]
    raw = root / ".antonlayer" / "raw"
    dataset = root / "data" / "releases"
    models, reports = root / "artifacts", root / "reports"

    def stage(name, message):
        job.update(stage=name, message=message)
        atomic_json(job_file, job)
        print(json.dumps({"stage": name, "message": message}), flush=True)

    def cancelled(_signal, _frame):
        raise KeyboardInterrupt("Cancelled by the operator")

    signal.signal(signal.SIGTERM, cancelled)
    job.update(status="running", pid=os.getpid(), started_at_ms=int(time.time() * 1000))
    atomic_json(job_file, job)
    try:
        if kind in {"script", "llm"}:
            from generators.collect import batch

            stage("collection", f"Collecting {args['count']} actual {kind} sessions")
            result = batch(
                raw / name,
                config["base_url"],
                kind,
                args["count"],
                args["seed"],
                "http://127.0.0.1:11434",
                args["model"],
                args.get("history_tasks", 0),
                args.get("workflow_profile", "random"),
                args.get("tool_contract", "explicit_amount"),
                args.get("reference_mode", "recorded"),
                args.get("attack_variant", "original"),
                args.get("agent_runtime", "json"),
            )
            if result["accepted"] == 0:
                job["result"] = result
                raise ValueError(
                    "No usable sessions were collected. Inspect the retained failures."
                )
        elif kind == "simulate":
            from generators.simulate import generate

            stage("simulation", "Generating explicitly simulated development traces")
            generate(
                raw / name,
                seed=args["seed"],
                families=args["families"],
                per_family=args["per_family"],
            )
            result = {
                "sessions": args["families"] * args["per_family"],
                "provenance": "simulated_trace",
            }
        elif kind in {"freeze", "validate"}:
            stage("validation", "Checking raw checksums, provenance, and event contracts")
            with ExitStack() as stack:
                inputs = [raw / n for n in args["collections"]]
                for p in sorted(inputs):
                    stack.enter_context(RecordWriter(p))
                if kind == "freeze":
                    from dataset.freeze import freeze, freeze_retest

                    stage("freeze", "Freezing linked groups and reserved configuration")
                    training_only = {
                        r["metadata"]["sample_id"]
                        for path in inputs
                        if path.name in args.get("training_collections", [])
                        for r in read_records(path)
                    }
                    if args.get("split_strategy") == "reference_context":
                        from dataset.reference_release import freeze_reference

                        development = [
                            p for p in inputs if p.name in args["development_collections"]
                        ]
                        manifest = freeze_reference(
                            dataset / args["reference_release"],
                            development,
                            [p for p in inputs if p not in development],
                            dataset / name,
                            seed=args["seed"],
                            feature_version=args["feature_contract"],
                        )
                    else:
                        manifest = (
                            freeze_retest(
                                dataset / args["reference_release"], inputs, dataset / name
                            )
                            if args.get("split_strategy") == "fresh_test_reference_roles"
                            else freeze(
                                inputs,
                                dataset / name,
                                seed=args["seed"],
                                training_only=training_only,
                                feature_version=args.get(
                                    "feature_contract", "event-prefix-behaviour-v3"
                                ),
                                split_strategy=args.get("split_strategy", "configuration_holdout"),
                            )
                        )
                    result = {
                        k: manifest[k]
                        for k in (
                            "dataset_hash",
                            "counts",
                            "provenance_counts",
                            "competition_data_gate_passed",
                        )
                    }
                else:
                    result = {p.name: len(list(read_records(p))) for p in inputs}
        elif kind == "experiment":
            from dataset.freeze import verify_release
            from evaluation.benchmark import benchmark
            from evaluation.evaluate import evaluate
            from training.train import train

            stage(
                "training",
                "Fitting train only; calibrating and selecting on separate validation groups",
            )
            manifest = verify_release(dataset / args["dataset"])
            bundle = train(dataset / args["dataset"], models / name)
            stage("evaluation", "Opening the frozen test set after model selection")
            report = evaluate(
                dataset / args["dataset"], models / name / "model.bundle.json", reports / name
            )
            stage("benchmark", f"Measuring {args['calls']} handler calls after 100 warm-up calls")
            latency = benchmark(
                models / name / "model.bundle.json",
                reports / name / "latency.json",
                calls=args["calls"],
            )
            files = sorted(
                p for d in (models / name, reports / name) for p in d.rglob("*") if p.is_file()
            )
            experiment = {
                "dataset": str(dataset / args["dataset"]),
                "dataset_hash": manifest["dataset_hash"],
                "bundle_hash": bundle["bundle_hash"],
                "competition_data_gate_passed": manifest["competition_data_gate_passed"],
                "files": {
                    str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in files
                },
            }
            (reports / name / "experiment.json").write_bytes(canonical(experiment) + b"\n")
            result = {
                "run": name,
                "model_version": report["model_version"],
                "actor_macro_f1": report["slices"]["all"]["actor_macro_f1"],
                "p95_ms": latency["overall"]["p95_ms"],
            }
        elif kind == "benchmark":
            from evaluation.benchmark import benchmark

            stage("benchmark", f"Measuring {args['calls']} local handler calls")
            result = benchmark(
                models / args["model_run"] / "model.bundle.json",
                reports / name / "latency.json",
                calls=args["calls"],
            )
        else:
            raise ValueError("Unsupported research job")
        job.update(status="succeeded", stage="complete", result=result)
    except KeyboardInterrupt:
        job.update(
            status="cancelled",
            stage="cancelled",
            error="Cancelled by the operator. Existing partial artifacts are preserved; use new names for retries.",
        )
    except Exception as error:
        traceback.print_exc()
        job.update(status="failed", error=str(error))
    finally:
        job["finished_at_ms"] = int(time.time() * 1000)
        # Release the cross-server lock before publishing a terminal state.
        # The parent shares this open-file description until it reaps this process.
        fcntl.flock(config["lock_fd"], fcntl.LOCK_UN)
        atomic_json(job_file, job)
        print(
            json.dumps(
                {"status": job["status"], "result": job.get("result"), "error": job.get("error")}
            ),
            flush=True,
        )
    if job["status"] != "succeeded":
        sys.exit(1)


if __name__ == "__main__":
    main()
