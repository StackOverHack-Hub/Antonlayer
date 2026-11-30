import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_curve,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from backend.decision_policy import behaviour_review
from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model
from backend.scoring import expected_costs, score
from backend.security import Keyring
from dataset.features import extract
from dataset.freeze import load_partition, verify_release
from dataset.records import canonical, context_from_json, digest

ACTORS = ["human", "scripted_bot", "llm_agent"]


def loss(label, action, amount_minor):
    legitimate = {"allow": 0, "step_up": 20, "hold": 150, "block": 500}
    fraudulent = {"allow": 1, "step_up": 0.3, "hold": 0.1, "block": 0}
    return amount_minor / 100 * fraudulent[action] if label else legitimate[action]


def metrics(rows):
    if not rows:
        return {"status": "unavailable", "sessions": 0}
    true = [r["actor_true"] for r in rows]
    predicted = [r["actor_predicted"] for r in rows]
    present = [name for name in ACTORS if name in true]
    y = [int(r["fraud_true"]) for r in rows]
    p = [r["risk_probability"] for r in rows]
    out = {
        "status": "measured",
        "sessions": len(rows),
        "groups": len({r["group_id"] for r in rows}),
        "actor_classes_evaluated": present,
        "actor_macro_f1": float(
            f1_score(true, predicted, labels=present, average="macro", zero_division=0)
        ),
        "actor_recall": {
            name: float(
                recall_score(true, predicted, labels=[name], average=None, zero_division=0)[0]
            )
            if name in true
            else None
            for name in ACTORS
        },
        "actor_confusion_matrix": confusion_matrix(true, predicted, labels=ACTORS).tolist(),
        "fraud_prevalence": float(np.mean(y)),
        "risk_roc_auc": None,
        "risk_pr_auc_average_precision": None,
        "risk_brier": float(brier_score_loss(y, p)),
        "risk_log_loss": float(log_loss(y, p, labels=[0, 1])),
        "reason_coverage": sum(r["has_reasons"] for r in rows) / len(rows),
        "policies": {},
        "metadata_actor_macro_f1": float(
            f1_score(
                true,
                [r["actor_metadata_predicted"] for r in rows],
                labels=present,
                average="macro",
                zero_division=0,
            )
        ),
        "rule_actor_macro_f1": float(
            f1_score(
                true,
                [r["rule_actor_predicted"] for r in rows],
                labels=present,
                average="macro",
                zero_division=0,
            )
        ),
    }
    out["actor_behaviour_macro_f1"] = float(
        f1_score(
            true,
            [r.get("actor_behaviour_predicted", r["actor_predicted"]) for r in rows],
            labels=present,
            average="macro",
            zero_division=0,
        )
    )
    out["verified_actor_evidence_rate"] = sum(
        r.get("actor_evidence") == "verified_agent_request" for r in rows
    ) / len(rows)
    out["actor_metric_basis"] = "behavioural_three_class_prediction"
    out["actor_with_origin_macro_f1"] = float(
        f1_score(
            true,
            [r.get("actor_with_origin_predicted", r["actor_predicted"]) for r in rows],
            labels=present,
            average="macro",
            zero_division=0,
        )
    )
    public = [r for r in rows if not r.get("risk_diagnostic_only", False)]
    out["public_risk_estimate_coverage"] = len(public) / len(rows)
    out["risk_ranking_basis"] = "model_score_including_disclosed_diagnostics"
    out["numeric_trust_score_coverage"] = sum(
        type(r.get("trust_score")) is int and 0 <= r["trust_score"] <= 100 for r in rows
    ) / len(rows)
    out["public_risk_calibration"] = {
        "sessions": len(public),
        "brier": float(
            brier_score_loss(
                [int(r["fraud_true"]) for r in public], [r["risk_probability"] for r in public]
            )
        )
        if public
        else None,
        "log_loss": float(
            log_loss(
                [int(r["fraud_true"]) for r in public],
                [r["risk_probability"] for r in public],
                labels=[0, 1],
            )
        )
        if public
        else None,
    }
    if len(set(y)) == 2:
        out["risk_roc_auc"] = float(roc_auc_score(y, p))
        out["risk_pr_auc_average_precision"] = float(average_precision_score(y, p))
    else:
        out["risk_ranking_status"] = "undefined: this slice contains one risk outcome"
    legitimate = [r for r in rows if not r["fraud_true"]]
    policies = ["allow_all", "rules", "mandate_only", "risk_only", "combined"]
    if all("behaviour_review" in r["actions"] for r in rows):
        policies.append("behaviour_review")
    for policy in policies:
        out["policies"][policy] = {
            "cost_per_1000_inr": 1000 * float(np.mean([r["losses"][policy] for r in rows])),
            "legitimate_action_rates": {
                action: sum(r["actions"][policy] == action for r in legitimate) / len(legitimate)
                if legitimate
                else None
                for action in ("allow", "step_up", "hold", "block")
            },
        }
    out["reliability_bins"] = []
    for i in range(10):
        selected = [r for r in rows if min(int(r["risk_probability"] * 10), 9) == i]
        out["reliability_bins"].append(
            {
                "lower": i / 10,
                "upper": (i + 1) / 10,
                "count": len(selected),
                "mean_prediction": float(np.mean([r["risk_probability"] for r in selected]))
                if selected
                else None,
                "observed_rate": float(np.mean([r["fraud_true"] for r in selected]))
                if selected
                else None,
            }
        )
    return out


