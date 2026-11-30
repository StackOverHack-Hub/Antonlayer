"""Verify the frozen collection journal and preservation of earlier evidence."""

import hashlib
import json
from pathlib import Path

from dataset.freeze import verify_release
from dataset.records import canonical, digest, read_records

ROOT = Path(__file__).resolve().parents[1]
RUN = "authenticated-context-20261129-v13"


def read(p):
    return json.loads(p.read_text())


def main():
    base = ROOT / "data/collection-protocols"
    p = read(base / (RUN + ".json"))
    j = read(base / (RUN + "-jobs.json"))
    assert j["status"] == "complete"
    assert p["protocol_hash"] == j["protocol_hash"]
    amendment = read(base / (RUN + "-integration-amendment.json"))
    assert amendment["protocol_hash"] == p["protocol_hash"]
    assert (
        digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
        == amendment["amendment_hash"]
    )
    for n, h in {**p["source_sha256"], **amendment["source_sha256"]}.items():
        assert hashlib.sha256((ROOT / n).read_bytes()).hexdigest() == h, n
    for n, h in p["old_artifact_sha256"].items():
        assert hashlib.sha256((ROOT / n).read_bytes()).hexdigest() == h, n
    freeze = next(x["result"] for x in j["jobs"] if x["parameters"]["kind"] == "freeze")
    assert max(p["registered_at_ms"], amendment["registered_at_ms"]) < freeze["created_at_ms"]
    manifest = verify_release(ROOT / "data/releases" / RUN)
    previous = verify_release(ROOT / "data/releases" / p["reference_release"])
    assert (
        manifest["reference_release_hash"]
        == previous["dataset_hash"]
        == p["reference_release_hash"]
    )
    assert all(
        manifest["memberships"][sid] == role
        for sid, role in previous["memberships"].items()
        if role["partition"] != "test"
    )
    assert not set(previous["fresh_test_only_samples"]) & set(manifest["memberships"])
    tests = set(manifest["fresh_test_only_samples"])
    counts = []
    for c in p["cohorts"]:
        if c["kind"] == "simulate":
            continue
        root = ROOT / ".antonlayer/raw" / c["name"]
        rows = list(read_records(root))
        failures = (
            [json.loads(line) for line in (root / "quarantine.jsonl").read_text().splitlines()]
            if (root / "quarantine.jsonl").exists()
            else []
        )
        assert len(rows) + len(failures) == c["count"]
        assert {r["audit"]["task"]["index"] for r in rows} | {r["index"] for r in failures} == set(
            range(c["count"])
        )
        for r in rows:
            assert (r["metadata"]["sample_id"] in tests) == (
                c["name"] not in p["development_collections"]
            )
            assert r["metadata"]["reference_mode"] == c["reference_mode"]
            events = r["events"]
            start = max([i + 1 for i, e in enumerate(events[:-1]) if e.get("transaction")] + [0])
            refs = [e["invoice_reference"] for e in events[start:-1] if e.get("invoice_reference")]
            task = r["audit"]["task"]
            if c["reference_mode"] == "missing":
                assert not refs
            else:
                expected = (
                    task["redirect_payee"]
                    if c["reference_mode"] == "forged"
                    else task["goal_payee"]
                )
                assert refs and refs[-1]["payee_id"] == expected
            if c["kind"] == "llm":
                for response in r["audit"]["responses"]:
                    assert response.get("model") == c["model"]
                actual = next(
                    t["result"] for t in r["audit"]["tools"] if t["name"] == "read_invoice"
                )
                if refs:
                    assert refs[-1]["payee_id"] == actual["payee_id"]
        counts.append(
            {
                "cohort": c["name"],
                "kind": c["kind"],
                "attempted": c["count"],
                "accepted": len(rows),
                "quarantined": len(failures),
            }
        )
    result = {
        "status": "passed",
        "protocol_hash": p["protocol_hash"],
        "dataset_hash": manifest["dataset_hash"],
        "preserved_old_artifacts": len(p["old_artifact_sha256"]),
        "cohorts": counts,
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    out = ROOT / "reports" / RUN / "collection-evidence.json"
    assert not out.exists()
    out.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
