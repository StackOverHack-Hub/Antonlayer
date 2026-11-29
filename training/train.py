import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, log_loss
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model
from backend.security import Keyring
from dataset.features import (
    ACTOR_FEATURES,
    FEATURE_VERSION,
    LEGACY_RISK_FEATURES,
    METADATA_FEATURES,
    RISK_FEATURES,
    extract,
)
from dataset.freeze import load_partition, verify_release
from dataset.records import canonical, context_from_json, digest

TRAIN_ROLES = ("train", "validation_calibration", "validation_selection")


def row_features(row, metadata=False):
    return extract(
        EventLog.model_validate(row["events"]),
        metadata_ablation=metadata,
        keyring=Keyring.from_public_keys(row["public_keys"]),
        context=context_from_json(row["authority"]),
    )


def matrix(rows, columns, metadata=False):
    features = [row_features(row, metadata) for row in rows]
    return np.array([[values[c] for c in columns] for values in features], dtype=float)


def fit_export(kind, x, y, features, seed):
    classes = [str(v) for v in sorted(set(y))]
    if kind == "logistic":
        scaler = StandardScaler().fit(x)
        model = LogisticRegression(C=1, max_iter=1500, random_state=seed).fit(
            scaler.transform(x), y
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
    ).fit(x, y)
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
    loss = float(log_loss([int(r["labels"]["fraud_or_compromise"]) for r in selection], calibrated))
    return risk, loss


def train(dataset: Path, output: Path, *, seed=42):
    if output.exists():
        raise FileExistsError("Model runs cannot be overwritten")
    manifest = verify_release(dataset, TRAIN_ROLES)
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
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
    selections = {"actor": [], "risk": []}
    candidates = {"actor": {}, "risk": {}}
    actor_y = np.array([r["labels"]["actor_class"] for r in train_rows])
    with threadpool_limits(limits=1):
        for kind in ("logistic", "forest"):
            actor = fit_export(
                kind, matrix(train_rows, ACTOR_FEATURES), actor_y, ACTOR_FEATURES, seed
            )
            predictions = probabilities(actor, selection)
            labels = [max(p, key=p.get) for p in predictions]
            metric = float(
                f1_score([r["labels"]["actor_class"] for r in selection], labels, average="macro")
            )
            selections["actor"].append({"kind": kind, "selection_macro_f1": metric})
            candidates["actor"][kind] = actor
            risk, loss = fit_calibrated_risk(
                kind, risk_train, risk_cal, risk_selection, RISK_FEATURES, seed
            )
            selections["risk"].append({"kind": kind, "selection_log_loss": loss})
            candidates["risk"][kind] = risk
            if risk_scope == "observed_task_intent":
                fallback, fallback_loss = fit_calibrated_risk(
                    kind,
                    train_rows,
                    rows["validation_calibration"],
                    selection,
                    LEGACY_RISK_FEATURES,
                    seed,
                )
                selections.setdefault("risk_fallback", []).append(
                    {"kind": kind, "selection_log_loss": fallback_loss}
                )
                candidates.setdefault("risk_fallback", {})[kind] = fallback
        # Same split, separately named metadata ablation. Never deployed as the actor model.
        extended = ACTOR_FEATURES + METADATA_FEATURES
        actor_metadata = fit_export(
            "logistic", matrix(train_rows, extended, True), actor_y, extended, seed
        )
    actor_kind = max(selections["actor"], key=lambda v: v["selection_macro_f1"])["kind"]
    risk_kind = min(selections["risk"], key=lambda v: v["selection_log_loss"])["kind"]
    bundle = {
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
    bundle["bundle_hash"] = digest(bundle)
    ModelBundle(bundle)
    output.mkdir(parents=True)
    (output / "model.bundle.json").write_bytes(canonical(bundle) + b"\n")
    (output / "selection.json").write_bytes(
        canonical(
            {
                **selections,
                "selected_actor": actor_kind,
                "selected_risk": risk_kind,
                "test_labels_opened": False,
                "partition_counts": {k: len(v) for k, v in rows.items()},
            }
        )
        + b"\n"
    )
    (output / "actor-metadata-ablation.json").write_bytes(canonical(actor_metadata) + b"\n")
    (output / "model-card.md").write_text(
        f"# Antonlayer model run\n\nData scope: **{manifest['data_scope']}**.\n\n"
        f"Dataset hash: `{manifest['dataset_hash']}`.\n\n"
        f"Actor: {actor_kind}; risk: {risk_kind}. Model selection used validation selection only. "
        "Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.\n\n"
        "The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. "
        "The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. "
        f"Risk training scope: {risk_scope}. Verified task agreement is an authorization signal, not independent fraud evidence. "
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
