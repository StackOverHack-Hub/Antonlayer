"""Validation-selected behavioural models. Test partitions are never read here."""

import hashlib
from copy import deepcopy
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, log_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model, sigmoid
from backend.security import Keyring
from dataset.features import (
    ACTOR_FEATURES,
    BEHAVIOUR_RISK_FEATURES,
    METADATA_FEATURES,
    RISK_FEATURES,
    extract,
)
from dataset.freeze import load_partition, verify_release
from dataset.joint_features import (
    JOINT_ACTOR_FEATURES,
    JOINT_FEATURE_VERSION,
    JOINT_RISK_FEATURES,
    PHASE_FEATURES,
    extract_joint,
)
from dataset.records import canonical, context_from_json, digest
from training.train import TRAIN_ROLES, calibration_scores, fit_calibrated_risk, fit_export

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "artifacts/behaviour-guarded-20261129-v6/model.bundle.json"


def fit_joint(kind, x, y, columns, seed, *, weights=None, actor=False):
    if kind == "logistic":
        scaler = StandardScaler().fit(x)
        model = LogisticRegression(C=0.2, max_iter=2000, random_state=seed).fit(
            scaler.transform(x), y, sample_weight=weights
        )
        return {
            "kind": "logistic",
            "features": columns,
            "classes": [str(v) for v in model.classes_],
            "mean": scaler.mean_.tolist(),
            "scale": scaler.scale_.tolist(),
            "coef": model.coef_.tolist(),
            "intercept": model.intercept_.tolist(),
        }
    cls = RandomForestClassifier if kind == "forest" else ExtraTreesClassifier
    model = cls(
        n_estimators=96,
        max_depth=10 if actor else 8,
        min_samples_leaf=10 if actor else 8,
        random_state=seed,
        n_jobs=1,
    ).fit(x, y, sample_weight=weights)
    trees = []
    for estimator in model.estimators_:
        tree = estimator.tree_
        trees.append(
            {
                "left": tree.children_left.tolist(),
                "right": tree.children_right.tolist(),
                "feature": tree.feature.tolist(),
                "threshold": tree.threshold.tolist(),
                "value": tree.value[:, 0, :].tolist(),
            }
        )
    return {
        "kind": "forest",
        "training_estimator": kind,
        "features": columns,
        "classes": [str(v) for v in model.classes_],
        "trees": trees,
    }


def matrix(rows, columns):
    return np.array([[r["_feature_cache"][c] for c in columns] for r in rows])


def probabilities(model, rows):
    return [predict_model(model, r["_feature_cache"]) for r in rows]


def calibrated(model, rows):
    cal = model["calibration"]
    raw = np.clip([p["1"] for p in probabilities(model, rows)], 1e-9, 1 - 1e-9)
    return [sigmoid(cal["slope"] * np.log(p / (1 - p)) + cal["intercept"]) for p in raw]


def actor_metrics(model, rows):
    true = [r["labels"]["actor_class"] for r in rows]
    predicted = [max(p, key=p.get) for p in probabilities(model, rows)]
    hard = [i for i, r in enumerate(rows) if r["metadata"]["hard_mode"]]
    humans = [i for i, value in enumerate(true) if value == "human"]
    observed = [i for i, r in enumerate(rows) if r["metadata"]["provenance"].startswith("observed")]
    return {
        "selection_macro_f1": float(f1_score(true, predicted, average="macro")),
        "selection_hard_macro_f1": float(
            f1_score(
                [true[i] for i in hard],
                [predicted[i] for i in hard],
                labels=sorted({true[i] for i in hard}),
                average="macro",
                zero_division=0,
            )
        )
        if hard
        else 0.0,
        "selection_human_recall": sum(predicted[i] == "human" for i in humans)
        / max(len(humans), 1),
        "selection_observed_automation_recall": sum(predicted[i] != "human" for i in observed)
        / max(len(observed), 1),
    }


def actor_eligible(entry):
    return (
        entry["selection_human_recall"] >= 0.99
        and entry["selection_observed_automation_recall"] >= 0.99
    )


