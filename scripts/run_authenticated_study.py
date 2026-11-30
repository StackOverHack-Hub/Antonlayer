"""Run only the registered cohorts through the Research Lab API, then freeze and evaluate."""

import hashlib
import json
import time
from pathlib import Path

from dataset.records import canonical, digest
from generators.collect import request_json

RUN = "authenticated-context-20261129-v13"
ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8002/v1/lab"


def main():
    protocol_path = ROOT / "data/collection-protocols" / f"{RUN}.json"
    protocol = json.loads(protocol_path.read_text())
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    for name, expected in protocol["source_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    journal_path = protocol_path.with_name(RUN + "-jobs.json")
    if journal_path.exists():
        raise FileExistsError("Study runner journal already exists")
    journal = {"protocol_hash": protocol["protocol_hash"], "status": "running", "jobs": []}
    for body in [
        *protocol["new_cohorts"],
        {
            "kind": "freeze",
            "name": RUN,
            "seed": 42,
            "collections": [c["name"] for c in protocol["cohorts"]],
            "training_collections": protocol["training_collections"],
            "feature_contract": "event-prefix-authenticated-v7",
            "split_strategy": "reference_context",
            "development_collections": protocol["development_collections"],
            "reference_release": protocol["reference_release"],
        },
        {"kind": "experiment", "name": RUN, "dataset": RUN, "calls": 10000},
    ]:
        job = request_json(API + "/jobs", body)
        entry = {"parameters": body, "job_id": job["id"]}
        journal["jobs"].append(entry)
        journal_path.write_bytes(canonical(journal) + b"\n")
        print(json.dumps({"started": body["name"], "job_id": job["id"]}), flush=True)
        while True:
            status = request_json(API + "/jobs/" + job["id"])
            if status["status"] in {"succeeded", "failed", "cancelled", "interrupted"}:
                entry["result"] = status
                journal_path.write_bytes(canonical(journal) + b"\n")
                print(
                    json.dumps(
                        {
                            "finished": body["name"],
                            "status": status["status"],
                            "result": status.get("result"),
                        }
                    ),
                    flush=True,
                )
                if status["status"] != "succeeded":
                    raise RuntimeError(status)
                break
            time.sleep(3)
    journal["status"] = "complete"
    journal_path.write_bytes(canonical(journal) + b"\n")


if __name__ == "__main__":
    main()
