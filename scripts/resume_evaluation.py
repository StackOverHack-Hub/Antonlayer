"""Finish an unevaluated frozen run without replacing its model or existing reports."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from backend.predictor import ModelBundle
from dataset.freeze import verify_release
from dataset.records import canonical, digest
from evaluation.benchmark import benchmark
from evaluation.evaluate import evaluate

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--calls", type=int, default=10000)
    args = parser.parse_args()
    if not args.run or any(not (c.isascii() and (c.isalnum() or c in "_-")) for c in args.run):
        parser.error("Use a plain run name")
    run = args.run
    base = ROOT / "data/collection-protocols"
    amendment = json.loads((base / f"{run}-integration-amendment.json").read_text())
    assert (
        digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
        == amendment["amendment_hash"]
    )
    for name, expected in amendment["source_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    dataset, modeldir, reportdir = [
        ROOT / d / run for d in ["data/releases", "artifacts", "reports"]
    ]
    if reportdir.exists():
        raise FileExistsError("An existing evaluation cannot be resumed or overwritten")
    manifest = verify_release(dataset)
    modelpath = modeldir / "model.bundle.json"
    before = hashlib.sha256(modelpath.read_bytes()).hexdigest()
    assert before == amendment["model_sha256"]
    assert manifest["dataset_hash"] == amendment["dataset_hash"]
    model = ModelBundle.load(modelpath)
    started = int(time.time() * 1000)
    assert amendment["registered_at_ms"] < started
    print("Evaluating the unchanged frozen model after enum-contract repair", flush=True)
    evaluate(dataset, modelpath, reportdir)
    benchmark(modelpath, reportdir / "latency.json", calls=args.calls)
    assert hashlib.sha256(modelpath.read_bytes()).hexdigest() == before
    experiment = {
        "dataset": str(dataset),
        "dataset_hash": manifest["dataset_hash"],
        "bundle_hash": model.value["bundle_hash"],
        "competition_data_gate_passed": manifest["competition_data_gate_passed"],
        "integration_amendment_hash": amendment["amendment_hash"],
        "files": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for directory in [modeldir, reportdir]
            for p in sorted(directory.iterdir())
            if p.is_file()
        },
    }
    (reportdir / "experiment.json").write_bytes(canonical(experiment) + b"\n")
    journalpath = base / f"{run}-jobs.json"
    journal = json.loads(journalpath.read_text())
    assert any(j.get("result", {}).get("status") == "failed" for j in journal["jobs"])
    journal["recovery"] = {
        "started_at_ms": started,
        "finished_at_ms": int(time.time() * 1000),
        "amendment_hash": amendment["amendment_hash"],
        "model_sha256_before": before,
        "model_sha256_after": before,
        "status": "succeeded",
        "test_predictions_before_repair": 0,
    }
    journal["status"] = "complete"
    journalpath.write_bytes(canonical(journal) + b"\n")
    print("Recovered evaluation complete; original failed job retained", flush=True)


if __name__ == "__main__":
    main()