def bootstrap(rows, repetitions=250, seed=42):
    groups = defaultdict(list)
    for row in rows:
        groups[row["group_id"]].append(row)
    ids = sorted(groups)
    rng = np.random.default_rng(seed)
    values = defaultdict(list)
    for _ in range(repetitions):
        selected = [row for gid in rng.choice(ids, len(ids), replace=True) for row in groups[gid]]
        present = sorted({r["actor_true"] for r in selected})
        values["actor_macro_f1"].append(
            float(
                f1_score(
                    [r["actor_true"] for r in selected],
                    [r["actor_predicted"] for r in selected],
                    labels=present,
                    average="macro",
                    zero_division=0,
                )
            )
        )
        for baseline in ("allow_all", "rules"):
            values[f"combined_minus_{baseline}_cost_per_1000_inr"].append(
                1000
                * float(
                    np.mean([r["losses"]["combined"] - r["losses"][baseline] for r in selected])
                )
            )
    return {
        "method": "paired group bootstrap",
        "repetitions": repetitions,
        "groups": len(ids),
        "intervals_95": {
            name: [float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))]
            for name, v in values.items()
        },
    }


def evaluate_rows(rows, predictor, metadata_model):
    results = []
    verifier_cache = {}
    for row in rows:
        log = EventLog.model_validate(row["events"])
        context = context_from_json(row["authority"])
        key_id = digest(row["public_keys"])
        if key_id not in verifier_cache:
            verifier_cache[key_id] = Keyring.from_public_keys(row["public_keys"])
        keys = verifier_cache[key_id]
        combined = score(log, keys, context, predictor=predictor)
        rules = score(log, keys, context)
        tx = log.root[-1].transaction
        verification = keys.verify(
            tx,
            log.root[0].session_id,
            log.root[0].principal_id,
            context,
            automation_suspected=False,
        )
        risk = combined.risk_probability
        diagnostic_only = risk is None
        if diagnostic_only:
            risk = combined.diagnostic_risk_score
        costs = expected_costs(tx.amount_minor, risk)
        actions = {
            "allow_all": "allow",
            "rules": rules.action,
            "mandate_only": verification.override or "allow",
            "risk_only": min(costs, key=costs.get),
            "combined": combined.action,
        }
        review_policy = getattr(predictor, "value", {}).get("decision_policy")
        if review_policy:
            actions["behaviour_review"] = behaviour_review(
                log, actions["risk_only"], review_policy
            )[0]
        label = row["labels"]["fraud_or_compromise"]
        features = extract(log, metadata_ablation=True)
        extended = predict_model(metadata_model, features)
        results.append(
            {
                "sample_id": row["sample_id"],
                "group_id": row["metadata"]["group_id"],
                "provenance": row["metadata"]["provenance"],
                "evaluation_config": row["metadata"]["evaluation_config"],
                "hard_mode": row["metadata"]["hard_mode"],
                "actor_true": row["labels"]["actor_class"],
                "actor_predicted": combined.behavioral_agent_class or combined.agent_class,
                "actor_with_origin_predicted": combined.agent_class,
                "actor_behaviour_predicted": combined.behavioral_agent_class
                or combined.agent_class,
                "actor_evidence": combined.actor_evidence,
                "actor_uncertain": combined.actor_uncertain,
                "rule_actor_predicted": rules.agent_class,
                "actor_metadata_predicted": max(extended, key=extended.get),
                "fraud_true": label,
                "risk_probability": risk,
                "risk_diagnostic_only": diagnostic_only,
                "public_risk_probability": combined.risk_probability,
                "trust_score": combined.trust_score,
                "trust_score_basis": combined.trust_score_basis,
                "scoring_contract_version": combined.scoring_contract_version,
                "cost_optimal_action": combined.cost_optimal_action,
                "cost_policy_status": combined.cost_policy_status,
                "action_costs_inr": combined.action_costs_inr,
                "policy_override_reasons": combined.policy_override_reasons,
                "risk_evidence": combined.risk_evidence,
                "actor_verdict": combined.actor_verdict,
                "actions": actions,
                "losses": {
                    name: loss(label, action, tx.amount_minor) for name, action in actions.items()
                },
                "has_reasons": bool(combined.reasons),
                "reason_codes": [r.code for r in combined.reasons],
                "identity_status": combined.identity_status,
                "mandate_status": combined.mandate_status,
                "amount_minor": tx.amount_minor,
                "attack_attempted": row["labels"]["attack_attempted"],
                "attack_succeeded": row["labels"]["attack_succeeded"],
            }
        )
    return results


