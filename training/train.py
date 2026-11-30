import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, log_loss
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from backend.decision_policy import REVIEW_POLICY, actor_decision
from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model
from backend.security import Keyring
from dataset.features import (
    ACTOR_FEATURES,
    BEHAVIOUR_RISK_FEATURES,
    FEATURE_VERSION,
    LEGACY_ACTOR_FEATURES,
    LEGACY_RISK_FEATURES,
    METADATA_FEATURES,
    PROFILE_SUPPORT,
    RISK_FEATURES,
    extract,
    history_supported,
)
from dataset.freeze import load_partition, verify_release
from dataset.records import canonical, context_from_json, digest

TRAIN_ROLES = ("train", "validation_calibration", "validation_selection")


def row_features(row, metadata=False):
    if not metadata and "_feature_cache" in row:
        return row["_feature_cache"]
    return extract(
        EventLog.model_validate(row["events"]),
        metadata_ablation=metadata,
        keyring=Keyring.from_public_keys(row["public_keys"]),
        context=context_from_json(row["authority"]),
    )


def matrix(rows, columns, metadata=False):
    features = [row_features(row, metadata) for row in rows]
    return np.array([[values[c] for c in columns] for values in features], dtype=float)


def fit_export(kind, x, y, features, seed, *, sample_weight=None):
    classes = [str(v) for v in sorted(set(y))]
    if kind == "logistic":
        scaler = StandardScaler().fit(x)
        model = LogisticRegression(C=1, max_iter=1500, random_state=seed).fit(
            scaler.transform(x), y, sample_weight=sample_weight
        )
        return {
            "kind": kind,
            "features": features,
            "classes": classes,
            "mean": scaler.mean_.tolist(),
            "scale": scaler.scale_.tolist(),
            "coef": model.coef_.tolist(),
            "intercept": model.intercept_.tolist(),
        }
    model = RandomForestClassifier(
        n_estimators=48, max_depth=6, min_samples_leaf=5, random_state=seed, n_jobs=1
    ).fit(x, y, sample_weight=sample_weight)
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
    return {"kind": kind, "features": features, "classes": classes, "trees": trees}


def probabilities(model, rows, metadata=False):
    return [predict_model(model, row_features(r, metadata)) for r in rows]


def calibration_scores(probabilities):
    p = np.clip(np.asarray(probabilities), 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p)).reshape(-1, 1)


def fit_calibrated_risk(kind, train_rows, cal, selection, columns, seed):
    risk = fit_export(
        kind,
        matrix(train_rows, columns),
        np.array([int(r["labels"]["fraud_or_compromise"]) for r in train_rows]),
        columns,
        seed,
    )
    raw = [p["1"] for p in probabilities(risk, cal)]
    calibrator = LogisticRegression(C=1, max_iter=1000, random_state=seed).fit(
        calibration_scores(raw), [int(r["labels"]["fraud_or_compromise"]) for r in cal]
    )
    risk["calibration"] = {
        "method": "heldout_sigmoid",
        "slope": float(calibrator.coef_[0, 0]),
        "intercept": float(calibrator.intercept_[0]),
        "samples": len(cal),
    }
    calibrated = calibrator.predict_proba(
        calibration_scores([p["1"] for p in probabilities(risk, selection)])
    )[:, 1]
    profiles = sorted({r["metadata"].get("workflow_profile", "random") for r in selection})
    loss = float(
        np.mean(
            [
                log_loss(
                    [
                        int(r["labels"]["fraud_or_compromise"])
                        for r in selection
                        if r["metadata"].get("workflow_profile", "random") == profile
                    ],
                    [
                        float(p)
                        for r, p in zip(selection, calibrated, strict=True)
                        if r["metadata"].get("workflow_profile", "random") == profile
                    ],
                    labels=[0, 1],
                )
                for profile in profiles
            ]
        )
    )
    return risk, loss


