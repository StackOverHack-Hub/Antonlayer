"""Recover passive recall with a parent floor. Fit only development roles."""

import hashlib
import json
import math
from collections import Counter
from copy import deepcopy
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from threadpoolctl import threadpool_limits

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.security import Keyring
from dataset.features import RISK_FEATURES
from dataset.freeze import load_partition, verify_release
from dataset.preparation_features import ACTOR_LOGIT_FEATURES, PREPARATION_FEATURES
from dataset.records import canonical, context_from_json, digest
from dataset.reference_features import RECOVERY_VERSION, extract_reference
from training.joint import calibrated, fit_joint, matrix, probabilities
from training.preparation import actor_measures, actor_probabilities
from training.reference import fit_risk, measures
from training.train import TRAIN_ROLES, calibration_scores

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"


def passive_scores(parent, rows):
    return [parent.predict(EventLog.model_validate(r["events"]))[1] for r in rows]


def actor_summary(model, cal, rows):
    p = actor_probabilities(model, cal, rows)
    result = actor_measures(p, rows)
    indices = [
        i
        for i, r in enumerate(rows)
        if r["metadata"]["hard_mode"]
        and r["labels"]["actor_class"] != "human"
        and not r["labels"]["fraud_or_compromise"]
    ]
    result["hard_benign_automation"] = sum(max(p[i], key=p[i].get) != "human" for i in indices)
    return result


def temperature(model, rows):
    raw = probabilities(model, rows)
    labels = ["human", "llm_agent", "scripted_bot"]

    def objective(t):
        z = np.array([[math.log(max(p[k], 1e-9)) / t for k in labels] for p in raw])
        z -= z.max(axis=1, keepdims=True)
        q = np.exp(z)
        q /= q.sum(axis=1, keepdims=True)
        return log_loss([r["labels"]["actor_class"] for r in rows], q, labels=labels)

    t = float(minimize_scalar(objective, bounds=(0.5, 8), method="bounded").x)
    return {
        "kind": "logistic",
        "features": ACTOR_LOGIT_FEATURES,
        "classes": labels,
        "mean": [0.0, 0.0, 0.0],
        "scale": [1.0, 1.0, 1.0],
        "coef": [[float(i == j) / t for j in range(3)] for i in range(3)],
        "intercept": [0.0, 0.0, 0.0],
    }


