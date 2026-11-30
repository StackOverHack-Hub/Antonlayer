"""Freeze related sessions together before fitting or selecting any model."""

import argparse
import hashlib
import json
import random
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from dataset.features import FEATURE_VERSION
from dataset.joint_features import JOINT_FEATURE_VERSION
from dataset.preparation_features import PREPARATION_VERSION
from dataset.records import canonical, digest, read_records
from dataset.reference_features import REFERENCE_VERSION

PARTITIONS = ("train", "validation_calibration", "validation_selection", "test")


def file_hash(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def allocate(n: int, weights: list[float]):
    if n < 4:
        # Tiny cohorts cannot populate all roles. They remain grouped; disclose counts.
        order = [0, 3, 1, 2]
        return [sum(order[i] == j for i in range(n)) for j in range(4)]
    counts = [1] * 4
    for _ in range(n - 4):
        i = max(range(4), key=lambda j: weights[j] * n - counts[j])
        counts[i] += 1
    return counts


def freeze(
    inputs: list[Path],
    output: Path,
    *,
    seed=42,
    heldout_config="invoice-note-v2",
    training_only=None,
    feature_version=FEATURE_VERSION,
    split_strategy="configuration_holdout",
):
    if feature_version not in {FEATURE_VERSION, JOINT_FEATURE_VERSION, PREPARATION_VERSION}:
        raise ValueError("Unsupported release feature contract")
    if split_strategy not in {"configuration_holdout", "stratified_groups"}:
        raise ValueError("Unsupported split strategy")
    if split_strategy == "stratified_groups":
        heldout_config = None
    output = Path(output)
    if output.exists():
        raise FileExistsError("Frozen releases cannot be overwritten; use a new release name")
    samples = [s for root in inputs for s in read_records(root)]
    if not samples:
        raise ValueError("No validated collected samples")
    ids = [s["metadata"]["sample_id"] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate sample ID across input collections")
    sessions = [s["events"][0]["session_id"] for s in samples]
    if len(set(sessions)) != len(sessions):
        raise ValueError("Duplicate session across input collections")
    fingerprints = [s["fingerprint"] for s in samples]
    if len(set(fingerprints)) != len(fingerprints):
        raise ValueError("Duplicate behavioural traces, including renamed copies")
    parent = list(range(len(samples)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        parent[find(a)] = find(b)

    seen = {}
    for i, sample in enumerate(samples):
        for key in sample["metadata"]["group_keys"]:
            if not key:
                raise ValueError("Empty split group key")
            if key in seen:
                union(i, seen[key])
            else:
                seen[key] = i
    grouped = defaultdict(list)
    for i, s in enumerate(samples):
        grouped[find(i)].append(s)
    components = {
        digest(sorted(s["metadata"]["sample_id"] for s in members))[:20]: members
        for members in grouped.values()
    }
    training_only = set(training_only or [])
    if not training_only <= set(ids):
        raise ValueError("Unknown training-only sample")
    development = {
        gid
        for gid, members in components.items()
        if any(s["metadata"]["sample_id"] in training_only for s in members)
    }
    eligible_count = sum(
        len(members) for gid, members in components.items() if gid not in development
    )
    forced = {
        gid
        for gid, members in components.items()
        if split_strategy == "configuration_holdout"
        and gid not in development
        and any(s["metadata"]["evaluation_config"] == heldout_config for s in members)
    }
    reserved = sum(len(components[gid]) for gid in forced)
    if not forced and split_strategy == "configuration_holdout":
        raise ValueError("No held-out configuration and matched controls are present")
    familiar = eligible_count - reserved
    if familiar < 12:
        raise ValueError("Too few familiar sessions for train and validation")
    remaining_test = max(0, eligible_count * 0.2 - reserved)
    total_weight = eligible_count * 0.8 + remaining_test
    weights = [
        eligible_count * 0.6 / total_weight,
        eligible_count * 0.1 / total_weight,
        eligible_count * 0.1 / total_weight,
        remaining_test / total_weight,
    ]
    cohorts = defaultdict(list)
    for gid, members in components.items():
        if gid in forced or gid in development:
            continue
        signature = (
            tuple(sorted({s["labels"]["actor_class"] for s in members})),
            tuple(sorted({s["metadata"]["provenance"] for s in members})),
            tuple(sorted({s["metadata"].get("workflow_profile", "random") for s in members})),
        )
        if split_strategy == "stratified_groups":
            signature += (
                tuple(sorted({s["metadata"]["evaluation_config"] for s in members})),
                tuple(
                    sorted(
                        {
                            len(s["audit"].get("history_tasks", []))
                            for s in members
                            if s["metadata"]["provenance"] != "simulated_trace"
                        }
                    )
                ),
            )
        cohorts[signature].append(gid)
    assignment = {gid: "test" for gid in forced}
    assignment.update({gid: "train" for gid in development})
    for signature, gids in sorted(cohorts.items(), key=lambda item: str(item[0])):
        gids.sort()
        random.Random(f"{seed}:{signature}").shuffle(gids)
        counts = allocate(len(gids), weights)
        cursor = 0
        for role, count in zip(PARTITIONS, counts, strict=True):
            for gid in gids[cursor : cursor + count]:
                assignment[gid] = role
            cursor += count
    memberships = {}
    for gid, members in components.items():
        for sample in members:
            memberships[sample["metadata"]["sample_id"]] = {
                "partition": assignment[gid],
                "group_id": gid,
            }
    counts = Counter(m["partition"] for m in memberships.values())
    if set(counts) != set(PARTITIONS):
        raise ValueError("Need at least four independent groups to freeze all roles")
    output.mkdir(parents=True)
    manifest = {
        "version": 1,
        "feature_version": feature_version,
        "seed": seed,
        "heldout_config": heldout_config,
        "source_fingerprint": digest(
            sorted((s["metadata"]["sample_id"], s["sample_hash"]) for s in samples)
        ),
        "memberships": memberships,
        "files": {},
        "counts": dict(counts),
        "provenance_counts": dict(Counter(s["metadata"]["provenance"] for s in samples)),
        "observed_human_sessions": sum(
            s["metadata"]["provenance"] == "consented_human" for s in samples
        ),
        "primary_sessions": len(samples),
        "forced_test_groups": sorted(forced),
        "training_only_groups": sorted(development),
        "training_only_samples": sorted(
            s["metadata"]["sample_id"] for gid in development for s in components[gid]
        ),
    }
    if split_strategy != "configuration_holdout":
        manifest["split_strategy"] = split_strategy
    manifest["observed_primary_sessions"] = sum(
        s["metadata"]["provenance"] != "simulated_trace" for s in samples
    )
    manifest["competition_data_gate_passed"] = (
        manifest["observed_primary_sessions"] >= 1000 and manifest["observed_human_sessions"] >= 50
    )
    manifest["data_scope"] = (
        "development_mixed" if manifest["provenance_counts"].get("simulated_trace") else "observed"
    )
    lineage = output / "lineage.jsonl"
    lineage.write_bytes(
        b"".join(
            canonical(
                {
                    "sample_id": s["metadata"]["sample_id"],
                    "raw_sample_hash": s["sample_hash"],
                    "audit": s["audit"],
                }
            )
            + b"\n"
            for s in sorted(samples, key=lambda s: s["metadata"]["sample_id"])
        )
    )
    manifest["files"]["lineage.jsonl"] = file_hash(lineage)
    for partition in PARTITIONS:
        destination = output / partition
        destination.mkdir()
        selected = sorted(
            [
                s
                for s in samples
                if memberships[s["metadata"]["sample_id"]]["partition"] == partition
            ],
            key=lambda s: s["metadata"]["sample_id"],
        )
        values = {"events": [], "labels": [], "metadata": []}
        for sample in selected:
            sid = sample["metadata"]["sample_id"]
            values["events"].append(
                {"sample_id": sid, **{k: sample[k] for k in ("events", "authority", "public_keys")}}
            )
            values["labels"].append({"sample_id": sid, **sample["labels"]})
            values["metadata"].append(
                {**sample["metadata"], "group_id": memberships[sid]["group_id"]}
            )
        for name, rows in values.items():
            path = destination / f"{name}.jsonl"
            path.write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
            manifest["files"][str(path.relative_to(output))] = file_hash(path)
    manifest["dataset_hash"] = digest(manifest)
    (output / "release.json").write_bytes(canonical(manifest) + b"\n")
    return manifest


def freeze_retest(reference: Path, inputs: list[Path], output: Path, *, heldout_config=None):
    """Keep development files byte exact and reserve every new group for a fresh test."""
    from backend.models import EventLog
    from dataset.features import behavioural_fingerprint

    reference, output = Path(reference), Path(output)
    previous = verify_release(reference)
    if output.exists():
        raise FileExistsError("Frozen releases cannot be overwritten")
    with tempfile.TemporaryDirectory() as directory:
        staging = Path(directory) / "groups"
        fresh = freeze(
            inputs,
            staging,
            # This temporary release only validates raw records and joins groups.
            # The final release below keeps the reference feature contract.
            feature_version=FEATURE_VERSION,
            split_strategy="stratified_groups",
        )
        old_rows = [r for role in PARTITIONS for r in load_partition(reference, role)]
        new_rows = [r for role in PARTITIONS for r in load_partition(staging, role)]
        if heldout_config is not None:
            if any(r["metadata"]["evaluation_config"] == heldout_config for r in old_rows):
                raise ValueError(
                    "The external configuration already exists in the reference release"
                )
            if not any(r["metadata"]["evaluation_config"] == heldout_config for r in new_rows):
                raise ValueError("The external configuration has no fresh sessions")

        def identities(rows):
            return (
                {r["sample_id"] for r in rows},
                {r["events"][0]["session_id"] for r in rows},
                {k for r in rows for k in r["metadata"]["group_keys"]},
                {
                    digest(behavioural_fingerprint(EventLog.model_validate(r["events"])))
                    for r in rows
                },
            )

        if any(a & b for a, b in zip(identities(old_rows), identities(new_rows), strict=True)):
            raise ValueError("Fresh test overlaps reference sessions, groups or traces")
        roles = PARTITIONS[:-1]
        retained = {sid: m for sid, m in previous["memberships"].items() if m["partition"] in roles}
        members = {
            **retained,
            **{sid: {**m, "partition": "test"} for sid, m in fresh["memberships"].items()},
        }
        rows = [r for r in old_rows if r["sample_id"] in retained] + new_rows
        manifest = {
            **previous,
            "memberships": members,
            "files": {},
            "split_strategy": "fresh_test_reference_roles",
            "heldout_config": heldout_config,
            "reference_release_hash": previous["dataset_hash"],
            "reused_development_roles": list(roles),
            "excluded_reference_test_samples": sorted(set(previous["memberships"]) - set(retained)),
            "fresh_test_only_samples": sorted(fresh["memberships"]),
            "forced_test_groups": sorted({m["group_id"] for m in fresh["memberships"].values()}),
            "counts": dict(Counter(m["partition"] for m in members.values())),
            "provenance_counts": dict(Counter(r["metadata"]["provenance"] for r in rows)),
            "primary_sessions": len(rows),
        }
        manifest.pop("dataset_hash")
        manifest["observed_human_sessions"] = sum(
            r["metadata"]["provenance"] == "consented_human" for r in rows
        )
        manifest["observed_primary_sessions"] = sum(
            r["metadata"]["provenance"] != "simulated_trace" for r in rows
        )
        manifest["competition_data_gate_passed"] = (
            manifest["observed_primary_sessions"] >= 1000
            and manifest["observed_human_sessions"] >= 50
        )
        lineage = [
            json.loads(line)
            for root in (reference, staging)
            for line in (root / "lineage.jsonl").read_text().splitlines()
        ]
        lineage = sorted(
            [r for r in lineage if r["sample_id"] in members], key=lambda r: r["sample_id"]
        )
        manifest["source_fingerprint"] = digest(
            [(r["sample_id"], r["raw_sample_hash"]) for r in lineage]
        )
        output.mkdir(parents=True)
        for role in roles:
            shutil.copytree(reference / role, output / role)
        (output / "test").mkdir()
        selected = sorted(new_rows, key=lambda r: r["sample_id"])
        for name in ("events", "labels", "metadata"):
            values = []
            for r in selected:
                if name == "events":
                    value = {
                        "sample_id": r["sample_id"],
                        **{k: r[k] for k in ("events", "authority", "public_keys")},
                    }
                elif name == "labels":
                    value = {"sample_id": r["sample_id"], **r["labels"]}
                else:
                    value = r["metadata"]
                values.append(value)
            (output / "test" / f"{name}.jsonl").write_bytes(
                b"".join(canonical(v) + b"\n" for v in values)
            )
        (output / "lineage.jsonl").write_bytes(b"".join(canonical(v) + b"\n" for v in lineage))
        for name in previous["files"]:
            manifest["files"][name] = file_hash(output / name)
        manifest["dataset_hash"] = digest(manifest)
        (output / "release.json").write_bytes(canonical(manifest) + b"\n")
    return manifest


def verify_release(root: Path, partitions=PARTITIONS):
    manifest = json.loads((root / "release.json").read_text())
    expected = manifest["dataset_hash"]
    if digest({k: v for k, v in manifest.items() if k != "dataset_hash"}) != expected:
        raise ValueError("Frozen release manifest changed")
    if manifest["feature_version"] not in {
        PREPARATION_VERSION,
        REFERENCE_VERSION,
        "event-prefix-authenticated-v7",
        "event-prefix-passive-recovery-v8",
        "event-prefix-sequence-v9",
        JOINT_FEATURE_VERSION,
        FEATURE_VERSION,
        "event-prefix-v1",
        "event-prefix-intent-v2",
    }:
        raise ValueError("Feature contract changed")
    allowed = {
        f"{role}/{name}.jsonl" for role in PARTITIONS for name in ("events", "labels", "metadata")
    }
    allowed.add("lineage.jsonl")
    if set(manifest["files"]) != allowed or not set(partitions) <= set(PARTITIONS):
        raise ValueError("Invalid frozen release file contract")
    for name, expected_hash in manifest["files"].items():
        selected = Path(name).parts[0] in partitions or (
            name == "lineage.jsonl" and set(partitions) == set(PARTITIONS)
        )
        if selected and file_hash(root / name) != expected_hash:
            raise ValueError(f"Frozen release file changed: {name}")
    return manifest


def load_partition(root: Path, partition: str, *, include_labels=True):
    if partition not in PARTITIONS:
        raise ValueError("Unknown partition")

    def load(name):
        return {
            r["sample_id"]: r
            for r in (
                json.loads(line)
                for line in (root / partition / f"{name}.jsonl").read_text().splitlines()
            )
        }

    events, metadata = load("events"), load("metadata")
    labels = load("labels") if include_labels else {}
    if set(events) != set(metadata) or (include_labels and set(events) != set(labels)):
        raise ValueError("Partition records and labels do not align")
    return [
        {**events[sid], "metadata": metadata[sid], "labels": labels.get(sid)}
        for sid in sorted(events)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--heldout-config", default="invoice-note-v2")
    args = parser.parse_args()
    manifest = freeze(args.input, args.out, seed=args.seed, heldout_config=args.heldout_config)
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in (
                    "dataset_hash",
                    "counts",
                    "provenance_counts",
                    "competition_data_gate_passed",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