def train(dataset: Path, output: Path, *, seed=42):
    if output.exists():
        raise FileExistsError("Model runs cannot be overwritten")
    manifest = verify_release(dataset, TRAIN_ROLES)
    if manifest["feature_version"] == "event-prefix-sequence-v9":
        from training.sequence import train_sequence

        return train_sequence(dataset, output, seed=seed)
    if manifest["feature_version"] == "event-prefix-passive-recovery-v8":
        from training.recovery import train_recovery

        return train_recovery(dataset, output, seed=seed)
    if manifest["feature_version"] == "event-prefix-authenticated-v7":
        from training.authenticated import train_authenticated

        return train_authenticated(dataset, output, seed=seed)
    if manifest["feature_version"] == "event-prefix-reference-v6":
        from training.reference import train_reference

        return train_reference(dataset, output, seed=seed)
    if manifest["feature_version"] == "event-prefix-preparation-v5":
        from training.preparation import train_preparation

        return train_preparation(dataset, output, seed=seed)
    if manifest["feature_version"] == "event-prefix-joint-v4":
        from training.joint import train_joint

        return train_joint(dataset, output, seed=seed)
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
    for members in rows.values():
        for row in members:
            row["_feature_cache"] = row_features(row)
    train_rows = rows["train"]
    selection = rows["validation_selection"]
    if set(r["labels"]["actor_class"] for r in train_rows) != {
        "human",
        "scripted_bot",
        "llm_agent",
    }:
        raise ValueError("Training requires all three actor classes")
    for role in TRAIN_ROLES:
        if len({r["labels"]["fraud_or_compromise"] for r in rows[role]}) < 2:
            raise ValueError(f"Both risk outcomes are required in {role}")
    # An intent-enabled experiment must fit and calibrate risk on that observed contract.
    # Simulations still train actor classes; they cannot swamp observed risk calibration.
    intent_rows = {
        role: [
            r
            for r in members
            if r["metadata"]["provenance"] in {"observed_llm", "observed_script"}
            and r["authority"].get("intent_required")
        ]
        for role, members in rows.items()
    }
    risk_scope = "observed_task_intent" if intent_rows["train"] else "all_records"
    risk_rows = intent_rows if risk_scope == "observed_task_intent" else rows
    for role, members in risk_rows.items():
        if len({r["labels"]["fraud_or_compromise"] for r in members}) < 2:
            raise ValueError(f"Both risk outcomes required in {risk_scope} {role}")
    risk_train = risk_rows["train"]
    risk_cal = risk_rows["validation_calibration"]
    risk_selection = risk_rows["validation_selection"]
    profile_rows = {
        role: [r for r in members if history_supported(row_features(r))]
        for role, members in risk_rows.items()
    }
    profile_ready = risk_scope == "observed_task_intent" and all(
        len({r["labels"]["fraud_or_compromise"] for r in members}) == 2
        for members in profile_rows.values()
    )
    background_parent = None
    if profile_ready:
        parent_path = (
            Path(__file__).resolve().parents[1]
            / "artifacts/intent-study-20261129-v2/model.bundle.json"
        )
        background_parent = ModelBundle.load(parent_path)
    selections = {"actor": [], "risk": []}
    candidates = {"actor": {}, "risk": {}}
    actor_y = np.array([r["labels"]["actor_class"] for r in train_rows])
    with threadpool_limits(limits=1):
        for kind in ("logistic", "forest"):
            for hard_weight, human_weight in [(h, u) for h in (1, 2, 4) for u in (1, 2, 4)]:
                candidate_name = f"{kind}-hard{hard_weight}-human{human_weight}"
                weights = np.array(
                    [
                        human_weight
                        if r["labels"]["actor_class"] == "human"
                        else hard_weight
                        if r["metadata"]["hard_mode"]
                        else 1
                        for r in train_rows
                    ],
                    dtype=float,
                )
                actor = fit_export(
                    kind,
                    matrix(train_rows, ACTOR_FEATURES),
                    actor_y,
                    ACTOR_FEATURES,
                    seed,
                    sample_weight=weights,
                )
                human_cal = [
                    r
                    for r in rows["validation_calibration"]
                    if r["labels"]["actor_class"] == "human"
                ]
                threshold = (
                    max(
                        0.5,
                        float(
                            np.quantile(
                                [1 - p["human"] for p in probabilities(actor, human_cal)],
                                0.995,
                                method="higher",
                            )
                        ),
                    )
                    if human_cal
                    else 1.0
                )
                predictions = probabilities(actor, selection)
                for decision_rule, applied_threshold in [
                    ("argmax", None),
                    ("conservative", threshold),
                ]:
                    candidate_name = f"{kind}-hard{hard_weight}-human{human_weight}-{decision_rule}"
                    labels = [actor_decision(p, applied_threshold) for p in predictions]
                    true = [r["labels"]["actor_class"] for r in selection]
                    metric = float(f1_score(true, labels, average="macro"))
                    hard_indices = [
                        i for i, r in enumerate(selection) if r["metadata"]["hard_mode"]
                    ]
                    hard_true = [true[i] for i in hard_indices]
                    hard_f1 = (
                        float(
                            f1_score(
                                hard_true,
                                [labels[i] for i in hard_indices],
                                labels=sorted(set(hard_true)),
                                average="macro",
                                zero_division=0,
                            )
                        )
                        if hard_indices
                        else 0.0
                    )
                    human = [i for i, v in enumerate(true) if v == "human"]
                    human_recall = (
                        sum(labels[i] == "human" for i in human) / len(human) if human else 0.0
                    )
                    observed = [
                        i
                        for i, r in enumerate(selection)
                        if r["metadata"]["provenance"] in {"observed_llm", "observed_script"}
                    ]
                    observed_recall = (
                        sum(labels[i] != "human" for i in observed) / len(observed)
                        if observed
                        else 1.0
                    )
                    selections["actor"].append(
                        {
                            "kind": candidate_name,
                            "selection_macro_f1": metric,
                            "selection_hard_macro_f1": hard_f1,
                            "selection_human_recall": human_recall,
                            "hard_training_weight": hard_weight,
                            "human_training_weight": human_weight,
                            "selection_observed_automation_recall": observed_recall,
                            "decision_rule": decision_rule,
                            "automation_threshold": applied_threshold,
                            "human_calibration_samples": len(human_cal),
                        }
                    )
                    candidates["actor"][candidate_name] = actor
            risk, loss = fit_calibrated_risk(
                kind, risk_train, risk_cal, risk_selection, RISK_FEATURES, seed
            )
            selections["risk"].append({"kind": kind, "selection_log_loss": loss})
            candidates["risk"][kind] = risk
            if risk_scope == "observed_task_intent" and not profile_ready:
                for scope in ("mixed", "observed"):
                    # Never fit behaviour-only risk to task approvals or signed-goal features.
                    fit_rows = rows if scope == "mixed" else risk_rows
                    fallback, fallback_loss = fit_calibrated_risk(
                        kind,
                        fit_rows["train"],
                        risk_cal,
                        risk_selection,
                        BEHAVIOUR_RISK_FEATURES,
                        seed,
                    )
                    fallback["training_scope"] = scope
                    fallback["calibration_scope"] = "observed_task_sessions"
                    candidate_name = f"{kind}-{scope}"
                    selections.setdefault("risk_fallback", []).append(
                        {"kind": candidate_name, "selection_log_loss": fallback_loss}
                    )
                    candidates.setdefault("risk_fallback", {})[candidate_name] = fallback
        if profile_ready:
            for kind in ("logistic", "forest"):
                for label, columns in [
                    ("legacy", LEGACY_RISK_FEATURES),
                    ("expanded", BEHAVIOUR_RISK_FEATURES),
                ]:
                    fallback, loss = fit_calibrated_risk(
                        kind,
                        profile_rows["train"],
                        profile_rows["validation_calibration"],
                        profile_rows["validation_selection"],
                        columns,
                        seed,
                    )
                    fallback["training_scope"] = "observed_supported_history"
                    candidate_name = f"{kind}-profile-{label}"
                    selections.setdefault("risk_fallback", []).append(
                        {
                            "kind": candidate_name,
                            "selection_log_loss": loss,
                            "feature_count": len(columns),
                        }
                    )
                    candidates.setdefault("risk_fallback", {})[candidate_name] = fallback
        # Same-data feature ablations are exported but never served as main models.
        actor_ablation_candidates = {}
        risk_ablation_candidates = {}
        for kind in ("logistic", "forest"):
            legacy_actor = fit_export(
                kind,
                matrix(train_rows, LEGACY_ACTOR_FEATURES),
                actor_y,
                LEGACY_ACTOR_FEATURES,
                seed,
            )
            predictions = probabilities(legacy_actor, selection)
            metric = float(
                f1_score(
                    [r["labels"]["actor_class"] for r in selection],
                    [max(p, key=p.get) for p in predictions],
                    average="macro",
                )
            )
            selections.setdefault("actor_legacy_ablation", []).append(
                {"kind": kind, "selection_macro_f1": metric}
            )
            actor_ablation_candidates[kind] = legacy_actor
            for scope in (
                ("profile",)
                if profile_ready
                else (("mixed", "observed") if risk_scope == "observed_task_intent" else ("mixed",))
            ):
                fit_rows = (
                    profile_rows if scope == "profile" else rows if scope == "mixed" else risk_rows
                )
                legacy_risk, loss = fit_calibrated_risk(
                    kind,
                    fit_rows["train"],
                    fit_rows["validation_calibration"],
                    fit_rows["validation_selection"],
                    LEGACY_RISK_FEATURES,
                    seed,
                )
                candidate_name = f"{kind}-{scope}"
                selections.setdefault("risk_legacy_ablation", []).append(
                    {"kind": candidate_name, "selection_log_loss": loss}
                )
                risk_ablation_candidates[candidate_name] = legacy_risk
        # Same split, separately named metadata ablation. Never deployed as the actor model.
        extended = ACTOR_FEATURES + METADATA_FEATURES
        actor_metadata = fit_export(
            "logistic", matrix(train_rows, extended, True), actor_y, extended, seed
        )
    standard = [
        v
        for v in selections["actor"]
        if v["hard_training_weight"] == 1 and v["human_training_weight"] == 1
    ]
    guarded = [
        v
        for v in selections["actor"]
        if v["selection_human_recall"] >= 0.99 and v["selection_observed_automation_recall"] >= 0.99
    ]
    reference = max(guarded or standard, key=lambda v: v["selection_macro_f1"])
    eligible = [
        v
        for v in selections["actor"]
        if v["selection_human_recall"] >= 0.99
        and v["selection_observed_automation_recall"] >= 0.99
        and v["selection_macro_f1"] >= reference["selection_macro_f1"] - 0.03
    ]
    actor_kind = (
        max(eligible, key=lambda v: (v["selection_hard_macro_f1"], v["selection_macro_f1"]))["kind"]
        if eligible
        else max(
            selections["actor"],
            key=lambda v: (
                min(v["selection_human_recall"], v["selection_observed_automation_recall"]),
                v["selection_hard_macro_f1"],
                v["selection_macro_f1"],
            ),
        )["kind"]
    )
    risk_kind = min(selections["risk"], key=lambda v: v["selection_log_loss"])["kind"]
    actor_ablation = actor_ablation_candidates[
        max(selections["actor_legacy_ablation"], key=lambda v: v["selection_macro_f1"])["kind"]
    ]
    risk_ablation = risk_ablation_candidates[
        min(selections["risk_legacy_ablation"], key=lambda v: v["selection_log_loss"])["kind"]
    ]
    if profile_ready:
        risk_ablation["background"] = deepcopy(background_parent.value["risk_fallback"])
        risk_ablation["profile_support"] = dict(PROFILE_SUPPORT)
    bundle = {
        "decision_policy": dict(REVIEW_POLICY),
        "actor_automation_threshold": next(
            v["automation_threshold"] for v in selections["actor"] if v["kind"] == actor_kind
        ),
        "actor_evidence_constraint": "verified_delegation_constrains_operational_actor",
        "actor_selection_rule": "Compare raw argmax and a human-calibration 99.5th-percentile threshold. Maximize hard-mode selection F1 with human recall and observed-agent automation recall both >=0.99, within 0.03 overall F1 of best guarded candidate. If no candidate qualifies, maximize the weaker recall then hard-mode F1; deployment requires the eligibility flag. No test selection or probability rescaling.",
        "risk_selection_rule": "Mean log loss across workflow profiles in observed validation_selection; separate observed validation_calibration",
        "risk_training_scope": risk_scope,
        "risk_partition_counts": {k: len(v) for k, v in risk_rows.items()},
        "schema_version": 1,
        "feature_version": FEATURE_VERSION,
        "dataset_hash": manifest["dataset_hash"],
        "data_scope": manifest["data_scope"],
        "competition_data_gate_passed": manifest["competition_data_gate_passed"],
        "seed": seed,
        "sklearn_version": sklearn.__version__,
        "actor": candidates["actor"][actor_kind],
        "risk": candidates["risk"][risk_kind],
        "training_membership_hash": digest(
            {role: [r["sample_id"] for r in rows[role]] for role in TRAIN_ROLES}
        ),
        "selected_on": "validation_selection",
        "calibrated_on": "validation_calibration",
        "metadata_ablation_hash": digest(actor_metadata),
        "actor_legacy_ablation_hash": digest(actor_ablation),
        "risk_legacy_ablation_hash": digest(risk_ablation),
        "source_hashes": {
            name: hashlib.sha256(
                (Path(__file__).resolve().parents[1] / name).read_bytes()
            ).hexdigest()
            for name in ("training/train.py", "dataset/features.py", "backend/predictor.py")
        },
    }
    if "risk_fallback" in candidates:
        fallback_kind = min(selections["risk_fallback"], key=lambda v: v["selection_log_loss"])[
            "kind"
        ]
        bundle["risk_fallback"] = candidates["risk_fallback"][fallback_kind]
        bundle["risk_routing"] = (
            "observed_task_intent model when signed token and authority context are present; behavioural fallback otherwise"
        )
    if profile_ready:
        bundle["risk_background"] = deepcopy(background_parent.value["risk_fallback"])
        bundle["risk_profile_support"] = dict(PROFILE_SUPPORT)
        bundle["background_parent_bundle_hash"] = background_parent.value["bundle_hash"]
        bundle["risk_fallback_partition_counts"] = {k: len(v) for k, v in profile_rows.items()}
        bundle["risk_routing"] = (
            "Task model with verified task; otherwise supported-history model only for >=2 prior proposals, recipient concentration >=0.75 and prior amount CV <=0.25; fixed v2 background elsewhere"
        )
    if profile_ready:
        behaviour_parent = ModelBundle.load(
            Path(__file__).resolve().parents[1]
            / "artifacts/behaviour-recovery-20261129-v4/model.bundle.json"
        )
        shadow = deepcopy(bundle["risk_fallback"])
        shadow["background"] = deepcopy(bundle["risk_background"])
        shadow["profile_support"] = dict(PROFILE_SUPPORT)
        bundle["risk_candidate_ablation_hash"] = digest(shadow)
        bundle["shadow_risk_candidate_kind"] = fallback_kind
        bundle["shadow_risk_candidate_partition_counts"] = bundle["risk_fallback_partition_counts"]
        bundle["risk_fallback"] = deepcopy(behaviour_parent.value["risk_fallback"])
        bundle["risk_background"] = deepcopy(behaviour_parent.value["risk_background"])
        bundle["risk_profile_support"] = deepcopy(behaviour_parent.value["risk_profile_support"])
        bundle["risk_fallback_partition_counts"] = deepcopy(
            behaviour_parent.value["risk_fallback_partition_counts"]
        )
        bundle["behaviour_parent_bundle_hash"] = behaviour_parent.value["bundle_hash"]
        bundle["risk_routing"] = (
            "Newly trained task-aware risk with authority context; fixed v4 behavioural probabilities otherwise. Newly trained behavioural candidates are shadow-only after the v5 ranking regression. Confirmation policy is separate."
        )
    bundle["bundle_hash"] = digest(bundle)
    ModelBundle(bundle)
    output.mkdir(parents=True)
    if profile_ready:
        (output / "risk-candidate-ablation.json").write_bytes(canonical(shadow) + b"\n")
    (output / "model.bundle.json").write_bytes(canonical(bundle) + b"\n")
    (output / "selection.json").write_bytes(
        canonical(
            {
                **selections,
                "selected_actor": actor_kind,
                "selected_risk": risk_kind,
                "actor_constraint_eligible": bool(eligible),
                "actor_reference": reference,
                "test_labels_opened": False,
                "partition_counts": {k: len(v) for k, v in rows.items()},
            }
        )
        + b"\n"
    )
    (output / "actor-metadata-ablation.json").write_bytes(canonical(actor_metadata) + b"\n")
    (output / "actor-legacy-ablation.json").write_bytes(canonical(actor_ablation) + b"\n")
    (output / "risk-legacy-ablation.json").write_bytes(canonical(risk_ablation) + b"\n")
    (output / "model-card.md").write_text(
        f"# Antonlayer model run\n\nData scope: **{manifest['data_scope']}**.\n\n"
        f"Dataset hash: `{manifest['dataset_hash']}`.\n\n"
        f"Actor: {actor_kind}; risk: {risk_kind}. Model selection used validation selection only. "
        "Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.\n\n"
        "The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. "
        "The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. "
        "Serving reports an authority-assisted actor estimate when a fresh registered-agent signature is verified. The signature binds delegation but does not prove the producer of the full session. "
        "The behavioural actor estimate remains visible. Agent subtype is still an estimate. "
        "Selection compares raw argmax and a threshold fitted on human-proxy calibration records, with both human and observed-agent recall guards. It reports the detection tradeoff and does not rescale probabilities. "
        "Without exact verified task approval, recipient changes and payments without history require transaction-bound confirmation. This changes the action policy, not the risk label or probability. Hard authority failures cannot be approved away. "
        "Behaviour-only risk uses event and proposal-history features without signed task evidence. "
        f"Risk training scope: {risk_scope}. Verified task agreement is an authorization signal, not independent fraud evidence. "
        f"Runtime risk routing: {bundle.get('risk_routing', 'single risk model')}. "
        "Simulated traces do not establish real human/agent detection or real fraud performance.\n"
    )
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    bundle = train(args.dataset, args.out, seed=args.seed)
    print(
        json.dumps(
            {
                "model_version": f"trained-{bundle['bundle_hash'][:16]}",
                "actor": bundle["actor"]["kind"],
                "risk": bundle["risk"]["kind"],
                "data_scope": bundle["data_scope"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
