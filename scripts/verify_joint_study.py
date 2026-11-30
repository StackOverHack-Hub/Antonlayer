"""Final integrity checks across every previous published release."""

import hashlib
import json
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import behavioural_fingerprint
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest

ROOT = Path(__file__).resolve().parents[1]
RUN = "behaviour-models-20261129-v7"


def main():
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    new_rows = [r for role in PARTITIONS[1:] for r in load_partition(release, role)]
    ids = {r["sample_id"] for r in new_rows}
    sessions = {r["events"][0]["session_id"] for r in new_rows}
    groups = {key for r in new_rows for key in r["metadata"]["group_keys"]}
    fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in new_rows
    }
    prior = {}
    for path in sorted((ROOT / "data/releases").glob("*/release.json")):
        if path.parent == release:
            continue
        old = verify_release(path.parent)
        assert not ids & set(old["memberships"]), path.parent.name
        count = 0
        for role in PARTITIONS:
            for r in load_partition(path.parent, role):
                count += 1
                assert r["events"][0]["session_id"] not in sessions, r["sample_id"]
                assert not set(r["metadata"]["group_keys"]) & groups, r["sample_id"]
                assert (
                    digest(behavioural_fingerprint(EventLog.model_validate(r["events"])))
                    not in fingerprints
                ), r["sample_id"]
        prior[path.parent.name] = {
            "previous_records_checked": count,
            "overlapping_new_evaluation_records": 0,
        }
    base = ROOT / "data/collection-protocols"
    protocol = json.loads((base / (RUN + ".json")).read_text())
    amendment = json.loads((base / (RUN + "-integration-amendment.json")).read_text())
    spec = json.loads((base / (RUN + "-analysis-spec.json")).read_text())
    journal = json.loads((base / (RUN + "-jobs.json")).read_text())
    freeze_job = next(j for j in journal["jobs"] if j["parameters"]["kind"] == "freeze")["result"]
    assert (
        max(protocol["registered_at_ms"], amendment["registered_at_ms"], spec["registered_at_ms"])
        < freeze_job["created_at_ms"]
    )
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(model_path)
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    output = ROOT / "reports" / RUN
    verification = json.loads((output / "verification.json").read_text())
    verification["every_prior_release_isolation"] = prior
    verification["all_registrations_before_frozen_release"] = True
    verification["files_sha256"] = {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for directory in [ROOT / "artifacts" / RUN, output]
        for p in sorted(directory.iterdir())
        if p.is_file() and p.name != "verification.json"
    }
    verification["frozen_release_files_verified"] = len(manifest["files"])
    (output / "verification.json").write_bytes(canonical(verification) + b"\n")
    print(
        json.dumps(
            {
                "status": "passed",
                "previous_releases": len(prior),
                "new_evaluation_records": len(new_rows),
                "bundle_hash": model.value["bundle_hash"],
            }
        )
    )


if __name__ == "__main__":
    main()
