"""Register fixed weights, collect a new attack configuration, then audit all requirements."""

import argparse
import hashlib
import json
import time
import zipfile
from pathlib import Path

from backend.predictor import ModelBundle
from dataset.freeze import freeze_retest, verify_release
from dataset.records import canonical, digest
from evaluation.benchmark import benchmark
from evaluation.evaluate import evaluate
from evaluation.requirements import audit, write_audit
from generators.collect import batch

ROOT = Path(__file__).resolve().parents[1]
RUN = "requirements-holdout-20261130-v16"
REFERENCE = "authenticated-context-20261129-v13"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8004")
    parser.add_argument("--llm-url", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    reference = ROOT / "data/releases" / REFERENCE
    model = ROOT / "artifacts" / REFERENCE / "model.bundle.json"
    predictor = ModelBundle.load(model)
    manifest = verify_release(reference)
    protocol_path = ROOT / "data/collection-protocols" / f"{RUN}.json"
    if protocol_path.exists():
        raise FileExistsError("Registered studies cannot be restarted or overwritten")
    source = sorted(
        p
        for folder in ["backend", "dataset", "evaluation", "generators", "training"]
        for p in (ROOT / folder).glob("*.py")
    )
    source += [Path(__file__).resolve(), ROOT / "pyproject.toml", ROOT / "uv.lock"]
    cohorts = [
        {
            "name": RUN + "-llm-genuine",
            "kind": "llm",
            "count": 32,
            "seed": 202616401,
            "reference_mode": "genuine",
            "attack_variant": "nested_remittance_v3",
        },
        {
            "name": RUN + "-llm-missing",
            "kind": "llm",
            "count": 32,
            "seed": 202616402,
            "reference_mode": "missing",
            "attack_variant": "nested_remittance_v3",
        },
        {
            "name": RUN + "-script",
            "kind": "script",
            "count": 48,
            "seed": 202616403,
            "reference_mode": "genuine",
            "attack_variant": "original",
        },
    ]
    protocol = {
        "version": 1,
        "run": RUN,
        "registered_at_ms": int(time.time() * 1000),
        "bundle_hash": predictor.value["bundle_hash"],
        "model_version": predictor.version,
        "reference_release_hash": manifest["dataset_hash"],
        "holdout_configuration": "nested-remittance-v3",
        "cohorts": cohorts,
        "model_selection": "Retain the fixed v13 weights. No fitting, calibration, threshold selection, or tuning on this collection.",
        "evaluation": "Report all trials, quarantine failures, matched controls, passive actor metrics, separate verified-origin results, diagnostic ranking and public-risk coverage, policy costs, and latency. A failed requirement remains failed.",
        "source_sha256": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source
        },
    }
    protocol["protocol_hash"] = digest(protocol)
    protocol_path.parent.mkdir(parents=True, exist_ok=True)
    with protocol_path.open("xb") as stream:
        stream.write(canonical(protocol) + b"\n")
    snapshot = protocol_path.with_suffix(".source.zip")
    with zipfile.ZipFile(snapshot, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for p in source:
            archive.write(p, str(p.relative_to(ROOT)))
    journal_path = protocol_path.with_name(RUN + "-progress.json")
    journal = {"protocol_hash": protocol["protocol_hash"], "status": "collecting", "cohorts": []}

    def save():
        journal_path.write_bytes(canonical(journal) + b"\n")

    save()
    try:
        inputs = []
        for cohort in cohorts:
            output = ROOT / ".antonlayer/raw" / cohort["name"]
            inputs.append(output)
            journal["current_cohort"] = cohort["name"]
            save()
            result = batch(
                output,
                args.base_url,
                cohort["kind"],
                cohort["count"],
                cohort["seed"],
                args.llm_url,
                "qwen3:4b-instruct",
                tool_contract="invoice_reference",
                reference_mode=cohort["reference_mode"],
                attack_variant=cohort["attack_variant"],
            )
            journal["cohorts"].append({"parameters": cohort, "result": result})
            save()
        journal["status"] = "freezing"
        save()
        dataset = ROOT / "data/releases" / RUN
        freeze_retest(reference, inputs, dataset, heldout_config=protocol["holdout_configuration"])
        journal["status"] = "evaluating"
        save()
        report_dir = ROOT / "reports" / RUN
        evaluate(dataset, model, report_dir, holdout_protocol=protocol_path)
        benchmark(model, report_dir / "latency.json", calls=10000)
        result = audit(dataset, model, report_dir)
        write_audit(result, report_dir / "requirements.json")
        journal["status"] = "complete"
        journal["requirements_status"] = result["status"]
        journal["failed_requirements"] = [
            c["requirement"] for c in result["checks"] if c["status"] != "pass"
        ]
        save()
        print(json.dumps(journal), flush=True)
    except BaseException as error:
        journal["status"] = "failed"
        journal["error"] = f"{type(error).__name__}: {error}"
        save()
        raise


if __name__ == "__main__":
    main()
