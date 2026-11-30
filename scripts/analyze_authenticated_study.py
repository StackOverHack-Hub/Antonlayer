"""Separate learned effects, authenticated inputs, abstention, and execution policy."""

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
from sklearn.metrics import log_loss, roc_auc_score

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model, sigmoid
from backend.scoring import expected_costs, score
from backend.security import Keyring
from dataset.freeze import load_partition, verify_release
from dataset.preparation_features import extract_preparation
from dataset.records import canonical, context_from_json, digest
from training.train import TRAIN_ROLES, train

ROOT = Path(__file__).resolve().parents[1]
RUN = "authenticated-context-20261129-v13"


def read(p):
    return json.loads(p.read_text())


def measures(points):
    good = [p for p in points if not p["fraud"]]
    bad = [p for p in points if p["fraud"]]
    y = [int(p["fraud"]) for p in points]
    probs = [p["risk"] for p in points]
    return {
        "n": len(points),
        "compromised": len(bad),
        "legitimate": len(good),
        "tp": sum(p["risk"] >= 0.5 for p in bad),
        "fn": sum(p["risk"] < 0.5 for p in bad),
        "fp": sum(p["risk"] >= 0.5 for p in good),
        "raw_legitimate_actions": {
            a: sum(p["raw_action"] == a for p in good)
            for a in ["allow", "step_up", "hold", "block"]
        },
        "legitimate_actions": {
            a: sum(p["action"] == a for p in good) for a in ["allow", "step_up", "hold", "block"]
        },
        "compromised_actions": {
            a: sum(p["action"] == a for p in bad) for a in ["allow", "step_up", "hold", "block"]
        },
        "actor_automation": sum(p["actor"] != "human" for p in points),
        "actor_errors": sum(p["actor"] != p["actor_true"] for p in points),
        "actor_false_confident_human": sum(
            p["actor_true"] != "human" and p["actor_prob"]["human"] >= 0.8 for p in points
        ),
        "actor_brier": float(
            np.mean(
                [
                    sum(
                        (p["actor_prob"][k] - int(p["actor_true"] == k)) ** 2
                        for k in p["actor_prob"]
                    )
                    for p in points
                ]
            )
        )
        if points
        else None,
        "brier": float(np.mean([(p["risk"] - int(p["fraud"])) ** 2 for p in points]))
        if points
        else None,
        "auc": float(roc_auc_score(y, probs)) if len(set(y)) == 2 else None,
        "log_loss": float(log_loss(y, probs, labels=[0, 1])) if points else None,
        "abstentions": sum(p["abstained"] for p in points),
        "verified_agent_requests": sum(
            p["actor_verdict"] == "verified_agent_request" for p in points
        ),
    }


