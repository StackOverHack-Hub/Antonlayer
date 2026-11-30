"""Fit document-context risk and a separate existing-input ablation. Test files stay closed."""

import hashlib
import math
from copy import deepcopy
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score
from threadpoolctl import threadpool_limits

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import expected_costs
from dataset.freeze import load_partition, verify_release
from dataset.preparation_features import ACTOR_LOGIT_FEATURES, PREPARATION_FEATURES
from dataset.records import canonical, digest
from dataset.reference_features import REFERENCE_FEATURES, REFERENCE_VERSION, extract_reference
from training.joint import calibrated, fit_joint, matrix, probabilities
from training.preparation import actor_measures, actor_probabilities
from training.train import TRAIN_ROLES, calibration_scores

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "artifacts/behaviour-ensemble-20261129-v11/model.bundle.json"


def measures(values, rows):
    actions = [
        min(
            expected_costs(r["events"][-1]["transaction"]["amount_minor"], p),
            key=expected_costs(r["events"][-1]["transaction"]["amount_minor"], p).get,
        )
        for p, r in zip(values, rows, strict=True)
    ]
    result = {}
    for name, predicate in [
        ("all", lambda r: True),
        ("llm", lambda r: r["metadata"]["provenance"] == "observed_llm"),
        (
            "llm_history",
            lambda r: (
                r["metadata"]["provenance"] == "observed_llm"
                and r["_feature_cache"]["prior_transactions"] > 0
            ),
        ),
    ]:
        indices = [i for i, r in enumerate(rows) if predicate(r)]
        bad = [i for i in indices if rows[i]["labels"]["fraud_or_compromise"]]
        good = [i for i in indices if not rows[i]["labels"]["fraud_or_compromise"]]
        y = [int(rows[i]["labels"]["fraud_or_compromise"]) for i in indices]
        p = [values[i] for i in indices]
        result[name] = {
            "n": len(indices),
            "compromises": len(bad),
            "legitimate": len(good),
            "tp": int(sum(values[i] >= 0.5 for i in bad)),
            "fp": int(sum(values[i] >= 0.5 for i in good)),
            "holds": sum(actions[i] == "hold" for i in good),
            "blocks": sum(actions[i] == "block" for i in good),
            "brier": float(np.mean([(a - b) ** 2 for a, b in zip(p, y, strict=True)]))
            if indices
            else None,
            "log_loss": float(log_loss(y, p, labels=[0, 1])) if indices else None,
            "auc": float(roc_auc_score(y, p)) if len(set(y)) == 2 else None,
        }
    return result


def fit_risk(kind, columns, rr, seed):
    model = fit_joint(
        kind,
        matrix(rr["train"], columns),
        np.array([int(r["labels"]["fraud_or_compromise"]) for r in rr["train"]]),
        columns,
        seed,
    )
    values = [p["1"] for p in probabilities(model, rr["validation_calibration"])]
    cal = LogisticRegression(C=1, max_iter=1000, random_state=seed).fit(
        calibration_scores(values),
        [int(r["labels"]["fraud_or_compromise"]) for r in rr["validation_calibration"]],
    )
    model["calibration"] = {
        "method": "heldout_sigmoid",
        "slope": float(cal.coef_[0, 0]),
        "intercept": float(cal.intercept_[0]),
        "samples": len(values),
    }
    return model


