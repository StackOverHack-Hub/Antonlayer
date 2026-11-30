"""Select passive sequence models on development data; never read test or lineage."""

import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from backend.models import EventLog
from backend.predictor import ModelBundle, sigmoid
from backend.security import Keyring
from dataset.features import RISK_FEATURES
from dataset.freeze import load_partition, verify_release
from dataset.preparation_features import PREPARATION_FEATURES
from dataset.records import canonical, context_from_json, digest
from dataset.sequence_features import SEQUENCE_FEATURES, SEQUENCE_VERSION, extract_sequence
from training.joint import calibrated, fit_joint, matrix, probabilities
from training.recovery import PARENT, actor_summary, passive_scores, temperature
from training.reference import fit_risk, measures
from training.train import TRAIN_ROLES, calibration_scores


def train_sequence(dataset, output, *, seed=42):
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
            r["_feature_cache"] = extract_sequence(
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
    old = np.array(passive_scores(parent, sel))
    support = np.array([bool(r["_feature_cache"]["preparation_observed_support"]) for r in sel])
    base = measures(old.tolist(), sel)
    entries = [{"kind": "parent", "mode": "parent", "passes_guards": True, **base}]
    heads, goal_models, goal_entries = {}, {}, []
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
    actor_models = {"parent": (parent.value["actor"], parent.value.get("actor_calibration"))}
    actor_base = actor_summary(*actor_models["parent"], rows["validation_selection"])
    actor_entries = [{"kind": "parent", "passes_guards": True, **actor_base}]
    with threadpool_limits(1):
        for columns, feature_name in [
            (PREPARATION_FEATURES, "summary"),
            (SEQUENCE_FEATURES, "sequence"),
        ]:
            for kind in ["logistic", "forest", "extra"]:
                for positive in [1.0, 2.0, 4.0]:
                    weights = balanced * np.array(
                        [
                            positive if r["labels"]["fraud_or_compromise"] else 1.0
                            for r in observed["train"]
                        ]
                    )
                    model = fit_joint(
                        kind,
                        matrix(observed["train"], columns),
                        np.array(
                            [int(r["labels"]["fraud_or_compromise"]) for r in observed["train"]]
                        ),
                        columns,
                        seed,
                        weights=weights,
                    )
                    raw = [p["1"] for p in probabilities(model, observed["validation_calibration"])]
                    cal = LogisticRegression(C=1, max_iter=1000, random_state=seed).fit(
                        calibration_scores(raw),
                        [
                            int(r["labels"]["fraud_or_compromise"])
                            for r in observed["validation_calibration"]
                        ],
                    )
                    model["calibration"] = {
                        "method": "heldout_sigmoid",
                        "slope": float(cal.coef_[0, 0]),
                        "intercept": float(cal.intercept_[0]),
                        "samples": len(raw),
                    }
                    logits = calibration_scores([p["1"] for p in probabilities(model, sel)]).ravel()
                    for offset in [-2.0, -1.0, 0.0, 1.0, 2.0]:
                        head = deepcopy(model)
                        head["calibration"]["intercept"] += offset
                        q = np.array(
                            [
                                sigmoid(cal.coef_[0, 0] * z + cal.intercept_[0] + offset)
                                for z in logits
                            ]
                        )
                        name = f"{feature_name}-{kind}-positive{positive:g}-offset{offset:g}"
                        heads[name] = head
                        for mode in ["replace", "floor"]:
                            combined = np.where(
                                support, np.maximum(old, q) if mode == "floor" else q, old
                            )
                            met = measures(combined.tolist(), sel)
                            passes = all(
                                met[k]["tp"] >= base[k]["tp"]
                                and met[k]["fp"] <= base[k]["fp"]
                                and met[k]["holds"] + met[k]["blocks"]
                                <= base[k]["holds"] + base[k]["blocks"]
                                and met[k]["blocks"] <= base[k]["blocks"]
                                for k in ["all", "llm", "llm_history"]
                            )
                            entries.append(
                                {"kind": name, "mode": mode, "passes_guards": passes, **met}
                            )
        for kind in ["logistic", "forest", "extra"]:
            gm = fit_risk(kind, RISK_FEATURES, trusted, seed)
            goal_models[kind] = gm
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
            for hard_weight in [1.0, 2.0, 4.0]:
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
                model = fit_joint(
                    kind,
                    matrix(rows["train"], SEQUENCE_FEATURES),
                    np.array([r["labels"]["actor_class"] for r in rows["train"]]),
                    SEQUENCE_FEATURES,
                    seed,
                    weights=weights,
                    actor=True,
                )
                cal = temperature(model, rows["validation_calibration"])
                name = f"sequence-{kind}-hardweight{hard_weight:g}"
                actor_models[name] = model, cal
                met = actor_summary(model, cal, rows["validation_selection"])
                passes = (
                    met["human_recall"] >= actor_base["human_recall"]
                    and met["observed_automation_recall"]
                    >= actor_base["observed_automation_recall"]
                    and met["benign_hard_confident_human_rate"]
                    <= actor_base["benign_hard_confident_human_rate"]
                    and met["hard_benign_automation"] >= actor_base["hard_benign_automation"]
                )
                actor_entries.append({"kind": name, "passes_guards": passes, **met})
    chosen = min(
        [e for e in entries if e["passes_guards"]],
        key=lambda e: (
            -e["llm"]["tp"],
            -e["llm_history"]["tp"],
            e["llm"]["fp"],
            e["llm"]["holds"] + e["llm"]["blocks"],
            e["all"]["log_loss"],
        ),
    )
    actor_choice = min(
        [e for e in actor_entries if e["passes_guards"]],
        key=lambda e: (-e["hard_benign_automation"], e["log_loss"]),
    )["kind"]
    goal_choice = min(
        goal_entries, key=lambda e: (-e["llm"]["tp"], e["all"]["fp"], e["all"]["log_loss"])
    )["kind"]
    bundle = deepcopy(parent.value)
    bundle.update(
        feature_version=SEQUENCE_VERSION,
        dataset_hash=manifest["dataset_hash"],
        actor=actor_models[actor_choice][0],
        actor_calibration=actor_models[actor_choice][1],
        risk=goal_models[goal_choice],
        risk_parent_actor=deepcopy(parent.value["actor"]),
        sequence_mode=chosen["mode"],
        sequence_parent_bundle_hash=parent.value["bundle_hash"],
        sequence_role_counts={role: len(rr) for role, rr in observed.items()},
        training_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        training_membership_hash=digest(
            {r["sample_id"]: role for role, rr in rows.items() for r in rr}
        ),
    )
    if chosen["kind"] != "parent":
        bundle["risk_sequence"] = heads[chosen["kind"]]
    bundle["bundle_hash"] = digest({k: v for k, v in bundle.items() if k != "bundle_hash"})
    ModelBundle(bundle)
    output.mkdir(parents=True)
    diagnostics = min(
        entries[1:], key=lambda e: (-e["llm"]["tp"], e["llm"]["fp"], e["all"]["log_loss"])
    )
    summary_best = min(
        [e for e in entries if e["kind"].startswith("summary") and e["passes_guards"]],
        key=lambda e: (
            -e["llm"]["tp"],
            -e["llm_history"]["tp"],
            e["llm"]["fp"],
            e["all"]["log_loss"],
        ),
        default=None,
    )
    for name, value in {
        "model.bundle.json": bundle,
        "sequence-head-candidate.json": heads[diagnostics["kind"]],
        "selection.json": {
            "selected_risk": chosen["kind"],
            "selected_mode": chosen["mode"],
            "risk": entries,
            "selected_actor": actor_choice,
            "actor": actor_entries,
            "selected_goal": goal_choice,
            "goal": goal_entries,
            "summary_control": summary_best,
            "roles_used": list(TRAIN_ROLES),
            "test_opened": False,
        },
        "actor-metadata-ablation.json": json.loads(
            (PARENT.parent / "actor-metadata-ablation.json").read_text()
        ),
    }.items():
        (output / name).write_bytes(canonical(value) + b"\n")
    if summary_best:
        (output / "summary-control.json").write_bytes(
            canonical({"mode": summary_best["mode"], "head": heads[summary_best["kind"]]}) + b"\n"
        )
    (output / "model-card.md").write_text(
        "# Passive sequence research model\n\nOrdered stage telemetry supplements existing summary features. "
        "No invoice content, identity claims, signed goals, labels or collection metadata enter the passive vector. "
        "The calibration and selection roles are separate. Parent risk is eligible; no test records enter fitting. "
        "Unsupported workflows retain parent predictions. Actor candidates must preserve human and observed-agent recall. "
        "Required review policy stays v0.5. Approval retention is a separate exact-payment lifecycle fix.\n"
    )
    return bundle
