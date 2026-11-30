"""Wait for the registered experiment, then verify and analyze its frozen results."""

import hashlib
import json
import shutil
import time
from pathlib import Path

from scripts.analyze_sequence_study import RUN
from scripts.analyze_sequence_study import main as analyze
from scripts.verify_sequence_evidence import main as verify


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / "data/collection-protocols"
    while True:
        journal = json.loads((base / f"{RUN}-jobs.json").read_text())
        superseded = {x["retry_of"] for x in journal["jobs"] if x.get("retry_of")}
        failed = [
            x
            for x in journal["jobs"]
            if x.get("result", {}).get("status") not in {None, "succeeded"}
            and x["job_id"] not in superseded
        ]
        if failed:
            raise RuntimeError(failed)
        if journal["status"] == "complete":
            break
        time.sleep(10)
    spec = json.loads((base / f"{RUN}-analysis-spec.json").read_text())
    amendment = json.loads((base / f"{RUN}-export-repair.json").read_text())
    for n, h in {**spec["source_sha256"], **amendment["source_sha256"]}.items():
        assert hashlib.sha256((root / n).read_bytes()).hexdigest() == h
    assert all(
        spec["registered_at_ms"] < x["result"]["created_at_ms"]
        for x in journal["jobs"]
        if x["parameters"]["name"].startswith("sequence-20261130-test")
    )
    print("Verify collection and immutable evidence", flush=True)
    verify()
    print("Analyze frozen models", flush=True)
    analyze()
    out = root / "reports" / RUN
    for source, target in [
        (f"{RUN}.json", "collection-protocol.json"),
        (f"{RUN}-source.zip", "source-snapshot.zip"),
        (f"{RUN}-analysis-spec.json", "analysis-spec.json"),
        (f"{RUN}-retention-preflight.json", "retention-workflow-check.json"),
    ]:
        assert not (out / target).exists()
        shutil.copyfile(base / source, out / target)
    print("Frozen sequence comparison complete", flush=True)


if __name__ == "__main__":
    main()