def choose_actor(entries):
    guarded = [e for e in entries if actor_eligible(e)]
    if not guarded:
        raise ValueError("No actor candidate passed human and observed-agent validation guards")
    best = max(e["selection_macro_f1"] for e in guarded)
    return max(
        [e for e in guarded if e["selection_macro_f1"] >= best - 0.03],
        key=lambda e: (e["selection_hard_macro_f1"], e["selection_macro_f1"]),
    )


def risk_metrics(values, rows):
    y = [int(r["labels"]["fraud_or_compromise"]) for r in rows]
    llm = [i for i, r in enumerate(rows) if r["metadata"]["provenance"] == "observed_llm"]
    llm_y = [y[i] for i in llm]
    profiles = sorted({r["metadata"].get("workflow_profile", "random") for r in rows})
    return {
        "selection_llm_auc": float(roc_auc_score(llm_y, [values[i] for i in llm]))
        if len(set(llm_y)) == 2
        else None,
        "selection_log_loss": float(
            np.mean(
                [
                    log_loss(
                        [
                            y[i]
                            for i, r in enumerate(rows)
                            if r["metadata"].get("workflow_profile", "random") == profile
                        ],
                        [
                            values[i]
                            for i, r in enumerate(rows)
                            if r["metadata"].get("workflow_profile", "random") == profile
                        ],
                        labels=[0, 1],
                    )
                    for profile in profiles
                ]
            )
        ),
        "selection_brier": float(np.mean([(p - t) ** 2 for p, t in zip(values, y, strict=True)])),
        "samples": len(rows),
        "llm_samples": len(llm),
    }


