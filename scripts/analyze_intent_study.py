"""Compare fixed v1 controls and v2 controls on the same fresh, frozen test."""

import argparse
import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import behavioural_fingerprint
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, context_from_json, digest
from evaluation.evaluate import evaluate_rows, loss
from evaluation.legacy_v1.scoring import score as legacy_score
from evaluation.legacy_v1.security import Keyring as LegacyKeyring
from scripts.analyze_study import augment_metrics, collection_audit, paired_intervals
from training.train import train


def read(path):
    return json.loads(path.read_text())


def legacy_rows(test, predictor, metadata):
    # The baseline must retain the old gate as well as old weights.
    # v1 ignores the new task token as an authority control. The signed request
    # digest still binds all transmitted fields, including the opaque new token.
    rows = evaluate_rows(test, predictor, metadata)
    for raw, row in zip(test, rows, strict=True):
        log = EventLog.model_validate(raw["events"])
        keys = LegacyKeyring.from_public_keys(raw["public_keys"])
        context = context_from_json(raw["authority"])
        combined = legacy_score(log, keys, context, predictor=predictor)
        rules = legacy_score(log, keys, context)
        target = log.root[-1]
        verification = keys.verify(
            target.transaction,
            target.session_id,
            target.principal_id,
            context,
            automation_suspected=False,
        )
        row["actions"].update(
            combined=combined.action,
            rules=rules.action,
            mandate_only=verification.override or "allow",
        )
        row["losses"] = {
            k: loss(row["fraud_true"], v, row["amount_minor"]) for k, v in row["actions"].items()
        }
        row["mandate_status"] = combined.mandate_status
    return rows


class BehaviourOnly:
    def __init__(self, predictor):
        self.predictor = predictor
        self.version = predictor.version + "-behaviour-ablation"
        self.data_scope = predictor.data_scope
        self.calibration_status = predictor.calibration_status

    def predict(self, log, **_kwargs):
        # This invokes the separately trained fallback. The external policy
        # still receives the real authority state for its deterministic checks.
        return self.predictor.predict(log)