def train_recovery(dataset, output, *, seed=42):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Preserve trained artifacts")
    manifest = verify_release(dataset, TRAIN_ROLES)
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
    keys = {}
    for rr in rows.values():
        for r in rr:
            kid = digest(r["public_keys"])
            if kid not in keys:
                keys[kid] = Keyring.from_public_keys(r["public_keys"])
            r["_feature_cache"] = extract_reference(
                EventLog.model_validate(r["events"]),
                keyring=keys[kid],
                context=context_from_json(r["authority"]),
            )
    parent = ModelBundle.load(PARENT)
    observed = {
        role: [r for r in rr if r["metadata"]["provenance"].startswith("observed")]
        for role, rr in rows.items()
    }
    trusted = {
        role: [
            r
            for r in rr
            if r["_feature_cache"]["task_intent_matched"]
            or r["_feature_cache"]["task_intent_mismatch"]
        ]
        for role, rr in observed.items()
    }
    sel = observed["validation_selection"]
    old = passive_scores(parent, sel)
    base = measures(old, sel)
    entries = [{"kind": "parent", "passes_guards": True, **base}]
    heads = {}
    # Equalize source/workflow/outcome contribution before the declared positive-cost sweep.
    strata = Counter(
        (
            r["metadata"]["provenance"],
            r["metadata"].get("workflow_profile", "random"),
            r["labels"]["fraud_or_compromise"],
        )
        for r in observed["train"]
    )
    balanced = np.array(
        [
            len(observed["train"])
            / (
                len(strata)
                * strata[
                    (
                        r["metadata"]["provenance"],
                        r["metadata"].get("workflow_profile", "random"),
                        r["labels"]["fraud_or_compromise"],
                    )
                ]
            )
            for r in observed["train"]
        ]
    )
    goals, goal_entries = {}, []
    actor_models = {"parent": (parent.value["actor"], parent.value.get("actor_calibration"))}
    actor_base = actor_summary(*actor_models["parent"], rows["validation_selection"])
    actor_entries = [{"kind": "parent", **actor_base}]
    with threadpool_limits(1):
        for kind in ["logistic", "forest", "extra"]:
            for pos_weight in [1.0, 2.0, 4.0]:
                weights = balanced * np.array(
                    [
                        pos_weight if r["labels"]["fraud_or_compromise"] else 1.0
                        for r in observed["train"]
                    ]
                )
                m = fit_joint(
                    kind,
                    matrix(observed["train"], PREPARATION_FEATURES),
                    np.array([int(r["labels"]["fraud_or_compromise"]) for r in observed["train"]]),
                    PREPARATION_FEATURES,
                    seed,
                    weights=weights,
                )
                raw = [p["1"] for p in probabilities(m, observed["validation_calibration"])]
                cal = LogisticRegression(C=1, max_iter=1000, random_state=seed).fit(
                    calibration_scores(raw),
                    [
                        int(r["labels"]["fraud_or_compromise"])
                        for r in observed["validation_calibration"]
                    ],
                )
                m["calibration"] = {
                    "method": "heldout_sigmoid",
                    "slope": float(cal.coef_[0, 0]),
                    "intercept": float(cal.intercept_[0]),
                    "samples": len(raw),
                }
                for penalty in [0.0, 0.5, 1.0, 2.0, 3.0, 4.0]:
                    h = deepcopy(m)
                    h["calibration"]["intercept"] -= penalty
                    key = f"{kind}-positive{pos_weight:g}-penalty{penalty:g}"
                    heads[key] = h
                    q = calibrated(h, sel)
                    combined = [
                        max(p, v) if r["_feature_cache"]["preparation_observed_support"] else p
                        for p, v, r in zip(old, q, sel, strict=True)
                    ]
                    met = measures(combined, sel)
                    passes = all(
                        met[k]["tp"] >= base[k]["tp"]
                        and met[k]["fp"] <= base[k]["fp"]
                        and met[k]["holds"] + met[k]["blocks"]
                        <= base[k]["holds"] + base[k]["blocks"]
                        and met[k]["blocks"] <= base[k]["blocks"]
                        for k in ["all", "llm", "llm_history"]
                    )
                    entries.append({"kind": key, "passes_guards": passes, **met})
            gm = fit_risk(kind, RISK_FEATURES, trusted, seed)
            goals[kind] = gm
            goal_entries.append(
                {
                    "kind": kind,
                    **measures(
                        calibrated(gm, trusted["validation_selection"]),
                        trusted["validation_selection"],
                    ),
                }
            )
        for kind in ["logistic", "extra"]:
            for hard_weight in [1.0, 2.0]:
                weights = np.array(
                    [
                        hard_weight
                        if r["metadata"]["hard_mode"]
                        and r["labels"]["actor_class"] != "human"
                        and not r["labels"]["fraud_or_compromise"]
                        else 1.0
                        for r in rows["train"]
                    ]
                )
                m = fit_joint(
                    kind,
                    matrix(rows["train"], PREPARATION_FEATURES),
                    np.array([r["labels"]["actor_class"] for r in rows["train"]]),
                    PREPARATION_FEATURES,
                    seed,
                    weights=weights,
                    actor=True,
                )
                cal = temperature(m, rows["validation_calibration"])
                key = f"{kind}-hardweight{hard_weight:g}"
                actor_models[key] = (m, cal)
                actor_entries.append(
                    {"kind": key, **actor_summary(m, cal, rows["validation_selection"])}
                )
    eligible = [e for e in entries if e["passes_guards"]]
    chosen = min(
        eligible, key=lambda e: (-e["llm"]["tp"], -e["llm_history"]["tp"], e["all"]["log_loss"])
    )["kind"]
    goal_choice = min(
        goal_entries, key=lambda e: (-e["llm"]["tp"], e["all"]["fp"], e["all"]["log_loss"])
    )["kind"]
    actor_ok = [
        e
        for e in actor_entries
        if e["human_recall"] >= actor_base["human_recall"]
        and e["observed_automation_recall"] >= actor_base["observed_automation_recall"]
        and e["benign_hard_confident_human_rate"] <= actor_base["benign_hard_confident_human_rate"]
        and e["hard_benign_automation"] >= actor_base["hard_benign_automation"]
    ]
    actor_choice = min(actor_ok, key=lambda e: (-e["hard_benign_automation"], e["log_loss"]))[
        "kind"
    ]
    # Preserve the parent's raw actor used for legacy risk routing even if actor refitting wins.
    b = deepcopy(parent.value)
    b.update(
        feature_version=RECOVERY_VERSION,
        dataset_hash=manifest["dataset_hash"],
        risk=goals[goal_choice],
        actor=actor_models[actor_choice][0],
        actor_calibration=actor_models[actor_choice][1],
        risk_parent_actor=deepcopy(parent.value["actor"]),
        risk_recovery_mode="parent_floor",
        recovery_parent_bundle_hash=parent.value["bundle_hash"],
        training_membership_hash=digest(
            {r["sample_id"]: role for role, rr in rows.items() for r in rr}
        ),
        recovery_role_counts={role: len(rr) for role, rr in observed.items()},
        authenticated_role_counts={role: len(rr) for role, rr in trusted.items()},
        actor_selection_rule="Selection hard-benign automation improves only if human recall, observed automation recall and confident-human guards pass; then minimize log loss.",
        training_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    if chosen != "parent":
        b["risk_recovery"] = heads[chosen]
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    ModelBundle(b)
    output.mkdir(parents=True)
    best_unconstrained = min(entries[1:], key=lambda e: (-e["llm"]["tp"], e["all"]["log_loss"]))[
        "kind"
    ]
    for name, obj in {
        "model.bundle.json": b,
        "actor-metadata-ablation.json": json.loads(
            (PARENT.parent / "actor-metadata-ablation.json").read_text()
        ),
        "recovery-head-candidate.json": heads[best_unconstrained],
        "selection.json": {
            "selected_recovery": chosen,
            "recovery": entries,
            "selected_actor": actor_choice,
            "actor": actor_entries,
            "selected_goal": goal_choice,
            "goal": goal_entries,
            "roles_used": list(TRAIN_ROLES),
            "test_opened": False,
        },
    }.items():
        (output / name).write_bytes(canonical(obj) + b"\n")
    (output / "model-card.md").write_text(
        "# Passive recovery with a parent score floor\n\nA new observed-workflow head can raise the legacy passive diagnostic score. It cannot lower it. Parent actor routing stays fixed. Selection rejects additional false flags or raw legitimate hold/block friction. Unsupported traces retain parent scores. The maximum of calibrated branches is a diagnostic score, not a calibrated posterior. Verified goals use a separate refit. Actor candidates use passive features only. Policy stays v0.5. The UI combines explicit approval and execution in one checked database transaction; it does not remove required reviews.\n"
    )
    return b