def train_joint(dataset, output, *, seed=42):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Model runs cannot be overwritten")
    manifest = verify_release(dataset, TRAIN_ROLES)
    if manifest["feature_version"] != JOINT_FEATURE_VERSION:
        raise ValueError("Joint training requires a joint feature release")
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
    for members in rows.values():
        for row in members:
            row["_feature_cache"] = extract_joint(
                EventLog.model_validate(row["events"]),
                keyring=Keyring.from_public_keys(row["public_keys"]),
                context=context_from_json(row["authority"]),
            )
    parent = ModelBundle.load(PARENT)
    actor_candidates = {"fixed-v6": deepcopy(parent.value["actor"])}
    actor_selection = [
        {
            "kind": "fixed-v6",
            **actor_metrics(actor_candidates["fixed-v6"], rows["validation_selection"]),
        }
    ]
    actor_y = np.array([r["labels"]["actor_class"] for r in rows["train"]])
    risk_rows = {
        role: [
            r
            for r in members
            if r["metadata"]["provenance"] in {"observed_llm", "observed_script"}
            and r["authority"].get("intent_required")
        ]
        for role, members in rows.items()
    }
    supported = {
        role: [r for r in members if r["_feature_cache"]["phase_supported"] == 1]
        for role, members in risk_rows.items()
    }
    for role, members in supported.items():
        if len({r["labels"]["fraud_or_compromise"] for r in members}) != 2:
            raise ValueError(f"Both observed temporal risk outcomes required in {role}")
    selected_rows = supported["validation_selection"]
    baseline_p = [parent.predict(EventLog.model_validate(r["events"]))[1] for r in selected_rows]
    risk_selection = [{"kind": "fixed-v6", **risk_metrics(baseline_p, selected_rows)}]
    risk_candidates = {}
    task_candidates, task_selection = {}, []
    with threadpool_limits(1):
        # Diagnostic only. Keep the evaluator's separately named metadata ablation contract.
        metadata_columns = ACTOR_FEATURES + METADATA_FEATURES
        metadata_matrix = np.array(
            [
                [values[c] for c in metadata_columns]
                for values in [
                    extract(EventLog.model_validate(r["events"]), metadata_ablation=True)
                    for r in rows["train"]
                ]
            ]
        )
        metadata_model = fit_export("logistic", metadata_matrix, actor_y, metadata_columns, seed)
        for feature_name, columns in [("events", ACTOR_FEATURES), ("joint", JOINT_ACTOR_FEATURES)]:
            x = matrix(rows["train"], columns)
            for kind in ("forest", "extra"):
                for hard_weight, human_weight in ((1, 4), (4, 4), (4, 8), (4, 16)):
                    name = f"{kind}-{feature_name}-hard{hard_weight}-human{human_weight}"
                    weights = [
                        human_weight
                        if r["labels"]["actor_class"] == "human"
                        else hard_weight
                        if r["metadata"]["hard_mode"]
                        else 1
                        for r in rows["train"]
                    ]
                    actor_candidates[name] = fit_joint(
                        kind, x, actor_y, columns, seed, weights=weights, actor=True
                    )
                    actor_selection.append(
                        {
                            "kind": name,
                            **actor_metrics(actor_candidates[name], rows["validation_selection"]),
                        }
                    )
        for kind in ("logistic", "forest"):
            task_candidates[kind], value = fit_calibrated_risk(
                kind,
                risk_rows["train"],
                risk_rows["validation_calibration"],
                risk_rows["validation_selection"],
                RISK_FEATURES,
                seed,
            )
            task_selection.append({"kind": kind, "selection_log_loss": value})
        for scope in ("observed", "llm"):
            scoped = {
                role: [
                    r
                    for r in members
                    if scope == "observed" or r["metadata"]["provenance"] == "observed_llm"
                ]
                for role, members in supported.items()
            }
            if any(
                len({r["labels"]["fraud_or_compromise"] for r in members}) != 2
                for members in scoped.values()
            ):
                continue
            for feature_name, columns in [
                ("payment", BEHAVIOUR_RISK_FEATURES),
                ("phase", PHASE_FEATURES),
                ("joint", JOINT_RISK_FEATURES),
            ]:
                for kind in ("logistic", "forest", "extra"):
                    name = f"{kind}-{scope}-{feature_name}"
                    model = fit_joint(
                        kind,
                        matrix(scoped["train"], columns),
                        np.array(
                            [int(r["labels"]["fraud_or_compromise"]) for r in scoped["train"]]
                        ),
                        columns,
                        seed,
                    )
                    cal = LogisticRegression(C=1, max_iter=1000, random_state=seed).fit(
                        calibration_scores(
                            [p["1"] for p in probabilities(model, scoped["validation_calibration"])]
                        ),
                        [
                            int(r["labels"]["fraud_or_compromise"])
                            for r in scoped["validation_calibration"]
                        ],
                    )
                    model["calibration"] = {
                        "method": "heldout_sigmoid",
                        "slope": float(cal.coef_[0, 0]),
                        "intercept": float(cal.intercept_[0]),
                        "samples": len(scoped["validation_calibration"]),
                    }
                    model["training_scope"] = scope
                    risk_candidates[name] = model
                    risk_selection.append(
                        {
                            "kind": name,
                            "features": feature_name,
                            **risk_metrics(calibrated(model, selected_rows), selected_rows),
                        }
                    )
    actor_choice = choose_actor(actor_selection)
    event_entries = [e for e in actor_selection if "-events-" in e["kind"]]
    event_choice = (
        choose_actor(event_entries)
        if any(actor_eligible(e) for e in event_entries)
        else actor_selection[0]
    )
    base = risk_selection[0]
    eligible = [
        e
        for e in risk_selection[1:]
        if e["selection_llm_auc"] is not None
        and e["selection_llm_auc"] >= base["selection_llm_auc"] + 0.02
        and e["selection_log_loss"] <= base["selection_log_loss"] + 0.02
    ]
    risk_choice = (
        max(eligible, key=lambda e: (e["selection_llm_auc"], -e["selection_log_loss"]))
        if eligible
        else base
    )
    payment_entries = [e for e in risk_selection[1:] if e.get("features") == "payment"]
    payment_choice = min(payment_entries, key=lambda e: e["selection_log_loss"])
    bundle = deepcopy(parent.value)
    for key in [
        "bundle_hash",
        "risk_candidate_ablation_hash",
        "shadow_risk_candidate_kind",
        "shadow_risk_candidate_partition_counts",
        "metadata_ablation_hash",
        "actor_legacy_ablation_hash",
        "risk_legacy_ablation_hash",
    ]:
        bundle.pop(key, None)
    task_choice = min(task_selection, key=lambda e: e["selection_log_loss"])
    bundle.update(
        {
            "feature_version": JOINT_FEATURE_VERSION,
            "dataset_hash": manifest["dataset_hash"],
            "data_scope": manifest["data_scope"],
            "competition_data_gate_passed": manifest["competition_data_gate_passed"],
            "seed": seed,
            "sklearn_version": sklearn.__version__,
            "actor_automation_threshold": None,
            "actor": actor_candidates[actor_choice["kind"]],
            "risk": task_candidates[task_choice["kind"]],
            "actor_selection_rule": "Raw argmax only. Human recall and observed automation recall >=0.99. Maximize hard-mode macro F1 within 0.03 overall F1 of best eligible candidate. Fixed v6 is a candidate.",
            "risk_selection_rule": "Temporal candidates require validation LLM AUC >= fixed v6 +0.02 and profile mean log loss <= fixed v6 +0.02. Maximize LLM AUC, then minimize log loss. Fixed v6 otherwise. Calibration uses separate validation_calibration.",
            "risk_routing": "Verified task context uses newly trained task risk. Behaviour-only uses temporal risk only with two measured prior preparation phases and a measured current phase. Fixed v6 behaviour routing elsewhere. Confirmation policy unchanged.",
            "behaviour_parent_bundle_hash": parent.value["bundle_hash"],
            "behaviour_risk_frozen": risk_choice["kind"] == "fixed-v6",
            "risk_partition_counts": {k: len(v) for k, v in risk_rows.items()},
            "temporal_partition_counts": {k: len(v) for k, v in supported.items()},
            "training_membership_hash": digest(
                {k: [r["sample_id"] for r in v] for k, v in rows.items()}
            ),
            "source_hashes": {
                name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                for name in [
                    "training/train.py",
                    "training/joint.py",
                    "dataset/features.py",
                    "dataset/joint_features.py",
                    "backend/predictor.py",
                ]
            },
        }
    )
    if risk_choice["kind"] != "fixed-v6":
        bundle["risk_temporal"] = risk_candidates[risk_choice["kind"]]
    ablations = {
        "actor": actor_candidates[event_choice["kind"]],
        "risk": risk_candidates[payment_choice["kind"]],
    }
    bundle["joint_ablation_hash"] = digest(ablations)
    bundle["metadata_ablation_hash"] = digest(metadata_model)
    bundle["bundle_hash"] = digest(bundle)
    ModelBundle(bundle)
    output.mkdir(parents=True)
    (output / "model.bundle.json").write_bytes(canonical(bundle) + b"\n")
    (output / "joint-ablation.json").write_bytes(canonical(ablations) + b"\n")
    (output / "actor-metadata-ablation.json").write_bytes(canonical(metadata_model) + b"\n")
    (output / "selection.json").write_bytes(
        canonical(
            {
                "actor": actor_selection,
                "risk_temporal": risk_selection,
                "risk": task_selection,
                "selected_actor": actor_choice["kind"],
                "selected_risk_temporal": risk_choice["kind"],
                "selected_risk": task_choice["kind"],
                "event_ablation": event_choice["kind"],
                "payment_ablation": payment_choice["kind"],
                "actor_constraint_eligible": True,
                "test_labels_opened": False,
            }
        )
        + b"\n"
    )
    (output / "model-card.md").write_text(
        "# Behavioural model study\n\nActor: "
        + actor_choice["kind"]
        + ". Temporal risk: "
        + risk_choice["kind"]
        + ".\n\nAll selection uses validation groups. The test set is unopened during training. The confirmation policy is unchanged. Human labels are simulated proxies. Hard-mode identity is not identifiable when traces share the same distribution. Timing is specific to this local runtime.\n"
    )
    return bundle