def train_reference(dataset, output, *, seed=42):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Preserve trained artifacts")
    manifest = verify_release(dataset, TRAIN_ROLES)
    rows = {role: load_partition(dataset, role) for role in TRAIN_ROLES}
    for rr in rows.values():
        for r in rr:
            r["_feature_cache"] = extract_reference(EventLog.model_validate(r["events"]))
    parent = ModelBundle.load(PARENT)
    supported = {
        role: [r for r in rr if r["_feature_cache"]["reference_supported"]]
        for role, rr in rows.items()
    }
    if any(len({r["labels"]["fraud_or_compromise"] for r in rr}) != 2 for rr in supported.values()):
        raise ValueError("Reference training, calibration and selection need both outcomes")
    selection = supported["validation_selection"]
    base = measures(
        [parent.predict(EventLog.model_validate(r["events"]))[1] for r in selection], selection
    )
    candidates = {}
    entries = []
    with threadpool_limits(1):
        for kind in ["logistic", "forest", "extra"]:
            for name, cols in [
                ("reference", REFERENCE_FEATURES),
                ("joint", PREPARATION_FEATURES + REFERENCE_FEATURES),
            ]:
                model = fit_risk(kind, cols, supported, seed)
                key = f"{kind}-{name}"
                candidates[key] = model
                entries.append({"kind": key, **measures(calibrated(model, selection), selection)})
        eligible = [
            e
            for e in entries
            if all(
                e[k]["tp"] >= base[k]["tp"]
                and e[k]["fp"] <= base[k]["fp"]
                and e[k]["holds"] <= base[k]["holds"]
                and e[k]["blocks"] <= base[k]["blocks"]
                for k in ["all", "llm", "llm_history"]
            )
        ]
        if not eligible:
            raise ValueError("No reference model passes recall, false-flag and raw friction guards")
        chosen = min(
            eligible,
            key=lambda e: (
                -e["llm_history"]["tp"],
                -e["llm"]["tp"],
                e["all"]["holds"] + e["all"]["blocks"],
                e["all"]["log_loss"],
            ),
        )
        # Independent same-input retraining control. Reference fields never enter this fit.
        observed = {
            role: [r for r in rr if r["metadata"]["provenance"].startswith("observed")]
            for role, rr in rows.items()
        }
        behaviour_models = {}
        behaviour_entries = []
        for kind in ["logistic", "forest", "extra"]:
            m = fit_risk(kind, PREPARATION_FEATURES, observed, seed)
            behaviour_models[kind] = m
            behaviour_entries.append(
                {
                    "kind": kind,
                    **measures(
                        calibrated(m, observed["validation_selection"]),
                        observed["validation_selection"],
                    ),
                }
            )
        behaviour_choice = min(
            behaviour_entries, key=lambda e: (-e["llm_history"]["tp"], e["all"]["log_loss"])
        )["kind"]
        actor = deepcopy(parent.value["actor"])
        cal_rows = rows["validation_calibration"]
        raw = probabilities(actor, cal_rows)
        human_indices = [i for i, a in enumerate(raw) if max(a, key=a.get) == "human"]

        def objective(t):
            logits = np.array(
                [
                    [
                        math.log(max(raw[i][k], 1e-9)) / t
                        for k in ["human", "llm_agent", "scripted_bot"]
                    ]
                    for i in human_indices
                ]
            )
            logits -= logits.max(axis=1, keepdims=True)
            p = np.exp(logits)
            p /= p.sum(axis=1, keepdims=True)
            return log_loss(
                [cal_rows[i]["labels"]["actor_class"] for i in human_indices],
                p,
                labels=["human", "llm_agent", "scripted_bot"],
            )

        t = float(minimize_scalar(objective, bounds=(1.0, 8.0), method="bounded").x)
        cal = {
            "kind": "logistic",
            "features": ACTOR_LOGIT_FEATURES,
            "classes": ["human", "llm_agent", "scripted_bot"],
            "human_top_only": True,
            "mean": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "coef": [[float(i == j) / t for j in range(3)] for i in range(3)],
            "intercept": [0.0, 0.0, 0.0],
        }
        actor_candidates = {
            "parent": parent.value.get("actor_calibration"),
            "refitted_temperature": cal,
        }
        actor_entries = [
            {
                "kind": name,
                **actor_measures(
                    actor_probabilities(actor, c, rows["validation_selection"]),
                    rows["validation_selection"],
                ),
            }
            for name, c in actor_candidates.items()
        ]
        actor_choice = min(actor_entries, key=lambda e: e["log_loss"])["kind"]
    b = deepcopy(parent.value)
    b.pop("bundle_hash")
    b.update(
        feature_version=REFERENCE_VERSION,
        dataset_hash=manifest["dataset_hash"],
        actor_calibration=actor_candidates[actor_choice],
        risk_reference=candidates[chosen["kind"]],
        reference_parent_bundle_hash=parent.value["bundle_hash"],
        reference_role_counts={role: len(rr) for role, rr in supported.items()},
        reference_training_sources={
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                Path(__file__),
                ROOT / "dataset/reference_features.py",
                ROOT / "backend/predictor.py",
                ROOT / "dataset/reference_release.py",
            ]
        },
        reference_selection_rule="Preserve all/LLM/history TP at fixed .5 and do not increase false flags, raw holds or raw blocks on selection. Maximize history TP, then LLM TP; minimize raw holds+blocks and log loss. Policy stays exactly v11.",
    )
    b["bundle_hash"] = digest(b)
    ModelBundle(b)
    output.mkdir(parents=True)
    for name, v in [
        ("model.bundle.json", b),
        (
            "actor-metadata-ablation.json",
            __import__("json").loads((PARENT.parent / "actor-metadata-ablation.json").read_text()),
        ),
        ("reference-behaviour-ablation.json", behaviour_models[behaviour_choice]),
        (
            "selection.json",
            {
                "test_labels_opened": False,
                "selected_reference": chosen["kind"],
                "reference": entries,
                "parent_on_selection": base,
                "selected_actor": actor_choice,
                "actor": actor_entries,
                "behaviour_ablation": behaviour_entries,
                "selected_behaviour_ablation": behaviour_choice,
            },
        ),
    ]:
        (output / name).write_bytes(canonical(v) + b"\n")
    (output / "model-card.md").write_text(
        "# Invoice-reference risk study\n\nThe new head uses observed document fields logged before a proposal. It does not use signed goals, actor labels, channels, untrusted notes, or outcome labels as inputs. Invoice context is not authorization. Missing context retains exact v11 behaviour risk. Actor temperature is recalibrated while every raw class remains unchanged. Policy is unchanged. Source and reference-poisoning diagnostics must be reported separately.\n"
    )
    return b
