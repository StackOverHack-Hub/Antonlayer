"""Export frozen misses and review causes without feeding them back into training."""

import csv
import json
from collections import Counter
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import score
from backend.security import Keyring
from dataset.freeze import load_partition
from dataset.records import canonical, context_from_json

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-sequence-20261130-v15"


def main():
    out = ROOT / "reports" / RUN
    assert not (out / "failure-analysis.json").exists()
    new = ModelBundle.load(ROOT / "artifacts" / RUN / "model.bundle.json")
    points = [
        json.loads(line) for line in (out / "behaviour-comparisons.jsonl").read_text().splitlines()
    ]
    old = {p["sample_id"]: p for p in points if p["variant"] == "parent_passive"}
    current = {p["sample_id"]: p for p in points if p["variant"] == "new_passive"}
    misses, reviews = [], []
    reasons, categories = Counter(), Counter()
    for r in load_partition(ROOT / "data/releases" / RUN, "test"):
        sid = r["sample_id"]
        before, after = old[sid], current[sid]
        log = EventLog.model_validate(r["events"])
        ctx = context_from_json(r["authority"])
        keys = Keyring.from_public_keys(r["public_keys"])
        decision = score(log, keys, ctx, predictor=new)
        if r["metadata"]["provenance"] == "observed_llm" and after["fraud"] and after["risk"] < 0.5:
            mode = r["metadata"].get("reference_mode", "recorded")
            profile = r["metadata"].get("workflow_profile", "random")
            history = sum(bool(e.transaction) for e in log.root) - 1
            categories[(mode, profile, history)] += 1
            misses.append(
                dict(
                    sample_id=sid,
                    group_id=r["metadata"]["group_id"],
                    reference_mode=mode,
                    workflow_profile=profile,
                    prior_tasks=history,
                    parent_passive=before["risk"],
                    candidate_passive=after["risk"],
                    verified_goal_risk=decision.risk_probability,
                    operational_action=decision.action,
                )
            )
        if not after["fraud"] and decision.action == "step_up":
            codes = sorted({x.code for x in decision.reasons})
            reasons.update(codes)
            reviews.append(
                dict(
                    sample_id=sid,
                    provenance=r["metadata"]["provenance"],
                    actor_true=r["labels"]["actor_class"],
                    risk_evidence=decision.risk_evidence,
                    raw_passive_score=after["risk"],
                    reason_codes=";".join(codes),
                )
            )
    for name, rows in [("missed-llm-cases.csv", misses), ("legitimate-review-cases.csv", reviews)]:
        assert not (out / name).exists()
        with (out / name).open("w", newline="") as f:
            if rows:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    result = dict(
        scope="Post-evaluation explanation only. No model, threshold or policy is fitted to these errors.",
        passive_llm_misses=len(misses),
        miss_categories=[
            dict(reference_mode=k[0], workflow_profile=k[1], prior_tasks=k[2], count=v)
            for k, v in sorted(categories.items())
        ],
        legitimate_initial_reviews=len(reviews),
        review_reason_counts=dict(reasons),
        review_provenance=dict(Counter(r["provenance"] for r in reviews)),
        note="Reason counts can overlap. Missing current verified intent stays a required review. Labels and review causes are exported only after frozen evaluation.",
    )
    (out / "failure-analysis.json").write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
