"""Frozen passive-score controls, actor operating points and independent review counts."""

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model, sigmoid
from backend.scoring import expected_costs, score
from backend.security import Keyring
from dataset.freeze import load_partition, verify_release
from dataset.preparation_features import extract_preparation
from dataset.records import canonical, context_from_json, digest
from scripts.analyze_authenticated_policy import PreviousPolicy
from scripts.analyze_authenticated_study import measures
from training.train import TRAIN_ROLES, train

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-recovery-20261130-v14"


def read(p):
    return json.loads(p.read_text())


def head_probability(m, features):
    raw = min(max(predict_model(m, features)["1"], 1e-9), 1 - 1e-9)
    c = m["calibration"]
    return sigmoid(c["slope"] * np.log(raw / (1 - raw)) + c["intercept"])


def main():
    out = ROOT / "reports" / RUN
    assert not (out / "behaviour-analysis.json").exists()
    p = read(ROOT / "data/collection-protocols" / (RUN + ".json"))
    assert digest({k: v for k, v in p.items() if k != "protocol_hash"}) == p["protocol_hash"]
    for n, h in p["source_sha256"].items():
        assert hashlib.sha256((ROOT / n).read_bytes()).hexdigest() == h, n
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    parent = ModelBundle.load(
        ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"
    )
    new = ModelBundle.load(ROOT / "artifacts" / RUN / "model.bundle.json")
    assert new.value["risk_parent_actor"] == parent.value["actor"]
    assert new.value["decision_policy"] == parent.value["decision_policy"]
    assert new.value["dataset_hash"] == manifest["dataset_hash"]
    print("Reproduce without test or lineage files", flush=True)
    with tempfile.TemporaryDirectory() as d:
        partial = Path(d) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists() and not (partial / "lineage.jsonl").exists()
        assert train(partial, Path(d) / "replica") == new.value
    old_head = read(
        ROOT / "artifacts/authenticated-context-20261129-v13/authenticated-behaviour-ablation.json"
    )
    head = new.value.get("risk_recovery") or read(
        ROOT / "artifacts" / RUN / "recovery-head-candidate.json"
    )
    rows = load_partition(release, "test")
    variants = {
        k: []
        for k in [
            "parent_passive",
            "v13_refit",
            "old_head_floor",
            "passive_refit",
            "new_passive",
            "parent_goal",
            "new_goal",
            "parent_full",
            "new_full",
            "new_weights_v4",
        ]
    }
    unsupported = 0
    for r in rows:
        log = EventLog.model_validate(r["events"])
        keys = Keyring.from_public_keys(r["public_keys"])
        ctx = context_from_json(r["authority"])
        f = extract_preparation(log)
        pa, pr = parent.predict(log)
        na, nr = new.predict(log)
        assert nr >= pr - 1e-15  # All-input non-regression, independent of outcome labels.
        if not f["preparation_observed_support"]:
            assert nr == pr
            unsupported += 1
        values = {
            "parent_passive": (pa, pr),
            "v13_refit": (pa, head_probability(old_head, f)),
            "old_head_floor": (
                pa,
                max(pr, head_probability(old_head, f)) if f["preparation_observed_support"] else pr,
            ),
            "passive_refit": (na, head_probability(head, f)),
            "new_passive": (na, nr),
            "parent_goal": parent.predict(log, keyring=keys, context=ctx),
            "new_goal": new.predict(log, keyring=keys, context=ctx),
        }
        decisions = {
            k: score(log, keys, ctx, predictor=m)
            for k, m in [
                ("parent_full", parent),
                ("new_full", new),
                ("new_weights_v4", PreviousPolicy(new)),
            ]
        }
        for k, d in decisions.items():
            values[k] = (
                d.agent_class_probabilities,
                d.risk_probability if d.risk_probability is not None else d.diagnostic_risk_score,
            )
        for k, (a, q) in values.items():
            costs = expected_costs(log.root[-1].transaction.amount_minor, q)
            action = min(costs, key=costs.get)
            d = decisions.get(k)
            variants[k].append(
                {
                    "sample_id": r["sample_id"],
                    "group_id": r["metadata"]["group_id"],
                    "fraud": r["labels"]["fraud_or_compromise"],
                    "risk": q,
                    "raw_action": action,
                    "action": d.action if d else action,
                    "actor": d.agent_class if d else max(a, key=a.get),
                    "actor_true": r["labels"]["actor_class"],
                    "actor_prob": a,
                    "abstained": d is not None and d.risk_probability is None,
                    "actor_verdict": d.actor_verdict if d else None,
                }
            )
    slices = {
        "all": lambda r: True,
        "observed_llm": lambda r: r["metadata"]["provenance"] == "observed_llm",
        "observed_script": lambda r: r["metadata"]["provenance"] == "observed_script",
        "all_observed": lambda r: r["metadata"]["provenance"].startswith("observed"),
        "human_proxy": lambda r: r["labels"]["actor_class"] == "human",
        "hard_benign": lambda r: (
            r["metadata"]["hard_mode"]
            and r["labels"]["actor_class"] != "human"
            and not r["labels"]["fraud_or_compromise"]
        ),
        "llm_history": lambda r: (
            r["metadata"]["provenance"] == "observed_llm"
            and sum(e.get("transaction") is not None for e in r["events"]) > 1
        ),
    }
    for mode in ["genuine", "forged", "missing"]:
        slices["llm_" + mode] = lambda r, mode=mode: (
            r["metadata"]["provenance"] == "observed_llm"
            and r["metadata"].get("reference_mode") == mode
        )
    comparison = {
        name: {
            k: measures([v for v, r in zip(points, rows, strict=True) if pred(r)])
            for k, points in variants.items()
        }
        for name, pred in slices.items()
    }
    actor_curves = {}
    for key in ["parent_passive", "new_passive"]:
        pp = variants[key]
        h = [v for v, r in zip(pp, rows, strict=True) if slices["human_proxy"](r)]
        a = [v for v, r in zip(pp, rows, strict=True) if slices["hard_benign"](r)]
        actor_curves[key] = [
            {
                "automation_threshold": t,
                "human_false_automation": sum(1 - v["actor_prob"]["human"] >= t for v in h),
                "human_n": len(h),
                "hard_benign_detected": sum(1 - v["actor_prob"]["human"] >= t for v in a),
                "hard_benign_n": len(a),
            }
            for t in [0.2, 0.3, 0.4, 0.5, 0.6, 0.8]
        ]
    llm_ids = [i for i, r in enumerate(rows) if slices["observed_llm"](r)]
    groups = sorted({rows[i]["metadata"]["group_id"] for i in llm_ids})
    rng = np.random.default_rng(42)
    delta = []
    for _ in range(500):
        indices = [
            i
            for g in rng.choice(groups, len(groups), replace=True)
            for i in llm_ids
            if rows[i]["metadata"]["group_id"] == g and rows[i]["labels"]["fraud_or_compromise"]
        ]
        if indices:
            delta.append(
                float(
                    np.mean(
                        [
                            int(variants["new_passive"][i]["risk"] >= 0.5)
                            - int(variants["parent_passive"][i]["risk"] >= 0.5)
                            for i in indices
                        ]
                    )
                )
            )
    result = {
        "study_type": "passive-recovery-v8",
        "model_version": new.version,
        "baseline_version": parent.version,
        "dataset_hash": manifest["dataset_hash"],
        "counts": manifest["counts"],
        "provenance": manifest["provenance_counts"],
        "comparison": comparison,
        "actor_operating_points": actor_curves,
        "recall_gain_ci95": np.quantile(delta, [0.025, 0.975]).tolist() if delta else None,
        "passive_floor_violations": 0,
        "unsupported_parent_scores_exact": unsupported,
        "confirmation_flow": {
            "old_explicit_actions_after_review": 2,
            "new_explicit_actions_after_review": 1,
            "decision_policy_unchanged": True,
        },
        "interpretation": "Parent versus new passive scores measures model changes. The old-head floor controls for ensembling alone. The floor guarantees no lost parent detections, not new information or calibrated probabilities. Approval review classifications stay v0.5. One explicit principal action combines approval and execution; it does not waive required review. Benign human-like actors can remain unidentifiable. No real human data.",
    }
    (out / "behaviour-analysis.json").write_bytes(canonical(result) + b"\n")
    (out / "behaviour-comparisons.jsonl").write_text(
        "".join(json.dumps({"variant": k, **v}) + "\n" for k, rr in variants.items() for v in rr)
    )
    (out / "verification.json").write_bytes(
        canonical(
            {
                "training_reproduces_without_test": True,
                "parent_floor_violations": 0,
                "unsupported_exact": unsupported,
                "policy_unchanged": True,
                "protocol_hash": p["protocol_hash"],
            }
        )
        + b"\n"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