def plot_results(rows, report, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(11, 8), layout="constrained")
    green = "#225d49"
    confusion = np.array(report["slices"]["all"]["actor_confusion_matrix"])
    axes[0, 0].imshow(confusion, cmap="Greens")
    for i in range(3):
        for j in range(3):
            axes[0, 0].text(j, i, str(confusion[i, j]), ha="center", va="center", color="black")
    axes[0, 0].set(
        xticks=range(3),
        yticks=range(3),
        xticklabels=["Human", "Script", "LLM"],
        yticklabels=["Human", "Script", "LLM"],
        xlabel="Predicted actor",
        ylabel="True actor",
        title="Behavioural actor model",
    )
    y = np.array([int(r["fraud_true"]) for r in rows])
    p = np.array([r["risk_probability"] for r in rows])
    if len(set(y)) == 2:
        fpr, tpr, _ = roc_curve(y, p)
        precision, recall, _ = precision_recall_curve(y, p)
        axes[0, 1].plot(
            fpr, tpr, color=green, label=f"AUC {report['slices']['all']['risk_roc_auc']:.3f}"
        )
        axes[0, 1].plot([0, 1], [0, 1], "--", color="gray", linewidth=1)
        axes[1, 0].plot(
            recall,
            precision,
            color=green,
            label=f"AP {report['slices']['all']['risk_pr_auc_average_precision']:.3f}",
        )
        axes[1, 0].axhline(y.mean(), color="gray", linestyle="--", label="Test prevalence")
        axes[0, 1].legend()
        axes[1, 0].legend()
    axes[0, 1].set(
        xlabel="False-positive rate",
        ylabel="True-positive rate",
        title="Transaction risk ROC",
        xlim=(0, 1),
        ylim=(0, 1),
    )
    axes[1, 0].set(
        xlabel="Recall",
        ylabel="Precision",
        title="Transaction risk precision–recall",
        xlim=(0, 1),
        ylim=(0, 1),
    )
    bins = [b for b in report["slices"]["all"]["reliability_bins"] if b["count"]]
    axes[1, 1].plot([0, 1], [0, 1], "--", color="gray", linewidth=1)
    axes[1, 1].scatter(
        [b["mean_prediction"] for b in bins],
        [b["observed_rate"] for b in bins],
        s=[20 + b["count"] for b in bins],
        color=green,
    )
    axes[1, 1].set(
        xlabel="Mean predicted risk",
        ylabel="Observed positive rate",
        title="Held-out sigmoid reliability",
        xlim=(0, 1),
        ylim=(0, 1),
    )
    fig.suptitle("Antonlayer development evaluation — not bank performance", fontsize=15)
    fig.supxlabel(
        f"{len(rows)} frozen test sessions • {report['dataset']['observed_human_sessions']} consented human sessions in the dataset",
        fontsize=10,
    )
    fig.savefig(output / "evaluation.svg")
    fig.savefig(output / "evaluation.png", dpi=160)
    plt.close(fig)


