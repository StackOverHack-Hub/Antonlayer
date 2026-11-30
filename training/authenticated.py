"""Train with verified goals. Fit and select on development roles only."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from backend.decision_policy import AUTHENTICATED_POLICY
from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.security import Keyring
from dataset.features import ACTOR_FEATURES, RISK_FEATURES
from dataset.freeze import load_partition, verify_release
from dataset.preparation_features import PREPARATION_FEATURES
from dataset.records import canonical, context_from_json, digest
from dataset.reference_features import AUTHENTICATED_VERSION, extract_reference
from training.joint import calibrated, fit_joint, matrix, probabilities
from training.preparation import actor_measures, actor_probabilities
from training.reference import fit_risk, measures
from training.train import TRAIN_ROLES

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "artifacts/reference-context-20261129-v12/model.bundle.json"


def train_authenticated(dataset, output, *, seed=42):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Preserve trained artifacts")
    manifest = verify_release(dataset, TRAIN_ROLES)
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
    keys = {}
    for rr in rows.values():
        for r in rr:
            key = digest(r["public_keys"])
            keys.setdefault(key, Keyring.from_public_keys(r["public_keys"]))
            log = EventLog.model_validate(r["events"])
            r["_feature_cache"] = extract_reference(
                log, keyring=keys[key], context=context_from_json(r["authority"])
            )
    parent = ModelBundle.load(PARENT)
    trusted = {
        role: [
            r
            for r in rr
            if r["metadata"]["provenance"].startswith("observed")
            and (
                r["_feature_cache"]["task_intent_matched"]
                or r["_feature_cache"]["task_intent_mismatch"]
            )
        ]
        for role, rr in rows.items()
    }
    observed = {
        role: [r for r in rr if r["metadata"]["provenance"].startswith("observed")]
        for role, rr in rows.items()
    }
    candidates, risk_entries, ablations, behaviour_entries = {}, [], {}, []
    selection = rows["validation_selection"]
    actor_base = actor_measures(
        actor_probabilities(
            parent.value["actor"], parent.value.get("actor_calibration"), selection
        ),
        selection,
    )
    actor_models = {"parent": (parent.value["actor"], parent.value.get("actor_calibration"))}
    actor_entries = [{"kind": "parent", **actor_base}]
    with threadpool_limits(1):
        for kind in ["logistic", "forest", "extra"]:
            m = fit_risk(kind, RISK_FEATURES, trusted, seed)
            candidates[kind] = m
            risk_entries.append(
                {
                    "kind": kind,
                    **measures(
                        calibrated(m, trusted["validation_selection"]),
                        trusted["validation_selection"],
                    ),
                }
            )
            m = fit_risk(kind, PREPARATION_FEATURES, observed, seed)
            ablations[kind] = m
            behaviour_entries.append(
                {
                    "kind": kind,
                    **measures(
                        calibrated(m, observed["validation_selection"]),
                        observed["validation_selection"],
                    ),
                }
            )
        for kind in ["logistic", "extra"]:
            m = fit_joint(
                kind,
                matrix(rows["train"], ACTOR_FEATURES),
                np.array([r["labels"]["actor_class"] for r in rows["train"]]),
                ACTOR_FEATURES,
                seed,
                actor=True,
            )
            # Independently fit temperature on calibration only, then select on another role.
            import math

            from scipy.optimize import minimize_scalar
            from sklearn.metrics import log_loss

            raw = probabilities(m, rows["validation_calibration"])
            labels = ["human", "llm_agent", "scripted_bot"]

            def loss(t, raw=raw, labels=labels):
                z = np.array([[math.log(max(p[k], 1e-9)) / t for k in labels] for p in raw])
                z -= z.max(axis=1, keepdims=True)
                q = np.exp(z)
                q /= q.sum(axis=1, keepdims=True)
                return log_loss(
                    [r["labels"]["actor_class"] for r in rows["validation_calibration"]],
                    q,
                    labels=labels,
                )

            t = float(minimize_scalar(loss, bounds=(0.5, 8), method="bounded").x)
            cal = {
                "kind": "logistic",
                "features": [f"log_p_{k}" for k in labels],
                "classes": labels,
                "mean": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0],
                "coef": [[float(i == j) / t for j in range(3)] for i in range(3)],
                "intercept": [0.0, 0.0, 0.0],
            }
            actor_models[kind] = (m, cal)
            actor_entries.append(
                {"kind": kind, **actor_measures(actor_probabilities(m, cal, selection), selection)}
            )
    eligible = [
        e
        for e in actor_entries
        if e["human_recall"] >= actor_base["human_recall"]
        and e["observed_automation_recall"] >= actor_base["observed_automation_recall"]
        and e["benign_hard_confident_human_rate"] <= actor_base["benign_hard_confident_human_rate"]
    ]
    actor_choice = min(eligible, key=lambda e: e["log_loss"])["kind"]
    choice = min(
        risk_entries,
        key=lambda e: (
            -e["llm_history"]["tp"],
            -e["llm"]["tp"],
            e["all"]["fp"],
            e["all"]["holds"] + e["all"]["blocks"],
            e["all"]["log_loss"],
        ),
    )["kind"]
    behaviour_choice = min(
        behaviour_entries, key=lambda e: (-e["llm_history"]["tp"], e["all"]["log_loss"])
    )["kind"]
    b = deepcopy(parent.value)
    b.pop("risk_reference", None)
    b.update(
        feature_version=AUTHENTICATED_VERSION,
        dataset_hash=manifest["dataset_hash"],
        risk=candidates[choice],
        risk_evidence_policy="require_verified_goal_v1",
        decision_policy=AUTHENTICATED_POLICY,
        actor=actor_models[actor_choice][0],
        actor_calibration=actor_models[actor_choice][1],
        parent_bundle_hash=parent.value["bundle_hash"],
        training_membership_hash=digest(
            {r["sample_id"]: role for role, rr in rows.items() for r in rr}
        ),
        authenticated_role_counts={role: len(rr) for role, rr in trusted.items()},
        training_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    b["bundle_hash"] = digest({k: v for k, v in b.items() if k != "bundle_hash"})
    ModelBundle(b)
    output.mkdir(parents=True)
    for name, obj in {
        "model.bundle.json": b,
        "actor-metadata-ablation.json": json.loads(
            (PARENT.parent / "actor-metadata-ablation.json").read_text()
        ),
        "authenticated-behaviour-ablation.json": ablations[behaviour_choice],
        "selection.json": {
            "risk": risk_entries,
            "selected_risk": choice,
            "actor": actor_entries,
            "selected_actor": actor_choice,
            "behaviour": behaviour_entries,
            "selected_behaviour": behaviour_choice,
            "roles_used": list(TRAIN_ROLES),
            "test_opened": False,
        },
    }.items():
        (output / name).write_bytes(canonical(obj) + b"\n")
    (output / "model-card.md").write_text(
        "# Authenticated task context\n\nThe model uses verified task comparisons. Invoice fields cannot lower risk. Missing or invalid goals produce an abstention and require approval. Behaviour diagnostic scores stay visible. These are evidence and policy changes. Passive actor candidates use no identity or control-channel features. The parent is retained if selection guards reject the refits. A signed request proves delegation, not the hidden producer or implementation.\n"
    )
    return b