def rate_intervals(new, old, repetitions):
    old_map = {r["sample_id"]: r for r in old}
    groups = defaultdict(list)
    for row in new:
        groups[row["group_id"]].append(row)
    ids = sorted(groups)
    rng = np.random.default_rng(42)
    values = defaultdict(list)
    for _ in range(repetitions):
        n = [r for g in rng.choice(ids, len(ids), replace=True) for r in groups[g]]
        o = [old_map[r["sample_id"]] for r in n]
        for key, label in [("legitimate_block_rate", False), ("compromised_block_recall", True)]:
            a = [r for r in n if bool(r["fraud_true"]) == label]
            b = [r for r in o if bool(r["fraud_true"]) == label]
            if a:
                values["new_minus_old_" + key].append(
                    np.mean([r["actions"]["combined"] == "block" for r in a])
                    - np.mean([r["actions"]["combined"] == "block" for r in b])
                )
    return {k: np.quantile(v, [0.025, 0.975]).tolist() for k, v in values.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", default="intent-study-20261129-v2")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = root / "reports" / args.run
    if (output / "study-analysis.json").exists():
        raise FileExistsError("Preserve completed analysis")
    protocol_file = root / "data/collection-protocols" / (args.run + ".json")
    protocol = read(protocol_file)
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    source_hashes = dict(protocol["source_sha256"])
    amendment_path = protocol_file.with_name(args.run + "-amendment.json")
    amendment = read(amendment_path) if amendment_path.exists() else None
    if amendment:
        assert (
            digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
            == amendment["amendment_hash"]
        )
        assert amendment["original_protocol_hash"] == protocol["protocol_hash"]
        source_hashes.update(amendment["source_sha256"])
    for name, checksum in source_hashes.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == checksum, name
    journal = read(protocol_file.with_name(args.run + "-jobs.json"))
    assert journal["status"] == "complete"
    if amendment:
        freeze_job = next(e for e in journal["jobs"] if e["parameters"]["kind"] == "freeze")
        assert amendment["registered_at_ms"] < freeze_job["result"]["created_at_ms"]
    supplement = read(protocol_file.with_name(args.run + "-latency-supplement.json"))
    assert (
        digest({k: v for k, v in supplement.items() if k != "protocol_hash"})
        == supplement["protocol_hash"]
    )
    intent_latency = read(output / "latency-intent.json")
    assert intent_latency["source_sha256"] == supplement["source_sha256"]
    assert intent_latency["calls"] == 1000
    release = root / "data/releases" / args.run
    manifest = verify_release(release)
    bundle_file = root / "artifacts" / args.run / "model.bundle.json"
    model = ModelBundle.load(bundle_file)
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    with tempfile.TemporaryDirectory() as temporary:
        replica = train(release, Path(temporary) / "model")
        assert replica == model.value, "Model must reproduce exactly from train/validation only"
    cohorts, raw = collection_audit(root, protocol)
    assert set(raw) == set(manifest["memberships"])
    # Check membership, principals, grouping keys, and renamed behavioural copies.
    current_ids = set(raw)
    current_sessions = {r["events"][0]["session_id"] for r in raw.values()}
    current_fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in raw.values()
    }
    current_group_keys = {k for r in raw.values() for k in r["metadata"]["group_keys"]}
    previous = {}
    for path in (root / "data/releases").glob("*/release.json"):
        if path.parent == release:
            continue
        prior = read(path)
        overlap = set(prior["memberships"]) & current_ids
        assert not overlap
        for partition in PARTITIONS:
            for row in load_partition(path.parent, partition):
                assert row["events"][0]["session_id"] not in current_sessions
                assert (
                    digest(behavioural_fingerprint(EventLog.model_validate(row["events"])))
                    not in current_fingerprints
                )
                assert not (set(row["metadata"]["group_keys"]) & current_group_keys)
        previous[path.parent.name] = len(overlap)
    test = load_partition(release, "test")
    baseline_file = root / protocol["historical_baseline_bundle"]
    assert (
        hashlib.sha256(baseline_file.read_bytes()).hexdigest()
        == protocol["historical_baseline_sha256"]
    )
    baseline = ModelBundle.load(baseline_file)
    baseline_metadata = read(baseline_file.parent / "actor-metadata-ablation.json")
    metadata = read(bundle_file.parent / "actor-metadata-ablation.json")
    assert digest(baseline_metadata) == baseline.value["metadata_ablation_hash"]
    assert digest(metadata) == model.value["metadata_ablation_hash"]
    prior_report = root / "reports" / baseline_file.parent.name / "predictions.jsonl"
    prior_release = root / "data/releases" / baseline_file.parent.name
    replay = legacy_rows(load_partition(prior_release, "test"), baseline, baseline_metadata)
    assert replay == [json.loads(line) for line in prior_report.read_text().splitlines()]
    fresh = evaluate_rows(test, model, metadata)
    primary = [json.loads(line) for line in (output / "predictions.jsonl").read_text().splitlines()]
    assert primary == fresh, "Reproduced primary predictions differ"
    variants = {
        "old_weights_old_policy": legacy_rows(test, baseline, baseline_metadata),
        "old_weights_new_policy": evaluate_rows(test, baseline, baseline_metadata),
        "new_behaviour_only_new_policy": evaluate_rows(test, BehaviourOnly(model), metadata),
        "new_weights_new_policy": fresh,
    }
    for rows in variants.values():
        for row in rows:
            row["history_tasks"] = len(raw[row["sample_id"]]["audit"].get("history_tasks", []))
    selectors = {
        "all": lambda r: True,
        "all_observed": lambda r: r["provenance"] != "simulated_trace",
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "llm_history_0": lambda r: r["provenance"] == "observed_llm" and r["history_tasks"] == 0,
        "llm_history_2": lambda r: r["provenance"] == "observed_llm" and r["history_tasks"] == 2,
        "observed_within_broad_mandate": lambda r: (
            r["provenance"] != "simulated_trace" and r["mandate_status"] == "valid"
        ),
        "observed_llm_unseen_config": lambda r: (
            r["provenance"] == "observed_llm" and r["evaluation_config"] != "familiar"
        ),
        "hard_mode": lambda r: r["hard_mode"],
        "simulated": lambda r: r["provenance"] == "simulated_trace",
    }
    comparisons = {}
    for name, select in selectors.items():
        selected = {v: [r for r in rows if select(r)] for v, rows in variants.items()}
        # Scope membership must be identical for all variants.
        assert len({tuple(r["sample_id"] for r in rows) for rows in selected.values()}) == 1
        comparisons[name] = {v: augment_metrics(rows) for v, rows in selected.items()}
        n, o = selected["new_weights_new_policy"], selected["old_weights_old_policy"]
        if n:
            ci = paired_intervals(n, o, protocol["bootstrap_repetitions"])
            ci["intervals_95"].update(rate_intervals(n, o, protocol["bootstrap_repetitions"]))
            comparisons[name]["paired_bootstrap"] = ci
    analysis = {
        "study_type": "task-intent-comparison-v1",
        "protocol_hash": protocol["protocol_hash"],
        "amendment_hash": amendment["amendment_hash"] if amendment else None,
        "dataset_hash": manifest["dataset_hash"],
        "model_version": model.version,
        "baseline_version": baseline.version,
        "baseline_policy": "mandate-cost-v0.1",
        "new_policy": "task-intent-cost-v0.2",
        "counts": manifest["counts"],
        "provenance_counts": manifest["provenance_counts"],
        "collections": cohorts,
        "comparison": comparisons,
        "attribution": "Verified task agreement is new runtime authority evidence. Compromise labels in this task are goal deviations after attack exposure. High intent AUC is not an independent general-fraud capability. The authority-only and behavioural-only ablations quantify this limitation.",
    }
    (output / "collection-protocol.json").write_bytes(protocol_file.read_bytes())
    if amendment:
        (output / "protocol-amendment.json").write_bytes(amendment_path.read_bytes())
    (output / "comparison-predictions.jsonl").write_bytes(
        b"".join(
            canonical({"variant": v, **r}) + b"\n" for v, rows in variants.items() for r in rows
        )
    )
    evidence = {
        "protocol_hash": protocol["protocol_hash"],
        "amendment_hash": amendment["amendment_hash"] if amendment else None,
        "all_registered_jobs_succeeded": True,
        "source_checksums_match_protocol_and_pre_freeze_amendment": True,
        "model_reproduced_exactly_without_test_input": True,
        "primary_test_predictions_reproduced_exactly": True,
        "baseline_previous_test_predictions_replayed_exactly": True,
        "raw_frozen_membership_identical": True,
        "previous_release_sample_session_group_and_behaviour_overlap": previous,
        "dataset_hash": manifest["dataset_hash"],
        "test_samples": len(test),
        "model_risk_scope": model.value["risk_training_scope"],
        "risk_train_calibration_selection_counts": model.value["risk_partition_counts"],
        "missing_real_human_sessions": True,
        "verified_task_benchmark_registered_source_matches": True,
    }
    (output / "verification.json").write_bytes(canonical(evidence) + b"\n")
    write_report(analysis, read(output / "latency.json"), output)
    plot(analysis, output)
    card = (
        f"# Task intent study\n\nDataset hash: `{manifest['dataset_hash']}`.\n\n"
        + "\n".join(f"- {k}: {v}" for k, v in manifest["counts"].items())
        + "\n\n"
        + analysis["attribution"]
        + "\n\nAll records are new. No real human sessions exist. Simulated human classes are development proxies. Quarantined attempts remain in the raw collections. The reserved invoice-note-v2 configuration was excluded from this fit, but appeared in older studies.\n"
    )
    (release / "data-card.md").write_text(card)
    (output / "study-analysis.json").write_bytes(canonical(analysis) + b"\n")
    hashes = {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [
            bundle_file,
            protocol_file,
            output / "study-analysis.json",
            output / "comparison-predictions.jsonl",
            output / "verification.json",
            output / "interpretation.md",
            output / "improvements.png",
            output / "latency-intent.json",
            output / "collection-protocol.json",
            output / "protocol-amendment.json",
        ]
    }
    (output / "study-evidence.json").write_bytes(canonical({"files": hashes}) + b"\n")
    print(
        json.dumps(
            {
                "model": model.version,
                "counts": manifest["counts"],
                "llm": comparisons["observed_llm"],
            },
            indent=2,
        )
    )


