"""Resume completed collection after a recorded freeze compatibility repair."""

import argparse
import json
from pathlib import Path

from dataset.freeze import freeze_retest, verify_release
from dataset.records import canonical, digest, read_records
from evaluation.benchmark import benchmark
from evaluation.evaluate import evaluate
from evaluation.requirements import audit, write_audit
from scripts.run_requirements_study import REFERENCE, ROOT, RUN


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amendment", type=Path, required=True)
    args = parser.parse_args()
    amendment = json.loads(args.amendment.read_text())
    if digest({k: v for k, v in amendment.items() if k != "amendment_hash"}) != amendment.get(
        "amendment_hash"
    ):
        raise ValueError("Repair amendment checksum changed")
    protocol_path = ROOT / "data/collection-protocols" / f"{RUN}.json"
    progress_path = protocol_path.with_name(RUN + "-progress.json")
    protocol = json.loads(protocol_path.read_text())
    if amendment.get("protocol_hash") != protocol["protocol_hash"]:
        raise ValueError("Repair amendment belongs to another study")
    progress = json.loads(progress_path.read_text())
    if progress["status"] != "failed" or len(progress["cohorts"]) != len(protocol["cohorts"]):
        raise ValueError("Only the completed, failed collection run may be resumed")
    inputs = [ROOT / ".antonlayer/raw" / c["name"] for c in protocol["cohorts"]]
    collected = {}
    for path, cohort in zip(inputs, progress["cohorts"], strict=True):
        records = list(read_records(path))
        if len(records) != cohort["result"]["accepted"]:
            raise ValueError("Collected records changed after the failure")
        collected.update({r["metadata"]["sample_id"]: r["sample_hash"] for r in records})
    if collected != amendment["collected_record_hashes"]:
        raise ValueError("Collected record hashes differ from the registered repair")
    output = ROOT / "data/releases" / RUN
    report = ROOT / "reports" / RUN
    model = ROOT / "artifacts" / REFERENCE / "model.bundle.json"
    if output.exists():
        manifest = verify_release(output)
        if (
            set(manifest["fresh_test_only_samples"]) != set(collected)
            or manifest.get("reference_release_hash") != protocol["reference_release_hash"]
            or manifest.get("heldout_config") != protocol["holdout_configuration"]
        ):
            raise ValueError("Existing frozen release does not match the registered collection")
    else:
        freeze_retest(
            ROOT / "data/releases" / REFERENCE,
            inputs,
            output,
            heldout_config=protocol["holdout_configuration"],
        )
    evaluate(
        output, model, report, holdout_protocol=protocol_path, holdout_amendment=args.amendment
    )
    benchmark(model, report / "latency.json", calls=10000)
    result = audit(output, model, report)
    write_audit(result, report / "requirements.json")
    final = {
        "status": "complete",
        "resumed_from": str(progress_path.relative_to(ROOT)),
        "requirements_status": result["status"],
        "failed_requirements": [
            c["requirement"] for c in result["checks"] if c["status"] != "pass"
        ],
    }
    path = protocol_path.with_name(RUN + "-resumed-result.json")
    with path.open("xb") as stream:
        stream.write(canonical(final) + b"\n")
    print(json.dumps(final), flush=True)


if __name__ == "__main__":
    main()
