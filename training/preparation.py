"""Observed workflow risk, calibrated actor uncertainty, and validation cost selection."""

import hashlib
import math
from copy import deepcopy
from pathlib import Path

import numpy as np
import sklearn
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, log_loss, roc_auc_score
from threadpoolctl import threadpool_limits

from backend.decision_policy import REVIEW_HOLD_POLICY
from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model
from backend.scoring import expected_costs
from backend.security import Keyring
from dataset.features import (
    ACTOR_FEATURES,
    BEHAVIOUR_RISK_FEATURES,
    METADATA_FEATURES,
    RISK_FEATURES,
    extract,
)
from dataset.freeze import load_partition, verify_release
from dataset.joint_features import JOINT_ACTOR_FEATURES
from dataset.preparation_features import (
    ACTOR_LOGIT_FEATURES,
    PREPARATION_FEATURES,
    PREPARATION_VERSION,
    extract_preparation,
)
from dataset.records import canonical, context_from_json, digest
from evaluation.evaluate import loss
from training.joint import calibrated, fit_joint, matrix, probabilities
from training.train import TRAIN_ROLES, calibration_scores, fit_calibrated_risk, fit_export

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "artifacts/behaviour-models-20261129-v7/model.bundle.json"


def actor_probabilities(model, calibration, rows):
    p = probabilities(model, rows)
    if calibration is None:
        return p
    return [
        predict_model(
            calibration, {f"log_p_{k}": math.log(max(v, 1e-9)) for k, v in values.items()}
        )
        if not calibration.get("human_top_only") or max(values, key=values.get) == "human"
        else values
        for values in p
    ]


def actor_measures(p, rows):
    labels = ["human", "llm_agent", "scripted_bot"]
    truth = [r["labels"]["actor_class"] for r in rows]
    pred = [max(x, key=x.get) for x in p]
    humans = [i for i, r in enumerate(rows) if r["labels"]["actor_class"] == "human"]
    observed = [i for i, r in enumerate(rows) if r["metadata"]["provenance"].startswith("observed")]
    benign = [
        i
        for i, r in enumerate(rows)
        if r["metadata"]["hard_mode"] and not r["labels"]["fraud_or_compromise"]
    ]
    return {
        "macro_f1": float(f1_score(truth, pred, average="macro")),
        "log_loss": float(log_loss(truth, [[x[k] for k in labels] for x in p], labels=labels)),
        "brier": float(
            np.mean(
                [
                    sum((x[k] - int(t == k)) ** 2 for k in labels)
                    for x, t in zip(p, truth, strict=True)
                ]
            )
        ),
        "human_recall": sum(pred[i] == "human" for i in humans) / max(len(humans), 1),
        "observed_automation_recall": sum(pred[i] != "human" for i in observed)
        / max(len(observed), 1),
        "benign_hard_confident_human_rate": sum(
            x["human"] >= 0.8 for i, x in enumerate(p) if i in set(benign)
        )
        / max(len(benign), 1),
    }