def write_markdown(report, output):
    summary = report["slices"]["all"]
    lines = [
        "# Frozen development evaluation",
        "",
        f"Data scope: **{report['dataset']['data_scope']}**. Competition data gate: **{report['dataset']['competition_data_gate_passed']}**.",
        "",
        f"{report['dataset']['primary_sessions']} total trainable traces; {report['dataset']['observed_primary_sessions']} observed runs; {report['dataset']['observed_human_sessions']} consented human sessions.",
        "",
        "Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.",
        "",
        f"Dataset hash: `{report['dataset']['dataset_hash']}`. Model: `{report['model_version']}`.",
        "",
        "| Frozen test metric | Value |",
        "| --- | --- |",
        f"| Sessions / groups | {summary['sessions']} / {summary['groups']} |",
        f"| Actor macro-F1 | {summary['actor_macro_f1']:.4f} |",
        f"| Risk ROC-AUC | {summary['risk_roc_auc']} |",
        f"| Risk PR-AUC (average precision) | {summary['risk_pr_auc_average_precision']} |",
        f"| Risk Brier / log loss | {summary['risk_brier']:.4f} / {summary['risk_log_loss']:.4f} |",
        f"| Reason coverage | {summary['reason_coverage']:.1%} |",
        "",
        "| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |",
        "| --- | --- | --- |",
    ]
    for name, policy in summary["policies"].items():
        lines.append(
            f"| {name} | {policy['cost_per_1000_inr']:.2f} | {policy['legitimate_action_rates']['block']:.1%} |"
        )
    lines += [
        "",
        "## Test slices",
        "",
        "| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |",
        "| --- | --- | --- | --- |",
    ]
    for name, values in report["slices"].items():
        lines.append(
            f"| {name} | {values['sessions']} | {values.get('actor_macro_f1', 'unavailable')} | {values.get('risk_roc_auc', 'unavailable')} |"
        )
    delta = report["bootstrap"]["intervals_95"]["combined_minus_rules_cost_per_1000_inr"]
    claim = (
        "The combined policy has lower matrix cost than rules in this development test."
        if delta[1] < 0
        else "The group-bootstrap interval does not establish lower cost than rules in this development test."
    )
    lines += [
        "",
        "## Interpretation",
        "",
        "Actor metrics use the behavioural three-class prediction. Verified-origin constraints are reported separately. "
        "Risk ranking includes explicitly marked diagnostic scores. Public risk-estimate coverage and calibration are reported separately in metrics.json; an abstention is not a fraud probability.",
        "",
        "Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. "
        "The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.",
        "",
        f"Hard-mode actor macro-F1: {report['slices']['hard_mode'].get('actor_macro_f1', 'unavailable')}. "
        "Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.",
        "",
        claim,
        "",
        f"95% paired group-bootstrap cost difference versus rules: [{delta[0]:.2f}, {delta[1]:.2f}] INR per 1,000 sessions.",
        "",
        "The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. "
        "AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.",
        "",
        "Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. "
        "Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.",
        "",
        "![Evaluation plots](evaluation.png)",
        "",
    ]
    (output / "results.md").write_text("\n".join(lines))


