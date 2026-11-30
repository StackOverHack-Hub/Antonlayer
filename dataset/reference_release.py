"""Augment development telemetry from recorded tool reads; reserve new test groups."""

import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from backend.models import EventLog
from dataset.features import behavioural_fingerprint
from dataset.freeze import PARTITIONS, file_hash, load_partition, verify_release
from dataset.records import canonical, digest, read_records
from dataset.reference_features import REFERENCE_VERSION, materialize_reference


def freeze_reference(
    reference: Path,
    development: list[Path],
    test: list[Path],
    output: Path,
    *,
    seed=42,
    feature_version=REFERENCE_VERSION,
    heldout_config=None,
):
    reference, output = Path(reference), Path(output)
    previous = verify_release(reference)
    if output.exists():
        raise FileExistsError("Frozen releases cannot be overwritten")
    old = [r for role in PARTITIONS for r in load_partition(reference, role)]
    lineage = {
        r["sample_id"]: r
        for r in map(json.loads, (reference / "lineage.jsonl").read_text().splitlines())
    }
    fresh = []
    for purpose, roots in [("development", development), ("test", test)]:
        for root in roots:
            for r in read_records(root):
                r = {**r, "sample_id": r["metadata"]["sample_id"], "purpose": purpose}
                fresh.append(r)
    if not fresh or not development or not test:
        raise ValueError("Need development and test inputs")

    def identities(rows):
        return (
            {r["sample_id"] for r in rows},
            {r["events"][0]["session_id"] for r in rows},
            {k for r in rows for k in r["metadata"]["group_keys"]},
            {digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in rows},
        )

    new_identity = identities(fresh)
    if any(a & b for a, b in zip(identities(old), new_identity, strict=True)):
        raise ValueError("New collection overlaps the reference release")
    if any(len(v) != len(fresh) for v in (new_identity[0], new_identity[1], new_identity[3])):
        raise ValueError("Duplicate new samples, sessions or behavioural traces")
    parent = list(range(len(fresh)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, r in enumerate(fresh):
        for key in r["metadata"]["group_keys"]:
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    components = defaultdict(list)
    for i, r in enumerate(fresh):
        components[find(i)].append(r)
    cohorts = defaultdict(list)
    memberships = {}
    for rr in components.values():
        if len({r["purpose"] for r in rr}) != 1:
            raise ValueError("Linked development/test groups overlap")
        gid = digest(sorted(r["sample_id"] for r in rr))[:20]
        if rr[0]["purpose"] == "test":
            for r in rr:
                memberships[r["sample_id"]] = {"partition": "test", "group_id": gid}
        else:
            signature = tuple(
                sorted(
                    {
                        (
                            r["metadata"]["provenance"],
                            r["metadata"].get("workflow_profile", "random"),
                        )
                        for r in rr
                    }
                )
            )
            cohorts[signature].append((gid, rr))
    cycle = ["train", "validation_calibration", "train", "validation_selection"]
    for signature, groups in sorted(cohorts.items()):
        groups.sort(key=lambda x: x[0])
        random.Random(f"{seed}:{signature}").shuffle(groups)
        for i, (gid, rr) in enumerate(groups):
            for r in rr:
                memberships[r["sample_id"]] = {"partition": cycle[i % 4], "group_id": gid}
    retained = [r for r in old if previous["memberships"][r["sample_id"]]["partition"] != "test"]
    memberships.update({r["sample_id"]: previous["memberships"][r["sample_id"]] for r in retained})
    rows = retained + fresh
    if heldout_config and any(
        r["metadata"]["evaluation_config"] == heldout_config
        and memberships[r["sample_id"]]["partition"] != "test"
        for r in rows
    ):
        raise ValueError("Held-out configuration appears in development")
    new_lineage = []
    backfilled = 0
    backfilled_sessions = 0
    for r in rows:
        sid = r["sample_id"]
        source = (
            lineage[sid]
            if sid in lineage
            else {"sample_id": sid, "raw_sample_hash": r["sample_hash"], "audit": r["audit"]}
        )
        count = 0
        if r["metadata"].get("reference_mode", "recorded") == "recorded":
            r["events"], count = materialize_reference(r["events"], source["audit"])
        backfilled += count
        backfilled_sessions += bool(count)
        r["metadata"] = {**r["metadata"], "group_id": memberships[sid]["group_id"]}
        new_lineage.append(
            {
                **source,
                "derived_event_hash": digest(r["events"]),
                "reference_materialized_events": count,
            }
        )
    manifest = {
        k: v
        for k, v in previous.items()
        if k
        not in {
            "dataset_hash",
            "files",
            "memberships",
            "reference_release_hash",
            "fresh_test_only_samples",
            "excluded_reference_test_samples",
            "reused_development_roles",
        }
    }
    manifest.update(
        feature_version=feature_version,
        split_strategy="reference_augmented_fresh_test",
        seed=seed,
        heldout_config=heldout_config,
        memberships=memberships,
        files={},
        reference_release_hash=previous["dataset_hash"],
        reused_development_roles=list(PARTITIONS[:-1]),
        original_development_memberships_hash=digest(
            {r["sample_id"]: previous["memberships"][r["sample_id"]] for r in retained}
        ),
        fresh_development_samples=sorted(
            r["sample_id"] for r in fresh if r["purpose"] == "development"
        ),
        fresh_test_only_samples=sorted(r["sample_id"] for r in fresh if r["purpose"] == "test"),
        excluded_reference_test_samples=sorted(
            sid for sid, m in previous["memberships"].items() if m["partition"] == "test"
        ),
        reference_backfill={
            "events": backfilled,
            "sessions": backfilled_sessions,
            "source_sha256": hashlib.sha256(
                Path(__file__).with_name("reference_features.py").read_bytes()
            ).hexdigest(),
        },
        primary_sessions=len(rows),
        counts=dict(Counter(m["partition"] for m in memberships.values())),
        provenance_counts=dict(Counter(r["metadata"]["provenance"] for r in rows)),
        forced_test_groups=sorted(
            {m["group_id"] for m in memberships.values() if m["partition"] == "test"}
        ),
        source_fingerprint=digest(
            sorted(
                (r["sample_id"], r["raw_sample_hash"], r["derived_event_hash"]) for r in new_lineage
            )
        ),
    )
    manifest["observed_primary_sessions"] = sum(
        r["metadata"]["provenance"] != "simulated_trace" for r in rows
    )
    manifest["observed_human_sessions"] = sum(
        r["metadata"]["provenance"] == "consented_human" for r in rows
    )
    manifest["competition_data_gate_passed"] = (
        manifest["observed_primary_sessions"] >= 1000 and manifest["observed_human_sessions"] >= 50
    )
    output.mkdir(parents=True)
    (output / "lineage.jsonl").write_bytes(
        b"".join(canonical(r) + b"\n" for r in sorted(new_lineage, key=lambda x: x["sample_id"]))
    )
    manifest["files"]["lineage.jsonl"] = file_hash(output / "lineage.jsonl")
    for role in PARTITIONS:
        (output / role).mkdir()
        selected = sorted(
            [r for r in rows if memberships[r["sample_id"]]["partition"] == role],
            key=lambda r: r["sample_id"],
        )
        for name in ["events", "labels", "metadata"]:
            values = []
            for r in selected:
                if name == "events":
                    v = {
                        "sample_id": r["sample_id"],
                        **{k: r[k] for k in ["events", "authority", "public_keys"]},
                    }
                elif name == "labels":
                    v = {"sample_id": r["sample_id"], **r["labels"]}
                else:
                    v = r["metadata"]
                values.append(v)
            path = output / role / f"{name}.jsonl"
            path.write_bytes(b"".join(canonical(v) + b"\n" for v in values))
            manifest["files"][str(path.relative_to(output))] = file_hash(path)
    manifest["dataset_hash"] = digest(manifest)
    (output / "release.json").write_bytes(canonical(manifest) + b"\n")
    return manifest