def risk_measures(values, rows):
    llm = [i for i, r in enumerate(rows) if r["metadata"]["provenance"] == "observed_llm"]
    y = [int(r["labels"]["fraud_or_compromise"]) for r in rows]
    bad = [i for i in llm if y[i]]
    good = [i for i in llm if not y[i]]
    actions = [
        min(
            expected_costs(r["events"][-1]["transaction"]["amount_minor"], p),
            key=expected_costs(r["events"][-1]["transaction"]["amount_minor"], p).get,
        )
        for r, p in zip(rows, values, strict=True)
    ]
    profiles = sorted(
        {
            (
                r["metadata"].get("workflow_profile", "random"),
                r["_feature_cache"]["prior_transactions"] == 0,
            )
            for r in rows
        }
    )
    scripted_bad = [
        i for i, r in enumerate(rows) if y[i] and r["metadata"]["provenance"] == "observed_script"
    ]
    return {
        "observed_recall_at_half": sum(p >= 0.5 for p, t in zip(values, y, strict=True) if t)
        / max(sum(y), 1),
        "scripted_recall_at_half": sum(values[i] >= 0.5 for i in scripted_bad)
        / max(len(scripted_bad), 1),
        "llm_recall_at_half": sum(values[i] >= 0.5 for i in bad) / max(len(bad), 1),
        "llm_false_flags": sum(values[i] >= 0.5 for i in good),
        "llm_false_flag_rate_at_half": sum(values[i] >= 0.5 for i in good) / max(len(good), 1),
        "llm_legitimate_hold_rate": sum(actions[i] == "hold" for i in good) / max(len(good), 1),
        "llm_legitimate_block_rate": sum(actions[i] == "block" for i in good) / max(len(good), 1),
        "llm_auc": float(roc_auc_score([y[i] for i in llm], [values[i] for i in llm]))
        if len({y[i] for i in llm}) == 2
        else None,
        "log_loss": float(
            np.mean(
                [
                    log_loss(
                        [
                            y[i]
                            for i, r in enumerate(rows)
                            if (
                                r["metadata"].get("workflow_profile", "random"),
                                r["_feature_cache"]["prior_transactions"] == 0,
                            )
                            == profile
                        ],
                        [
                            values[i]
                            for i, r in enumerate(rows)
                            if (
                                r["metadata"].get("workflow_profile", "random"),
                                r["_feature_cache"]["prior_transactions"] == 0,
                            )
                            == profile
                        ],
                        labels=[0, 1],
                    )
                    for profile in profiles
                ]
            )
        ),
        "brier": float(np.mean([(p - t) ** 2 for p, t in zip(values, y, strict=True)])),
        "matrix_loss": float(
            np.mean(
                [
                    loss(bool(t), a, r["events"][-1]["transaction"]["amount_minor"])
                    for t, a, r in zip(y, actions, rows, strict=True)
                ]
            )
        ),
        "llm_compromises": len(bad),
        "llm_legitimate": len(good),
        "samples": len(rows),
    }