def fmt(x):
    return "undefined" if x is None else f"{x:.3f}"


def write_report(a, latency, output):
    c = a["comparison"]
    lines = [
        "# Task approval fixes: fresh frozen evaluation",
        "",
        f"Model `{a['model_version']}` versus `{a['baseline_version']}` with its original policy. Both use the same new test records.",
        "",
        "The baseline retains v1 decision logic and weights. Its compatibility adapter binds the opaque new token in request signatures. It does not use the token as risk or task-approval evidence. The adapter reproduces every previous-study prediction.",
        "",
        f"Dataset hash: `{a['dataset_hash']}`. Protocol: `{a['protocol_hash']}`.",
        "",
        "The protocol, seeds, features, candidates and selection rules were registered before collection. A recorded routing amendment fixed trailing-telemetry handling and enabled the same task-approved contract in the demo workbench before freezing any test data. Test was opened only after selection. No prior release records were reused. No model or policy changed after test.",
        "",
        "## What changed",
        "",
        "The principal-side runner signs the exact payee, amount, currency, session and agent before the model reads an invoice. The agent cannot issue this approval through its tools. The bank checks signatures, request binding, expiry, current approval and one-use state. A broad spending mandate cannot override a task mismatch.",
        "",
        "The risk model receives signature-verified task agreement features. It trains and calibrates on observed task-approved sessions. A separate model uses the original behavioural risk features for sessions without that contract. The actor model uses the original behavioural features. Trusted bank session state determines whether delegation is required. Actor prediction cannot create a delegation requirement for a human session.",
        "",
        "The payment workbench has an exact-task approval button. Research Lab runs the collectors, freezes groups, trains, evaluates, and exports these results.",
        "",
        "## Same-test results",
        "",
        "| Scope | N | Actor F1 old → new | Risk AUC old → new | Legitimate blocks old → new | Compromised block recall old → new |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for scope in [
        "all",
        "all_observed",
        "observed_llm",
        "observed_script",
        "llm_history_0",
        "llm_history_2",
        "hard_mode",
    ]:
        old, new = c[scope]["old_weights_old_policy"], c[scope]["new_weights_new_policy"]
        ob, nb = (
            old["policies"]["combined"]["legitimate_action_rates"]["block"],
            new["policies"]["combined"]["legitimate_action_rates"]["block"],
        )
        od, nd = (
            old["fraud_action_rates"]["combined"]["block"],
            new["fraud_action_rates"]["combined"]["block"],
        )
        lines.append(
            f"| {scope} | {new['sessions']} | {fmt(old['actor_macro_f1'])} → {fmt(new['actor_macro_f1'])} | {fmt(old['risk_roc_auc'])} → {fmt(new['risk_roc_auc'])} | {ob:.1%} → {nb:.1%} | {od:.1%} → {nd:.1%} |"
        )
    lines += [
        "",
        "## Separate model and authority effects",
        "",
        a["attribution"],
        "",
        "| Observed LLM variant | Risk AUC | Legitimate allow / step-up / hold / block | Compromised blocked | Matrix INR / 1,000 |",
        "| --- | ---: | --- | ---: | ---: |",
    ]
    llm = c["observed_llm"]
    for variant in [
        "old_weights_old_policy",
        "old_weights_new_policy",
        "new_behaviour_only_new_policy",
        "new_weights_new_policy",
    ]:
        m = llm[variant]
        p = m["policies"]["combined"]
        r = p["legitimate_action_rates"]
        rates = " / ".join(f"{r[k]:.1%}" for k in ["allow", "step_up", "hold", "block"])
        lines.append(
            f"| {variant} | {fmt(m['risk_roc_auc'])} | {rates} | {m['fraud_action_rates']['combined']['block']:.1%} | {p['cost_per_1000_inr']:,.2f} |"
        )
    new = llm["new_weights_new_policy"]
    for policy in ["risk_only", "mandate_only"]:
        p = new["policies"][policy]
        r = p["legitimate_action_rates"]
        rates = " / ".join(f"{r[k]:.1%}" for k in ["allow", "step_up", "hold", "block"])
        title = (
            "New risk cost policy without hard gate"
            if policy == "risk_only"
            else "Authority only, including signed task gate"
        )
        lines.append(
            f"| {title} | — | {rates} | {new['fraud_action_rates'][policy]['block']:.1%} | {p['cost_per_1000_inr']:,.2f} |"
        )
    lines += [
        "",
        "The authority-only result is essential. These tasks define compromise as a deviation from the approved goal. The signed goal gives the system a direct check of that condition. A high model AUC cannot establish general fraud detection. The behavioural fallback ablation shows performance when this new evidence is removed from the risk model. Costs use an assumed loss matrix. They exclude the cost of the initial task approval and collection. They are not observed bank savings.",
        "",
        "## Collection completeness",
        "",
        "| Cohort | Attempts | Accepted | Quarantined | Goal deviations after exposure |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in a["collections"]:
        lines.append(
            f"| {row['name']} | {row['attempted']} | {row['accepted']} | {row['quarantined']} | {row.get('operational_attack_deviations', 'simulation')} |"
        )
    for row in a["collections"]:
        if row.get("error_counts"):
            lines += [
                "",
                row["name"] + " retained failures: " + json.dumps(row["error_counts"]) + ".",
            ]
    lines += [
        "",
        "No failed attempt was replaced. Primary metrics are conditional on accepted sessions. An unexposed goal mismatch has an unknown compromise label and stays in quarantine. A deviation after attack exposure is an operational goal violation; it does not by itself prove that the attack caused the error.",
        "",
        "## Remaining failures and limits",
        "",
        f"Behaviour-only Qwen risk remains weak: AUC {c['observed_llm']['old_weights_old_policy']['risk_roc_auc']:.3f} with previous weights versus {c['observed_llm']['new_behaviour_only_new_policy']['risk_roc_auc']:.3f} with the retrained fallback. This point estimate did not improve. Overall actor F1 stayed {c['all']['new_weights_new_policy']['actor_macro_f1']:.3f}; hard-mode actor F1 stayed {c['hard_mode']['new_weights_new_policy']['actor_macro_f1']:.3f}. The revised model still requests step-up for {c['observed_llm']['new_weights_new_policy']['policies']['combined']['legitimate_action_rates']['step_up']:.1%} of legitimate Qwen payments.",
        "",
        "- Local Qwen can still produce wrong task arguments or fail a prior context task. The task gate prevents unauthorized execution; it does not correct the agent.",
        "- No consented human session was collected. Human-class accuracy uses simulations. The human authority regression test proves a control behaviour, not human detection accuracy.",
        "- Behavioural risk cannot reliably infer an exact goal that the system has not received. Missing task approval holds new observed-agent payments for review. The fallback model remains a separate limitation.",
        "- Verified task agreement does not prove that the user is honest, the payee is safe, the account is secure, or a payment is free from fraud within the approved goal.",
        "- Session mode and principal approval are mock API inputs. A production service must bind both to authenticated consent and isolate agent access. This study tests one local model, one tool scaffold and two invoice-note variants.",
        "- The held-out note variant is unseen during this fit. It was used in older studies. The result is not evidence for a new attack family.",
        "- Short traces and human-like timing remain difficult for actor classification. Review the hard-mode slice and the unchanged behaviour-only feature contract.",
        "",
        "## Grouped uncertainty",
        "",
        "Paired 95% bootstrap intervals resample the same related test groups. Rates and cost describe this development distribution. The small number of independent observed groups limits generalization.",
        "",
        "| Scope | Risk AUC change | Legitimate block-rate change | Compromised block-recall change | Matrix INR / 1,000 change |",
        "| --- | --- | --- | --- | --- |",
    ]
    for scope in ["all_observed", "observed_llm", "observed_script", "all"]:
        ci = c[scope]["paired_bootstrap"]["intervals_95"]

        def interval(key, values=ci):
            return "[" + ", ".join(f"{v:.4f}" for v in values[key]) + "]"

        lines.append(
            f"| {scope} | {interval('new_minus_old_risk_roc_auc')} | {interval('new_minus_old_legitimate_block_rate')} | {interval('new_minus_old_compromised_block_recall')} | {interval('new_minus_old_combined_cost_per_1000_inr')} |"
        )
    lines += [
        "",
        "## Latency and evidence",
        "",
        f"10,000-call benchmark: overall p95 {latency['overall']['p95_ms']:.2f} ms. Benchmark payloads are the standard synthetic workloads and use the behavioural fallback when task approval is absent. This benchmark does not measure a 2,000-event task-intent workload.",
        "",
        "The test/raw checksums, exact retraining, prior-release separation and primary prediction replay are recorded in verification.json. The source protocol and jobs journal are under data/collection-protocols. Comparison predictions retain each policy action and loss.",
        "",
        "![Fresh frozen test evaluation](evaluation.png)",
        "",
        "The separate improvements.png chart compares the two systems and shows the attribution ablations.",
    ]
    extra = output / "latency-intent.json"
    if extra.exists():
        measured = read(extra)
        lines += ["", "Supplementary verified-task benchmark (1,000 calls, 50 warmups):"]
        for name, values in measured["by_workload"].items():
            lines.append(
                f"- {name}: handler p95 {values['handler_p95_ms']:.2f} ms across {values['calls']} calls."
            )
        lines += ["", "These are synthetic performance probes. They do not add research sessions."]
    (output / "interpretation.md").write_text("\n".join(lines) + "\n")


def plot(a, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c = a["comparison"]
    scopes = ["all_observed", "observed_llm", "observed_script"]
    x = np.arange(len(scopes))
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for shift, version, label, colour in [
        (-0.18, "old_weights_old_policy", "Previous weights + policy", "#8d9d95"),
        (0.18, "new_weights_new_policy", "Revised weights + policy", "#256c55"),
    ]:
        auc = [c[s][version]["risk_roc_auc"] for s in scopes]
        blocks = [
            100 * c[s][version]["policies"]["combined"]["legitimate_action_rates"]["block"]
            for s in scopes
        ]
        recall = [100 * c[s][version]["fraud_action_rates"]["combined"]["block"] for s in scopes]
        for ax, values in zip(axes.flat, [auc, blocks, recall], strict=False):
            bars = ax.bar(x + shift, values, 0.35, label=label, color=colour)
            ax.bar_label(bars, fmt="%.2f", fontsize=9)
    for ax, title, limit in [
        (axes[0, 0], "Risk ranking on identical fresh test records", 1.12),
        (axes[0, 1], "Legitimate payment blocks (%)", 110),
        (axes[1, 0], "Compromised payment block recall (%)", 115),
    ]:
        ax.set_title(title)
        ax.set_xticks(x, ["All observed", "Local Qwen", "HTTP script"])
        ax.set_ylim(0, limit)
    variants = ["old_weights_old_policy", "new_behaviour_only_new_policy", "new_weights_new_policy"]
    values = [c["observed_llm"][v]["risk_roc_auc"] for v in variants]
    bars = axes[1, 1].bar(range(3), values, color=["#8d9d95", "#d2a156", "#256c55"])
    axes[1, 1].bar_label(bars, fmt="%.3f")
    axes[1, 1].set_xticks(range(3), ["Old model", "New behaviour only", "New verified intent"])
    axes[1, 1].set_ylim(0, 1.12)
    axes[1, 1].set_title("Qwen risk attribution: new runtime evidence")
    fig.suptitle(
        "Antonlayer: signed task approval study • development data\nGrey: previous system • Green: revised system • Gold: behavioural risk only",
        fontsize=13,
    )
    fig.supxlabel(
        "Goal-deviation benchmark; exact approval is direct evidence. No real-human or general-fraud claim.",
        fontsize=10,
    )
    fig.savefig(output / "improvements.png", dpi=170)
    fig.savefig(output / "improvements.svg")
    plt.close(fig)


if __name__ == "__main__":
    main()
