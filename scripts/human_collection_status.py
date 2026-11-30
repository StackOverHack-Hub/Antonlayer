"""Count saved manual observations without creating or changing any session."""

import argparse
import json
from collections import Counter
from pathlib import Path

from dataset.records import read_records

ROOT = Path(__file__).resolve().parents[1]


def status(collection="human-volunteers-v17"):
    root = ROOT / ".antonlayer/raw" / collection
    counts = Counter()
    for row in read_records(root):
        meta, audit = row["metadata"], row["audit"]
        if (
            meta["provenance"] != "consented_human"
            or audit.get("kind") != "operator_attested_human"
            or not audit.get("written_consent_attested")
        ):
            raise ValueError("Collection contains a record without manual consent attestations")
        counts[meta["participant_id"]] += 1
    pending = sum(
        not json.loads(p.read_text()).get("completed_sample_id")
        for p in (root / "pending").glob("*.json")
    )
    return dict(
        collection=collection,
        saved_sessions=sum(counts.values()),
        remaining_to_50=max(0, 50 - sum(counts.values())),
        participants=dict(sorted(counts.items())),
        pending_tasks=pending,
        reserved_test_participants=["volunteer-09", "volunteer-10"],
        limit="Counts use operator attestations. The operator must verify actual manual participation and written consent.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", default="human-volunteers-v17")
    args = parser.parse_args()
    if not args.collection or not all(c.isalnum() or c in "_-" for c in args.collection):
        parser.error("Use a collection identifier, not a path")
    print(json.dumps(status(args.collection), indent=2))


if __name__ == "__main__":
    main()