def train_preparation(dataset, output, *, seed=42):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Preserve model runs")
    manifest = verify_release(dataset, TRAIN_ROLES)
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
    for members in rows.values():
        for r in members:
            r["_feature_cache"] = extract_preparation(
                EventLog.model_validate(r["events"]),
                keyring=Keyring.from_public_keys(r["public_keys"]),
                context=context_from_json(r["authority"]),
            )
    parent = ModelBundle.load(PARENT)
    supported = {
        role: [
            r
            for r in members
            if r["metadata"]["provenance"] in {"observed_llm", "observed_script"}
            and r["_feature_cache"]["preparation_observed_support"] == 1
        ]
        for role, members in rows.items()
    }
    for role, rr in supported.items():
        if len({r["labels"]["fraud_or_compromise"] for r in rr}) != 2:
            raise ValueError(f"Both observed risk outcomes required in {role}")
    selection = rows["validation_selection"]
    actor_candidates = {}
    actor_entries = []
    y = np.array([r["labels"]["actor_class"] for r in rows["train"]])
    with threadpool_limits(1):
        # Preserve every parent class decision. Fit only probability temperature.
        model = deepcopy(parent.value["actor"])
        cal_rows = rows["validation_calibration"]

        def temperature_model(t):
            return {
                "kind": "logistic",
                "human_top_only": True,
                "features": ACTOR_LOGIT_FEATURES,
                "classes": ["human", "llm_agent", "scripted_bot"],
                "mean": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0],
                "coef": [[float(i == j) / t for j in range(3)] for i in range(3)],
                "intercept": [0.0, 0.0, 0.0],
            }

        all_cal = probabilities(model, cal_rows)
        selected_cal = [i for i, p in enumerate(all_cal) if max(p, key=p.get) == "human"]
        raw_cal = [all_cal[i] for i in selected_cal]
        cal_truth = [cal_rows[i]["labels"]["actor_class"] for i in selected_cal]

        def objective(t):
            logits = np.array(
                [
                    [math.log(max(p[k], 1e-9)) / t for k in ["human", "llm_agent", "scripted_bot"]]
                    for p in raw_cal
                ]
            )
            logits -= logits.max(axis=1, keepdims=True)
            probs = np.exp(logits)
            probs /= probs.sum(axis=1, keepdims=True)
            return log_loss(cal_truth, probs, labels=["human", "llm_agent", "scripted_bot"])

        fitted = minimize_scalar(objective, bounds=(1.0, 8.0), method="bounded")
        for name, calibration in [
            ("fixed-v7-raw", None),
            ("fixed-v7-temperature", temperature_model(float(fitted.x))),
        ]:
            actor_candidates[name] = (model, calibration)
            actor_entries.append(
                {
                    "kind": name,
                    "temperature": float(fitted.x) if calibration else 1.0,
                    **actor_measures(actor_probabilities(model, calibration, selection), selection),
                }
            )
        actor_choice = min(actor_entries, key=lambda e: e["log_loss"])
        chosen_actor, chosen_cal = actor_candidates[actor_choice["kind"]]
        for members in supported.values():
            for r in members:
                a, p = parent.predict(EventLog.model_validate(r["events"]))
                r["_parent_llm"] = max(a, key=a.get) == "llm_agent"
                r["_parent_risk"] = p
        vals = supported["validation_selection"]
        base_p = [parent.predict(EventLog.model_validate(r["events"]))[1] for r in vals]
        risk_entries = [{"kind": "fixed-v7", **risk_measures(base_p, vals)}]
        risk_candidates = {}
        for scope in ["observed", "llm"]:
            rr = {
                role: [
                    r
                    for r in members
                    if scope == "observed" or r["metadata"]["provenance"] == "observed_llm"
                ]
                for role, members in supported.items()
            }
            if any(
                len({r["labels"]["fraud_or_compromise"] for r in members}) != 2
                for members in rr.values()
            ):
                continue
            for feature_name, columns in [
                ("payment", BEHAVIOUR_RISK_FEATURES),
                ("joint", JOINT_ACTOR_FEATURES),
                ("planning", PREPARATION_FEATURES),
            ]:
                for kind in ["logistic", "forest", "extra"]:
                    model = fit_joint(
                        kind,
                        matrix(rr["train"], columns),
                        np.array([int(r["labels"]["fraud_or_compromise"]) for r in rr["train"]]),
                        columns,
                        seed,
                    )
                    cal = LogisticRegression(C=1, max_iter=1000, random_state=seed).fit(
                        calibration_scores(
                            [p["1"] for p in probabilities(model, rr["validation_calibration"])]
                        ),
                        [
                            int(r["labels"]["fraud_or_compromise"])
                            for r in rr["validation_calibration"]
                        ],
                    )
                    model["calibration"] = {
                        "method": "heldout_sigmoid",
                        "slope": float(cal.coef_[0, 0]),
                        "intercept": float(cal.intercept_[0]),
                        "samples": len(rr["validation_calibration"]),
                    }
                    name = f"{kind}-{scope}-{feature_name}"
                    risk_candidates[name] = model
                    risk_entries.append(
                        {
                            "kind": name,
                            "features": feature_name,
                            **risk_measures(
                                [
                                    max(p, r["_parent_risk"])
                                    if r["_parent_llm"]
                                    else r["_parent_risk"]
                                    for p, r in zip(calibrated(model, vals), vals, strict=True)
                                ],
                                vals,
                            ),
                        }
                    )
        base = risk_entries[0]
        guarded = [
            e
            for e in risk_entries
            if e["observed_recall_at_half"] >= base["observed_recall_at_half"]
            and e["scripted_recall_at_half"] >= base["scripted_recall_at_half"]
            and e["llm_recall_at_half"] >= base["llm_recall_at_half"]
            and e["llm_false_flags"] <= base["llm_false_flags"] + 1
            and e["llm_legitimate_hold_rate"] + e["llm_legitimate_block_rate"]
            <= base["llm_legitimate_hold_rate"] + base["llm_legitimate_block_rate"]
            and e["llm_legitimate_block_rate"] <= base["llm_legitimate_block_rate"]
        ]
        # Retain the parent if no refit improves cost without the stated recall/friction guards.
        risk_choice = min(
            guarded, key=lambda e: (-e["llm_recall_at_half"], e["matrix_loss"], e["log_loss"])
        )
        task_models = {}
        task_entries = []
        for kind in ["logistic", "forest"]:
            task_models[kind], task_loss = fit_calibrated_risk(
                kind,
                supported["train"],
                supported["validation_calibration"],
                supported["validation_selection"],
                RISK_FEATURES,
                seed,
            )
            task_entries.append({"kind": kind, "log_loss": task_loss})
        task_choice = min(task_entries, key=lambda e: e["log_loss"])["kind"]
        metadata_columns = ACTOR_FEATURES + METADATA_FEATURES
        meta_x = np.array(
            [
                [v[c] for c in metadata_columns]
                for v in [
                    extract(EventLog.model_validate(r["events"]), metadata_ablation=True)
                    for r in rows["train"]
                ]
            ]
        )
        metadata = fit_export("logistic", meta_x, y, metadata_columns, seed)
    b = deepcopy(parent.value)
    for k in ["bundle_hash", "joint_ablation_hash", "metadata_ablation_hash", "actor_calibration"]:
        b.pop(k, None)
    b.update(
        {
            "feature_version": PREPARATION_VERSION,
            "dataset_hash": manifest["dataset_hash"],
            "data_scope": manifest["data_scope"],
            "competition_data_gate_passed": manifest["competition_data_gate_passed"],
            "seed": seed,
            "sklearn_version": sklearn.__version__,
            "actor": chosen_actor,
            "risk_observed_actor_gate": "llm_argmax",
            "risk_observed_conservative": risk_choice["kind"] != "fixed-v7",
            "actor_automation_threshold": None,
            "actor_assessment_version": "selective-actor-v1",
            "risk": task_models[task_choice],
            "decision_policy": dict(REVIEW_HOLD_POLICY),
            "behaviour_risk_frozen": risk_choice["kind"] == "fixed-v7",
            "behaviour_parent_bundle_hash": parent.value["bundle_hash"],
            "training_membership_hash": digest(
                {role: [r["sample_id"] for r in members] for role, members in rows.items()}
            ),
            "risk_partition_counts": {role: len(rr) for role, rr in supported.items()},
            "actor_selection_rule": "Keep the fixed v7 actor class decisions. Fit scalar temperature for parent-human predictions on calibration roles, choose raw or calibrated on selection log loss. Calibration preserves argmax and ties. Raw detection and confidence remain separate.",
            "risk_selection_rule": "Apply the learned LLM risk path only when uncalibrated fixed-v7 actor argmax is LLM and preparation is supported. Otherwise retain exact prior risk. Within the gate, use max(prior risk, new calibrated branch). The score is a conservative ensemble, not a calibrated posterior. Fixed-v7 candidate. Preserve validation observed, scripted and LLM recall at .5, at most one additional validation LLM false flag, and no increase in total legitimate LLM holds plus blocks, and no increase in blocks. Report raw holds separately. Maximize LLM recall, then minimize matrix loss and profile log loss. No threshold tuning.",
            "risk_routing": "Observed preparation scaffold supports the learned behaviour model even without prior payments. Other inputs preserve v7 risk routing. Verified task context uses separately retrained task-aware risk.",
            "metadata_ablation_hash": digest(metadata),
            "selected_on": "validation_selection",
            "calibrated_on": "validation_calibration",
            "source_hashes": {
                name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                for name in [
                    "training/preparation.py",
                    "dataset/preparation_features.py",
                    "backend/predictor.py",
                    "backend/decision_policy.py",
                    "dataset/freeze.py",
                ]
            },
        }
    )
    if chosen_cal is not None:
        b["actor_calibration"] = chosen_cal
    if risk_choice["kind"] != "fixed-v7":
        b["risk_observed"] = risk_candidates[risk_choice["kind"]]
    payment = [e for e in risk_entries if e.get("features") == "payment"]
    payment_choice = min(payment, key=lambda e: (e["matrix_loss"], e["log_loss"]))
    ablation = {
        "risk": risk_candidates[payment_choice["kind"]],
        "actor": deepcopy(parent.value["actor"]),
    }
    b["preparation_ablation_hash"] = digest(ablation)
    b["bundle_hash"] = digest(b)
    ModelBundle(b)
    output.mkdir(parents=True)
    for filename, value in [
        ("model.bundle.json", b),
        ("actor-metadata-ablation.json", metadata),
        ("preparation-ablation.json", ablation),
        (
            "selection.json",
            {
                "actor": actor_entries,
                "risk_observed": risk_entries,
                "risk": task_entries,
                "selected_actor": actor_choice["kind"],
                "selected_risk_observed": risk_choice["kind"],
                "selected_risk": task_choice,
                "actor_constraint_eligible": True,
                "risk_guards_passed": True,
                "test_labels_opened": False,
                "payment_ablation": payment_choice["kind"],
            },
        ),
    ]:
        (output / filename).write_bytes(canonical(value) + b"\n")
    (output / "model-card.md").write_text(
        "# Preparation study\n\nActor: "
        + actor_choice["kind"]
        + ". Risk: "
        + risk_choice["kind"]
        + ".\n\nModels use observed prefixes. Behaviour risk is a conservative maximum of the parent score and the new calibrated branch inside the learned LLM class gate. The maximum is not a calibrated posterior. Actor probability calibration and unresolved assessments do not prove identity. Hold-to-confirmation is a separate policy change. Test files are not opened during fitting or selection.\n"
    )
    return b
