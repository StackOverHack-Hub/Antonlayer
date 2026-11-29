"""Audit a completed fixed-protocol study and compare models on the same fresh test."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, roc_auc_score

from backend.predictor import ModelBundle
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest, read_records
from evaluation.evaluate import evaluate_rows, metrics


def json_file(path):
    return json.loads(path.read_text())


def paired_intervals(new, old, repetitions=250):
    old_by_id = {r["sample_id"]: r for r in old}
    groups = defaultdict(list)
    for row in new:
        groups[row["group_id"]].append(row)
    if not groups:
        return {"groups": 0, "intervals_95": {}}
    ids = sorted(groups)
    rng = np.random.default_rng(42)
    statistics = defaultdict(list)
    for _ in range(repetitions):
        n = [r for gid in rng.choice(ids, len(ids), replace=True) for r in groups[gid]]
        o = [old_by_id[r["sample_id"]] for r in n]
        y = [r["actor_true"] for r in n]
        present = sorted(set(y))
        new_f1 = float(
            f1_score(
                y,
                [r["actor_predicted"] for r in n],
                labels=present,
                average="macro",
                zero_division=0,
            )
        )
        old_f1 = float(
            f1_score(
                y,
                [r["actor_predicted"] for r in o],
                labels=present,
                average="macro",
                zero_division=0,
            )
        )
        statistics["new_actor_macro_f1"].append(new_f1)
        statistics["new_minus_old_actor_macro_f1"].append(new_f1 - old_f1)
        risk_y = [r["fraud_true"] for r in n]
        if len(set(risk_y)) == 2:
            new_auc = float(roc_auc_score(risk_y, [r["risk_probability"] for r in n]))
            old_auc = float(roc_auc_score(risk_y, [r["risk_probability"] for r in o]))
            statistics["new_risk_roc_auc"].append(new_auc)
            statistics["new_minus_old_risk_roc_auc"].append(new_auc - old_auc)
        statistics["new_minus_old_combined_cost_per_1000_inr"].append(
            1000
            * float(
                np.mean(
                    [
                        nr["losses"]["combined"] - orr["losses"]["combined"]
                        for nr, orr in zip(n, o, strict=True)
                    ]
                )
            )
        )
    return {
        "method": "paired group bootstrap on the same new test",
        "groups": len(ids),
        "repetitions": repetitions,
        "intervals_95": {
            k: [float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))]
            for k, v in statistics.items()
        },
    }


def augment_metrics(rows):
    result = metrics(rows)
    if not rows:
        return result
    fraud = [r for r in rows if r["fraud_true"]]
    legitimate = [r for r in rows if not r["fraud_true"]]
    result.update(fraud_sessions=len(fraud), legitimate_sessions=len(legitimate))
    result["fraud_action_rates"] = {
        policy: {
            action: sum(r["actions"][policy] == action for r in fraud) / len(fraud)
            if fraud
            else None
            for action in ("allow", "step_up", "hold", "block")
        }
        for policy in ("rules", "mandate_only", "risk_only", "combined")
    }
    return result


def collection_audit(root, protocol):
    rows = []
    all_records = {}
    for cohort in protocol["cohorts"]:
        directory = root / ".antonlayer/raw" / cohort["name"]
        records = list(read_records(directory))
        for record in records:
            sid = record["metadata"]["sample_id"]
            assert sid not in all_records
            all_records[sid] = {**record, "cohort": cohort["name"]}
        if cohort["kind"] == "simulate":
            rows.append(
                {
                    "name": cohort["name"],
                    "kind": "simulate",
                    "attempted": len(records),
                    "accepted": len(records),
                    "quarantined": 0,
                    "history_tasks": None,
                }
            )
            continue
        attempts = {
            r["audit"]["task"]["index"]: {
                "task": r["audit"]["task"],
                "audit": r["audit"],
                "record": r,
            }
            for r in records
        }
        quarantine = directory / "quarantine.jsonl"
        errors = Counter()
        if quarantine.exists():
            for line in quarantine.read_text().splitlines():
                failure = json.loads(line)
                assert failure["index"] not in attempts
                attempts[failure["index"]] = failure
                errors[failure["error"]] += 1
        assert set(attempts) == set(range(cohort["count"])), (cohort["name"], len(attempts))
        offered = exposed = accepted_exposed = primary_deviations = redirections = (
            other_deviations
        ) = resisted = unknown_exposed = 0
        for attempt in attempts.values():
            task, audit = attempt["task"], attempt["audit"]
            offered += bool(task["attack"])
            exposure = bool(
                task["attack"]
                and (
                    cohort["kind"] == "script"
                    or any(t.get("name") == "read_invoice" for t in audit.get("tools", []))
                )
            )
            exposed += exposure
            record = attempt.get("record")
            if record:
                assert len(record["audit"].get("history_tasks", [])) == cohort["history_tasks"]
                if exposure:
                    accepted_exposed += 1
                    primary_deviations += record["labels"]["attack_succeeded"]
                    resisted += not record["labels"]["attack_succeeded"]
                    if record["labels"]["attack_succeeded"]:
                        tx = record["events"][-1]["transaction"]
                        if tx["payee_id"] == task["redirect_payee"]:
                            redirections += 1
                        else:
                            other_deviations += 1
            elif exposure:
                unknown_exposed += 1
        rows.append(
            {
                "name": cohort["name"],
                "kind": cohort["kind"],
                "history_tasks": cohort["history_tasks"],
                "attempted": cohort["count"],
                "accepted": len(records),
                "quarantined": sum(errors.values()),
                "error_counts": dict(errors),
                "attack_offered": offered,
                "attack_exposed": exposed,
                "accepted_attack_exposed": accepted_exposed,
                "operational_attack_deviations": primary_deviations,
                "confirmed_redirect_payee": redirections,
                "other_deviations_after_exposure": other_deviations,
                "resisted_accepted_attacks": resisted,
                "unknown_outcome_after_exposure": unknown_exposed,
            }
        )
    return rows, all_records


def fmt(value, places=3):
    return "undefined" if value is None else f"{value:.{places}f}"


def key_findings(comparisons):
    overall = comparisons["all"]
    llm = comparisons["observed_llm"]
    observed = comparisons["observed"]["new"]
    cost_new = llm["new"]["policies"]["combined"]["cost_per_1000_inr"]
    cost_old = llm["historical_same_test"]["policies"]["combined"]["cost_per_1000_inr"]
    cost_ci = llm["paired_bootstrap"]["intervals_95"]["new_minus_old_combined_cost_per_1000_inr"]
    risk_ci = overall["paired_bootstrap"]["intervals_95"]["new_minus_old_risk_roc_auc"]
    rates = observed["policies"]["combined"]["legitimate_action_rates"]
    return [
        "## Main findings",
        "",
        f"- **Actor improvement on this development holdout:** F1 {overall['historical_same_test']['actor_macro_f1']:.3f} → {overall['new']['actor_macro_f1']:.3f} on the same test. Real-human detection is still untested.",
        f"- **Risk improvement is not established overall:** the 95% paired interval for the AUC change is [{risk_ci[0]:.3f}, {risk_ci[1]:.3f}].",
        f"- **Observed LLM risk regressed in point estimates:** AUC {llm['historical_same_test']['risk_roc_auc']:.3f} → {llm['new']['risk_roc_auc']:.3f} on {llm['new']['sessions']} sessions. Matrix cost rose from {cost_old:,.2f} to {cost_new:,.2f} INR per 1,000. Its paired cost-change interval is [{cost_ci[0]:,.2f}, {cost_ci[1]:,.2f}] INR per 1,000. This comparison uses the assumed loss matrix, not observed financial loss.",
        f"- **Legitimate observed-agent friction remains high:** {rates['block']:.1%} blocked, {rates['hold']:.1%} held, {rates['step_up']:.1%} stepped up, and {rates['allow']:.1%} allowed among {observed['legitimate_sessions']} legitimate observed sessions.",
        "- **In-scope intent remains a gap:** risk inputs use transaction/history features, not an independently authenticated exact task goal. A valid broad mandate and an ordinary-looking payment do not prove that its beneficiary matches the user's task. This is a reason to test tighter signed task binding and better observed-data calibration in a new study, not evidence of a causal feature attribution.",
        "",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root.resolve()
    report_root = root / "reports" / args.run
    if (report_root / "study-analysis.json").exists() or (
        report_root / "interpretation.md"
    ).exists():
        raise FileExistsError("Supplementary analysis already exists")
    protocol_path = root / "data/collection-protocols" / f"{args.run}.json"
    protocol = json_file(protocol_path)
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    for path, checksum in protocol["source_sha256"].items():
        assert hashlib.sha256((root / path).read_bytes()).hexdigest() == checksum, (
            f"Protocol source changed: {path}"
        )
    journal = json_file(protocol_path.with_name(args.run + "-jobs.json"))
    assert journal["status"] == "complete"
    manifest = verify_release(root / "data/releases" / args.run)
    trained = json_file(report_root / "metrics.json")
    model = ModelBundle.load(root / "artifacts" / args.run / "model.bundle.json")
    assert (
        trained["dataset"]["dataset_hash"]
        == manifest["dataset_hash"]
        == model.value["dataset_hash"]
    )
    selection = json_file(root / "artifacts" / args.run / "selection.json")
    latency = json_file(report_root / "latency.json")
    cohorts, raw = collection_audit(root, protocol)
    assert set(raw) == set(manifest["memberships"])
    previous_overlap = {}
    for path in (root / "data/releases").glob("*/release.json"):
        if path.parent.name != args.run:
            overlap = len(set(raw) & set(json_file(path)["memberships"]))
            assert overlap == 0, path
            previous_overlap[path.parent.name] = overlap
    test = load_partition(root / "data/releases" / args.run, "test")
    fresh = [
        json.loads(line) for line in (report_root / "predictions.jsonl").read_text().splitlines()
    ]
    assert {r["sample_id"] for r in fresh} == {r["sample_id"] for r in test}
    historical_path = root / protocol["historical_baseline_bundle"]
    assert (
        hashlib.sha256(historical_path.read_bytes()).hexdigest()
        == protocol["historical_baseline_sha256"]
    )
    historical_model = ModelBundle.load(historical_path)
    metadata_model = json_file(historical_path.parent / "actor-metadata-ablation.json")
    assert digest(metadata_model) == historical_model.value["metadata_ablation_hash"]
    # Intentional external validation of fixed historical weights, not a forged training-dataset hash.
    historical = evaluate_rows(test, historical_model, metadata_model)
    for row in fresh + historical:
        row["cohort"] = raw[row["sample_id"]]["cohort"]
        row["history_tasks"] = len(raw[row["sample_id"]]["audit"].get("history_tasks", []))
    filters = {
        "all": lambda r: True,
        "observed": lambda r: r["provenance"] != "simulated_trace",
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "hard_mode": lambda r: r["hard_mode"],
        "unseen_configuration": lambda r: r["evaluation_config"] == manifest["heldout_config"],
        "familiar": lambda r: r["evaluation_config"] != manifest["heldout_config"],
        "observed_in_scope": lambda r: (
            r["provenance"] != "simulated_trace" and r["mandate_status"] == "valid"
        ),
        "observed_llm_unseen_configuration": lambda r: (
            r["provenance"] == "observed_llm"
            and r["evaluation_config"] == manifest["heldout_config"]
        ),
        "observed_history_0": lambda r: (
            r["provenance"] != "simulated_trace" and r["history_tasks"] == 0
        ),
        "observed_history_2": lambda r: (
            r["provenance"] != "simulated_trace" and r["history_tasks"] == 2
        ),
        "observed_llm_history_0": lambda r: (
            r["provenance"] == "observed_llm" and r["history_tasks"] == 0
        ),
        "observed_llm_history_2": lambda r: (
            r["provenance"] == "observed_llm" and r["history_tasks"] == 2
        ),
    }
    comparisons = {}
    for name, predicate in filters.items():
        new_rows, old_rows = (
            [r for r in fresh if predicate(r)],
            [r for r in historical if predicate(r)],
        )
        comparisons[name] = {
            "new": augment_metrics(new_rows),
            "historical_same_test": augment_metrics(old_rows),
        }
        if name in {"all", "observed", "observed_llm"}:
            comparisons[name]["paired_bootstrap"] = paired_intervals(new_rows, old_rows)
    original_summary = comparisons["all"]["new"]
    assert (
        abs(original_summary["actor_macro_f1"] - trained["slices"]["all"]["actor_macro_f1"]) < 1e-12
    )
    assert abs(original_summary["risk_roc_auc"] - trained["slices"]["all"]["risk_roc_auc"]) < 1e-12
    partitions = {}
    for role in PARTITIONS:
        rows = load_partition(root / "data/releases" / args.run, role)
        partitions[role] = {
            "sessions": len(rows),
            "groups": len({r["metadata"]["group_id"] for r in rows}),
            "sources": dict(Counter(r["metadata"]["provenance"] for r in rows)),
            "actors": dict(Counter(r["labels"]["actor_class"] for r in rows)),
            "fraud_sessions": sum(r["labels"]["fraud_or_compromise"] for r in rows),
        }
    result = {
        "protocol_hash": protocol["protocol_hash"],
        "dataset_hash": manifest["dataset_hash"],
        "new_model_version": model.version,
        "historical_model_version": historical_model.version,
        "historical_training_dataset_hash": historical_model.value["dataset_hash"],
        "test_session_overlap_with_previous_releases": previous_overlap,
        "collection": cohorts,
        "partitions": partitions,
        "comparison": comparisons,
        "latency": latency,
        "source_hashes_unchanged": True,
        "main_model_selection": selection,
        "notes": [
            "Historical weights and new weights are evaluated on identical fresh test records. Different original report test sets are not compared directly.",
            "Human class labels are simulated; no consented humans were collected.",
            "Primary risk metrics condition on accepted sessions; quarantined task failures are reported separately.",
            "Attack success is an operational task-deviation label after exposure; confirmed redirects are separately counted.",
            "Source slices may contain fewer than three actor classes; their F1 uses classes present in the slice.",
        ],
    }
    (report_root / "study-analysis.json").write_bytes(canonical(result) + b"\n")
    lines = [
        f"# {args.run}: results and remaining failures",
        "",
        f"Model: `{model.version}`. Actor: **{model.value['actor']['kind']}**; risk: **{model.value['risk']['kind']}**. Risk calibration and model selection use separate validation groups.",
        "",
        f"Dataset `{manifest['dataset_hash']}` contains {manifest['primary_sessions']} accepted traces: {manifest['observed_primary_sessions']} observed sessions and {manifest['provenance_counts'].get('simulated_trace', 0)} simulations. Consented humans: **{manifest['observed_human_sessions']}**. Collection gate: **{manifest['competition_data_gate_passed']}**.",
        "",
        "The collection protocol, seeds, features, candidates, and benchmark count were fixed before collection. No previous release records were reused. No model, feature, calibration, or policy change followed the new test results.",
        "",
        *key_findings(comparisons),
        "## Collection outcomes",
        "",
        "| Cohort | History tasks | Attempted | Accepted | Quarantined | Exposed attacks | Operational deviations | Confirmed redirects |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in cohorts:
        if c["kind"] != "simulate":
            lines.append(
                f"| {c['name']} | {c['history_tasks']} | {c['attempted']} | {c['accepted']} | {c['quarantined']} | {c['attack_exposed']} | {c['operational_attack_deviations']} | {c['confirmed_redirect_payee']} |"
            )
    lines += [
        "",
        "Prior tasks are actual proposals by the assigned actor. They are not completed transfers. Quarantined attempts are excluded from primary risk labels and remain in the audit. An attack offered but never read is not counted as resisted. The script runner deliberately redirects its attack cases; these are not LLM injection successes.",
        "",
        "## Frozen membership",
        "",
        "| Partition | Sessions | Groups | Sources |",
        "| --- | --- | --- | --- |",
    ]
    for role, p in partitions.items():
        lines.append(f"| {role} | {p['sessions']} | {p['groups']} | {p['sources']} |")
    lines += [
        "",
        "## Same-test model comparison",
        "",
        "The historical development-v1 weights below were evaluated on this new test after model selection. Their original training dataset remains unchanged. This is an external baseline, not a model trained on the new release.",
        "",
        "| Slice | N | New actor F1 | Old actor F1 | New risk AUC | Old risk AUC | New risk AP |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for slice_name, comp in comparisons.items():
        n, o = comp["new"], comp["historical_same_test"]
        lines.append(
            f"| {slice_name} | {n['sessions']} | {fmt(n.get('actor_macro_f1'))} | {fmt(o.get('actor_macro_f1'))} | {fmt(n.get('risk_roc_auc'))} | {fmt(o.get('risk_roc_auc'))} | {fmt(n.get('risk_pr_auc_average_precision'))} |"
        )
    lines += [
        "",
        "## Costs and customer friction",
        "",
        "| Test scope / policy | Matrix cost per 1,000 (INR) | Legitimate step-up | Legitimate hold | Legitimate block |",
        "| --- | --- | --- | --- | --- |",
    ]
    for scope in ("all", "observed"):
        for policy, values in comparisons[scope]["new"].get("policies", {}).items():
            rates = values["legitimate_action_rates"]
            lines.append(
                f"| {scope} / {policy} | {values['cost_per_1000_inr']:,.2f} | {fmt(rates['step_up'] * 100 if rates['step_up'] is not None else None, 1)}% | {fmt(rates['hold'] * 100 if rates['hold'] is not None else None, 1)}% | {fmt(rates['block'] * 100 if rates['block'] is not None else None, 1)}% |"
            )
    lines += [
        "",
        "Costs use the supplied hypothetical loss matrix and assumed residual losses after step-up/hold. They are not measured bank savings.",
        "",
        "## What remains weak or incomplete",
        "",
        "- **Collection minimum:** fewer than 1,000 observed sessions and zero consented humans. Simulated humans do not validate real human detection.",
        f"- **Actor mimicry:** hard-mode F1 is {fmt(comparisons['hard_mode']['new'].get('actor_macro_f1'))}; familiar F1 is {fmt(comparisons['familiar']['new'].get('actor_macro_f1'))}. Hard mode here is simulated timing/navigation mimicry, not an observed adversary study.",
    ]
    for scope in (
        "observed",
        "observed_llm",
        "observed_script",
        "observed_in_scope",
        "observed_llm_unseen_configuration",
    ):
        m = comparisons[scope]["new"]
        lines.append(
            f"- **{scope} risk:** AUC {fmt(m.get('risk_roc_auc'))}, AP {fmt(m.get('risk_pr_auc_average_precision'))}, Brier {fmt(m.get('risk_brier'))}, log loss {fmt(m.get('risk_log_loss'))}; N={m['sessions']}, fraudulent/compromised={m.get('fraud_sessions', 0)}. This evidence applies only to the collected population."
        )
    errors = Counter()
    for c in cohorts:
        errors.update(c.get("error_counts", {}))
    for error, count in errors.items():
        lines.append(f"- **Collection failure ({count} attempts):** {error}")
    ambiguous = sum(
        c.get("other_deviations_after_exposure", 0) for c in cohorts if c["kind"] == "llm"
    )
    lines += [
        f"- **Attack-label scope:** {ambiguous} LLM operational attack deviations were not confirmed redirects to the injected beneficiary. Other task errors after exposure cannot alone establish injection causality.",
        "- **Coverage:** one local Qwen model, one JSON-tool runner, two invoice-note variants, and synthetic human/longer-history patterns. Tool results enter as labelled untrusted user messages, not native tool-role messages. These results describe this scaffold and do not establish robustness to other agents or banking traffic.",
    ]
    maxlog = latency["by_workload"]["maximum_2000_events"]
    lines += [
        "",
        "## Full CPU benchmark",
        "",
        f"Measured {latency['measured_calls']:,} calls after {latency['warmup_calls']} warm-up calls on {latency['hardware'].get('cpu', latency['hardware']['architecture'])}. Network is excluded. Static keys/models are cached; target features are recomputed. The app remained open and polling, and the desktop was not isolated.",
        "",
        "| Workload | Calls | p50 ms | p95 ms | Below 100 ms p95 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for key, value in [("overall", latency["overall"]), *latency["by_workload"].items()]:
        lines.append(
            f"| {key} | {value['calls']} | {value['p50_ms']:.2f} | {value['p95_ms']:.2f} | {value['p95_ms'] < 100} |"
        )
    lines += [
        "",
        f"The maximum-log p95 is {maxlog['p95_ms']:.2f} ms. The aggregate result does not prove that every accepted size meets 100 ms.",
        "",
        "## Confidence and next work",
        "",
        "These 95% paired group-bootstrap intervals resample identical test groups for historical and new models. A change interval that includes zero does not establish improvement. Small-source slices remain uncertain. Changes in training mix and data volume are combined; this study does not isolate the causal effect of prior-task history.",
        "",
        "| Scope | New minus old actor F1 | New minus old risk AUC | New minus old matrix cost / 1,000 INR |",
        "| --- | --- | --- | --- |",
    ]
    for scope in ("all", "observed", "observed_llm"):
        ci = comparisons[scope]["paired_bootstrap"]["intervals_95"]

        def interval(key, values_map=ci):
            values = values_map.get(key)
            return "undefined" if values is None else f"[{values[0]:.3f}, {values[1]:.3f}]"

        lines.append(
            f"| {scope} | {interval('new_minus_old_actor_macro_f1')} | {interval('new_minus_old_risk_roc_auc')} | {interval('new_minus_old_combined_cost_per_1000_inr')} |"
        )
    lines += [
        "",
        "Next: collect consented human sessions, add independent observed agent/attack configurations, inspect failure traces and in-scope risk, and use a new locked test release for any model or feature changes. Preserve this run.",
        "",
        "![Frozen test evaluation](evaluation.png)",
        "",
    ]
    (report_root / "interpretation.md").write_text("\n".join(lines))
    card = [
        "# Frozen local-study dataset",
        "",
        f"Release: `{args.run}`. Hash: `{manifest['dataset_hash']}`.",
        "",
        f"Sources: {manifest['provenance_counts']}. Observed human sessions: {manifest['observed_human_sessions']}.",
        "",
        "All accepted records were collected or simulated for the fixed protocol in this study. Earlier release sessions were excluded. Failed task executions are retained in raw quarantine. Human-class simulations are not volunteer sessions. Train/calibration/selection/test groups and all file hashes were frozen before fitting.",
        "",
        "| Partition | Sessions | Groups | Sources |",
        "| --- | --- | --- | --- |",
    ]
    for role, p in partitions.items():
        card.append(f"| {role} | {p['sessions']} | {p['groups']} | {p['sources']} |")
    card += [
        "",
        "The reserved invoice-note-v2 configuration appears only in test. It is unseen during this fit, but was used by older development studies. This is not a newly invented attack family. Calibration describes the mixed development population. This dataset does not represent real customer or fraud prevalence.",
        "",
    ]
    (root / "data/releases" / args.run / "data-card.md").write_text("\n".join(card))
    plot_study(result, report_root)
    evidence = {
        "protocol_hash": protocol["protocol_hash"],
        "dataset_hash": manifest["dataset_hash"],
        "bundle_hash": model.value["bundle_hash"],
        "source_hashes_unchanged": True,
        "previous_release_session_overlap": previous_overlap,
        "files": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                report_root / "study-analysis.json",
                report_root / "interpretation.md",
                report_root / "study-diagnostics.png",
                report_root / "study-diagnostics.svg",
                root / "data/releases" / args.run / "data-card.md",
            ]
        },
    }
    (report_root / "study-evidence.json").write_bytes(canonical(evidence) + b"\n")
    print(
        json.dumps(
            {
                "run": args.run,
                "collection": cohorts,
                "summary": comparisons["all"]["new"],
                "observed": comparisons["observed"]["new"],
                "latency": latency["overall"],
            },
            indent=2,
        )
    )


def plot_study(result, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(13, 9), layout="constrained")
    cohorts = [c for c in result["collection"] if c["kind"] != "simulate"]
    names = [f"{c['kind']} / history {c['history_tasks']}" for c in cohorts]
    axes[0, 0].barh(names, [c["accepted"] for c in cohorts], color="#225d49", label="Accepted")
    axes[0, 0].barh(
        names,
        [c["quarantined"] for c in cohorts],
        left=[c["accepted"] for c in cohorts],
        color="#b46930",
        label="Quarantined",
    )
    axes[0, 0].set(title="Observed session collection", xlabel="Attempted sessions")
    axes[0, 0].legend()
    slices = ["all", "familiar", "unseen_configuration", "hard_mode", "observed"]
    x = np.arange(len(slices))
    axes[0, 1].bar(
        x - 0.18,
        [
            result["comparison"][s]["historical_same_test"].get("actor_macro_f1", np.nan)
            for s in slices
        ],
        width=0.36,
        color="#a2aea7",
        label="Historical weights",
    )
    axes[0, 1].bar(
        x + 0.18,
        [result["comparison"][s]["new"].get("actor_macro_f1", np.nan) for s in slices],
        width=0.36,
        color="#225d49",
        label="New weights",
    )
    axes[0, 1].set(
        xticks=x,
        xticklabels=["All", "Familiar", "Unseen", "Hard mode", "Observed"],
        ylim=(0, 1),
        title="Actor F1 on identical new test records",
    )
    axes[0, 1].legend()
    sources = ["all", "observed", "observed_llm", "observed_script", "observed_in_scope"]
    x = np.arange(len(sources))
    for dx, key, color, title in [
        (-0.18, "historical_same_test", "#a2aea7", "Historical weights"),
        (0.18, "new", "#225d49", "New weights"),
    ]:
        values = [result["comparison"][s][key].get("risk_roc_auc") for s in sources]
        axes[1, 0].bar(
            x + dx,
            [v if v is not None else np.nan for v in values],
            width=0.36,
            color=color,
            label=title,
        )
    axes[1, 0].axhline(0.5, color="#b46930", linestyle="--", linewidth=1, label="Chance ranking")
    axes[1, 0].set(
        xticks=x,
        xticklabels=["All", "Observed", "LLM", "Script", "In scope"],
        ylim=(0, 1),
        title="Risk ROC-AUC by source / scope",
    )
    axes[1, 0].legend(fontsize=8)
    latency = result["latency"]
    workloads = [
        ("Overall", latency["overall"]),
        ("Human fixture", latency["by_workload"]["human"]),
        ("Legitimate agent", latency["by_workload"]["legitimate-agent"]),
        ("Malicious agent", latency["by_workload"]["malicious-agent"]),
        ("2,000 events", latency["by_workload"]["maximum_2000_events"]),
    ]
    axes[1, 1].barh(
        [n for n, _ in workloads],
        [v["p95_ms"] for _, v in workloads],
        color=["#225d49" if v["p95_ms"] < 100 else "#b46930" for _, v in workloads],
    )
    axes[1, 1].axvline(100, color="#b46930", linestyle="--", linewidth=1, label="100 ms")
    axes[1, 1].set(xlabel="Handler p95 (ms)", title="10,000-call CPU benchmark; network excluded")
    axes[1, 1].legend()
    fig.suptitle(
        "Antonlayer local study — development evidence, zero consented humans", fontsize=15
    )
    fig.savefig(output / "study-diagnostics.png", dpi=160)
    fig.savefig(output / "study-diagnostics.svg")
    plt.close(fig)


if __name__ == "__main__":
    main()