def evaluate(
    dataset: Path,
    model_path: Path,
    output: Path,
    *,
    repetitions=250,
    holdout_protocol: Path | None = None,
    holdout_amendment: Path | None = None,
):
    if output.exists():
        raise FileExistsError("Evaluation outputs are immutable; choose a new evaluation name")
    manifest = verify_release(dataset)
    predictor = ModelBundle.load(model_path)
    protocol = None
    amendment = None
    if predictor.value["dataset_hash"] != manifest["dataset_hash"]:
        if holdout_protocol is None:
            raise ValueError("Model and frozen release do not match")
        protocol = json.loads(holdout_protocol.read_text())
        if digest({k: v for k, v in protocol.items() if k != "protocol_hash"}) != protocol.get(
            "protocol_hash"
        ):
            raise ValueError("Holdout protocol checksum changed")
        if not (
            protocol["bundle_hash"] == predictor.value["bundle_hash"]
            and protocol["reference_release_hash"]
            == predictor.value["dataset_hash"]
            == manifest.get("reference_release_hash")
            and protocol["holdout_configuration"] == manifest.get("heldout_config")
        ):
            raise ValueError("Holdout protocol does not bind this model and release")
        test_metadata = load_partition(dataset, "test")
        if any(
            r["events"][0]["timestamp_ms"] <= protocol["registered_at_ms"] for r in test_metadata
        ):
            raise ValueError("External test collection predates fixed-model registration")
        import hashlib

        root = Path(__file__).resolve().parents[1]
        expected_sources = protocol["source_sha256"]
        if holdout_amendment is not None:
            amendment = json.loads(holdout_amendment.read_text())
            if (
                digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
                != amendment.get("amendment_hash")
                or amendment.get("protocol_hash") != protocol["protocol_hash"]
                or amendment.get("bundle_hash") != predictor.value["bundle_hash"]
                or amendment.get("permitted_change") != "group_freeze_contract_compatibility"
            ):
                raise ValueError("Invalid external evaluation repair amendment")
            expected_sources = {**expected_sources, **amendment["source_sha256"]}
        for name, expected in expected_sources.items():
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Registered external evaluation source changed: {name}")
    metadata_model = json.loads((model_path.parent / "actor-metadata-ablation.json").read_text())
    if digest(metadata_model) != predictor.value["metadata_ablation_hash"]:
        raise ValueError("Metadata ablation checksum mismatch")
    rows = evaluate_rows(load_partition(dataset, "test"), predictor, metadata_model)
    slices = {
        "all": rows,
        "familiar": [r for r in rows if r["evaluation_config"] != manifest["heldout_config"]],
        "unseen_configuration": [
            r for r in rows if r["evaluation_config"] == manifest["heldout_config"]
        ],
        "hard_mode": [r for r in rows if r["hard_mode"]],
    }
    for source in ("simulated_trace", "observed_script", "observed_llm", "consented_human"):
        slices[source] = [r for r in rows if r["provenance"] == source]
    report = {
        "version": 1,
        "dataset": {
            k: manifest[k]
            for k in (
                "dataset_hash",
                "data_scope",
                "primary_sessions",
                "observed_primary_sessions",
                "observed_human_sessions",
                "provenance_counts",
                "counts",
                "competition_data_gate_passed",
            )
        },
        "model_version": predictor.version,
        "training_dataset_hash": predictor.value["dataset_hash"],
        "evaluation_type": "registered_external_configuration_holdout"
        if protocol
        else "same_release_test",
        "holdout_protocol_hash": protocol["protocol_hash"] if protocol else None,
        "holdout_amendment_hash": amendment["amendment_hash"] if amendment else None,
        "actor_evidence_constraint": predictor.value.get("actor_evidence_constraint"),
        "bundle_hash": predictor.value["bundle_hash"],
        "slices": {name: metrics(subset) for name, subset in slices.items()},
        "bootstrap": bootstrap(rows, repetitions),
        "test_opened_after_selection": True,
    }
    output.mkdir(parents=True)
    (output / "metrics.json").write_bytes(canonical(report) + b"\n")
    (output / "predictions.jsonl").write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
    write_markdown(report, output)
    plot_results(rows, report, output)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bootstrap", type=int, default=250)
    parser.add_argument("--holdout-protocol", type=Path)
    parser.add_argument("--holdout-amendment", type=Path)
    args = parser.parse_args()
    report = evaluate(
        args.dataset,
        args.model,
        args.out,
        repetitions=args.bootstrap,
        holdout_protocol=args.holdout_protocol,
        holdout_amendment=args.holdout_amendment,
    )
    print(
        json.dumps(
            {
                "model": report["model_version"],
                "all": report["slices"]["all"],
                "competition_data_gate_passed": report["dataset"]["competition_data_gate_passed"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