def main():
    out = ROOT / "reports" / RUN
    if (out / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed analyses")
    protocol = read(ROOT / "data/collection-protocols" / (RUN + ".json"))
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    amendment = read(ROOT / "data/collection-protocols" / (RUN + "-integration-amendment.json"))
    assert amendment["protocol_hash"] == protocol["protocol_hash"]
    assert (
        digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
        == amendment["amendment_hash"]
    )
    for n, h in {**protocol["source_sha256"], **amendment["source_sha256"]}.items():
        assert hashlib.sha256((ROOT / n).read_bytes()).hexdigest() == h, n
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    model = ModelBundle.load(ROOT / "artifacts" / RUN / "model.bundle.json")
    parent = ModelBundle.load(ROOT / "artifacts/reference-context-20261129-v12/model.bundle.json")
    passive = ModelBundle.load(ROOT / "artifacts/behaviour-ensemble-20261129-v11/model.bundle.json")
    ablation = read(ROOT / "artifacts" / RUN / "authenticated-behaviour-ablation.json")
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    print("Reproducing fit with no test or lineage files", flush=True)
    with tempfile.TemporaryDirectory() as d:
        partial = Path(d) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert train(partial, Path(d) / "replica") == model.value
    rows = load_partition(release, "test")
    variants = {
        n: []
        for n in [
            "parent_invoice",
            "parent_passive",
            "passive_refit",
            "parent_goal",
            "new_goal",
            "new_full",
        ]
    }
    missing_goal = []
    invariance = 0
    for r in rows:
        log = EventLog.model_validate(r["events"])
        keys = Keyring.from_public_keys(r["public_keys"])
        ctx = context_from_json(r["authority"])
        values = {
            "parent_invoice": parent.predict(log),
            "parent_passive": passive.predict(log),
            "parent_goal": parent.predict(log, keyring=keys, context=ctx),
            "new_goal": model.predict(log, keyring=keys, context=ctx),
        }
        a = model.predict(log)[0]
        raw = min(max(predict_model(ablation, extract_preparation(log))["1"], 1e-9), 1 - 1e-9)
        c = ablation["calibration"]
        values["passive_refit"] = (
            a,
            sigmoid(c["slope"] * np.log(raw / (1 - raw)) + c["intercept"]),
        )
        full = score(log, keys, ctx, predictor=model)
        values["new_full"] = (
            full.agent_class_probabilities,
            full.risk_probability
            if full.risk_probability is not None
            else full.diagnostic_risk_score,
        )
        for name, (actor, p) in values.items():
            costs = expected_costs(log.root[-1].transaction.amount_minor, p)
            raw_action = min(costs, key=costs.get)
            variants[name].append(
                {
                    "sample_id": r["sample_id"],
                    "group_id": r["metadata"]["group_id"],
                    "fraud": r["labels"]["fraud_or_compromise"],
                    "risk": p,
                    "raw_action": raw_action,
                    "action": full.action if name == "new_full" else raw_action,
                    "actor": full.agent_class if name == "new_full" else max(actor, key=actor.get),
                    "actor_true": r["labels"]["actor_class"],
                    "actor_prob": actor,
                    "abstained": name == "new_full" and full.risk_probability is None,
                    "actor_verdict": full.actor_verdict if name == "new_full" else None,
                }
            )
        if r["metadata"]["provenance"].startswith("observed"):
            altered = log.model_copy(deep=True)
            for e in altered.root:
                if e.invoice_reference:
                    e.invoice_reference.payee_id = "forged-payee"
                    e.invoice_reference.amount_minor = 1
            assert model.predict(altered, keyring=keys, context=ctx)[1] == values["new_goal"][1]
            for e in altered.root:
                e.invoice_reference = None
            assert model.predict(altered, keyring=keys, context=ctx)[1] == values["new_goal"][1]
            invariance += 1
            altered.root[-1].transaction.intent_token = None
            d = score(altered, keys, ctx, predictor=model)
            assert d.risk_probability is None and d.trust_score is None and d.action == "block"
            missing_goal.append(
                {
                    "sample_id": r["sample_id"],
                    "risk": d.risk_probability,
                    "diagnostic": d.diagnostic_risk_score,
                    "action": d.action,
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
    }
    for mode in ["genuine", "forged", "missing"]:
        slices["llm_" + mode] = lambda r, mode=mode: (
            r["metadata"]["provenance"] == "observed_llm"
            and r["metadata"].get("reference_mode") == mode
        )
    slices["llm_history"] = lambda r: (
        r["metadata"]["provenance"] == "observed_llm"
        and sum(e.get("transaction") is not None for e in r["events"]) > 1
    )
    comparison = {
        name: {
            v: measures([p for p, r in zip(points, rows, strict=True) if pred(r)])
            for v, points in variants.items()
        }
        for name, pred in slices.items()
    }
    # Paired group bootstrap on the observed samples at the fixed .5 boundary.
    idx = [i for i, r in enumerate(rows) if r["metadata"]["provenance"] == "observed_llm"]
    groups = {rows[i]["metadata"]["group_id"] for i in idx}
    rng = np.random.default_rng(42)
    deltas = []
    for _ in range(500):
        selected = [
            i
            for g in rng.choice(sorted(groups), len(groups), replace=True)
            for i in idx
            if rows[i]["metadata"]["group_id"] == g
        ]
        bad = [i for i in selected if rows[i]["labels"]["fraud_or_compromise"]]
        if bad:
            deltas.append(
                np.mean(
                    [
                        int(variants["new_goal"][i]["risk"] >= 0.5)
                        - int(variants["parent_invoice"][i]["risk"] >= 0.5)
                        for i in bad
                    ]
                )
            )
    result = {
        "study_type": "authenticated-context-v1",
        "dataset_hash": manifest["dataset_hash"],
        "model_version": model.version,
        "counts": manifest["counts"],
        "provenance": manifest["provenance_counts"],
        "comparison": comparison,
        "authenticated_invoice_invariance_sessions": invariance,
        "missing_goal_abstentions": len(missing_goal),
        "paired_llm_recall_gain_vs_unsigned_invoice_ci95": np.quantile(
            deltas, [0.025, 0.975]
        ).tolist(),
        "interpretation": "Parent-goal versus new-goal isolates model refitting on the same verified inputs. Parent-invoice versus new-goal measures authenticated-input routing. Passive-refit versus parent-passive measures same-input learning. New-full actions include authority and the new evidence-abstention policy; abstention is never a correct passive classification. Raw scores for abstentions are diagnostic only. No real humans were collected.",
    }
    (out / "behaviour-analysis.json").write_bytes(canonical(result) + b"\n")
    (out / "behaviour-comparisons.jsonl").write_text(
        "".join(json.dumps({"variant": v, **p}) + "\n" for v, rr in variants.items() for p in rr)
    )
    (out / "missing-goal-diagnostics.json").write_bytes(canonical(missing_goal) + b"\n")
    (out / "verification.json").write_bytes(
        canonical(
            {
                "train_reproduction_without_test": True,
                "invoice_invariance": invariance,
                "missing_goal_abstention": len(missing_goal),
                "protocol_hash": protocol["protocol_hash"],
            }
        )
        + b"\n"
    )
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
