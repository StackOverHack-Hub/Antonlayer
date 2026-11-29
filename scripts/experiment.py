"""Run an immutable development experiment from raw collections or a frozen release."""

import argparse
import hashlib
from pathlib import Path

from dataset.freeze import freeze, verify_release
from dataset.records import canonical
from evaluation.benchmark import benchmark
from evaluation.evaluate import evaluate
from training.train import train


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/releases/development-v1"))
    parser.add_argument("--input", action="append", type=Path)
    parser.add_argument("--run", required=True)
    parser.add_argument("--calls", type=int, default=10000)
    args = parser.parse_args()
    if (
        not args.run
        or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
            for c in args.run
        )
        or args.run in {".", ".."}
    ):
        parser.error("run must be a plain artifact name")
    model_dir = Path("artifacts") / args.run
    report_dir = Path("reports") / args.run
    if model_dir.exists() or report_dir.exists():
        parser.error("Choose a new run name; existing experiment outputs cannot be overwritten")
    if args.input:
        print("Validating raw records and freezing group membership", flush=True)
        manifest = freeze(args.input, args.dataset)
    else:
        manifest = verify_release(args.dataset)
    print("Fitting on train; calibrating and selecting on separate validation groups", flush=True)
    bundle = train(args.dataset, model_dir)
    print("Opening the frozen test set for final evaluation", flush=True)
    evaluate(args.dataset, model_dir / "model.bundle.json", report_dir)
    print(f"Benchmarking {args.calls} handler calls", flush=True)
    benchmark(model_dir / "model.bundle.json", report_dir / "latency.json", calls=args.calls)
    files = sorted(p for root in (model_dir, report_dir) for p in root.rglob("*") if p.is_file())
    record = {
        "dataset": str(args.dataset),
        "dataset_hash": manifest["dataset_hash"],
        "bundle_hash": bundle["bundle_hash"],
        "competition_data_gate_passed": manifest["competition_data_gate_passed"],
        "files": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (report_dir / "experiment.json").write_bytes(canonical(record) + b"\n")
    print(f"Saved immutable run: {report_dir}", flush=True)


if __name__ == "__main__":
    main()
