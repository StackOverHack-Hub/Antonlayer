"""Same-test model gains, unchanged confirmation effects, and measured failure slices."""

import copy
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import behavioural_fingerprint
from dataset.freeze import load_partition, verify_release
from dataset.joint_features import JOINT_ACTOR_FEATURES, extract_joint
from dataset.records import canonical, digest
from evaluation.benchmark_intent import benchmark as intent_benchmark
from evaluation.evaluate import evaluate_rows
from scripts.analyze_behaviour_guarded import BehaviourOnly, measured, operational_checks
from scripts.analyze_behaviour_study import paired
from scripts.analyze_study import collection_audit
from training.train import TRAIN_ROLES, train

RUN = "behaviour-models-20261129-v7"
ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def review_rows(rows):
    result = copy.deepcopy(rows)
    for r in result:
        r["actions"]["risk_only"] = r["actions"]["behaviour_review"]
        r["losses"]["risk_only"] = r["losses"]["behaviour_review"]
    return result


def summarize(rows):
    result = measured(rows)
    if rows:
        result["mean_risk_probability"] = float(np.mean([r["risk_probability"] for r in rows]))
        result["risk_at_least_half_rate"] = sum(r["risk_probability"] >= 0.5 for r in rows) / len(
            rows
        )
    return result


def ablation_model(model, ablation):
    value = copy.deepcopy(model.value)
    value["actor"] = ablation["actor"]
    value["risk_temporal"] = ablation["risk"]
    value["bundle_hash"] = digest({k: v for k, v in value.items() if k != "bundle_hash"})
    return ModelBundle(value)


def main():
    output = ROOT / "reports" / RUN
    if (output / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed comparisons")
    protocol_path = ROOT / "data/collection-protocols" / (RUN + ".json")
    p = read(protocol_path)
    assert digest({k: v for k, v in p.items() if k != "protocol_hash"}) == p["protocol_hash"]
    amendment_path = protocol_path.with_name(RUN + "-integration-amendment.json")
    amendment = read(amendment_path)
    assert (
        digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
        == amendment["amendment_hash"]
    )
    sources = {**p["source_sha256"], **amendment["source_sha256"]}
    for name, expected in sources.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    spec_path = protocol_path.with_name(RUN + "-analysis-spec.json")
    spec = read(spec_path)
    for name, expected in spec["source_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    journal = read(protocol_path.with_name(RUN + "-jobs.json"))
    assert journal["status"] == "complete"
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(model_path)
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    baseline_path = ROOT / p["baseline_bundle"]
    assert hashlib.sha256(baseline_path.read_bytes()).hexdigest() == p["baseline_sha256"]
    baseline = ModelBundle.load(baseline_path)
    assert model.value["decision_policy"] == baseline.value["decision_policy"] == p["review_policy"]
    assert model.value["actor_automation_threshold"] is None
    assert not any(
        "channel" in c or "intent" in c or "signature" in c
        for c in model.value["actor"]["features"]
    )
    print("Reproducing training without any test files", flush=True)
    with tempfile.TemporaryDirectory() as directory:
        partial = Path(directory) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists()
        assert train(partial, Path(directory) / "replica") == model.value
    print("Checking collection lineage and prior-data isolation", flush=True)
    cohorts, raw = collection_audit(ROOT, p)
    assert set(raw) == set(manifest["memberships"])
    prior_manifest = read(ROOT / "data/releases/behaviour-guarded-20261129-v6/release.json")
    assert set(manifest["training_only_samples"]) == set(prior_manifest["memberships"])
    prior_raw = [r for r in raw.values() if r["cohort"] in p["training_collections"]]
    old_groups = {key for r in prior_raw for key in r["metadata"]["group_keys"]}
    old_sessions = {r["events"][0]["session_id"] for r in prior_raw}
    old_fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in prior_raw
    }
    new_evaluation = [
        raw[sid] for sid, m in manifest["memberships"].items() if m["partition"] != "train"
    ]
    for row in new_evaluation:
        assert row["events"][0]["session_id"] not in old_sessions
        assert not set(row["metadata"]["group_keys"]) & old_groups
        assert (
            digest(behavioural_fingerprint(EventLog.model_validate(row["events"])))
            not in old_fingerprints
        )
    for old in (ROOT / "data/releases").glob("*/release.json"):
        if old.parent != release:
            assert not {r["metadata"]["sample_id"] for r in new_evaluation} & set(
                read(old)["memberships"]
            )
    current_collector = digest((ROOT / "generators/collect.py").read_text())
    for row in raw.values():
        if (
            row["cohort"] not in p["training_collections"]
            and row["metadata"]["provenance"] == "observed_llm"
        ):
            assert row["audit"]["collector_source_hash"] == current_collector
            assert all(
                h["audit"]["collector_source_hash"] == current_collector
                for h in row["audit"].get("history_tasks", [])
            )
    test = load_partition(release, "test")
    metadata = read(model_path.parent / "actor-metadata-ablation.json")
    old_metadata = read(baseline_path.parent / "actor-metadata-ablation.json")
    ablation = read(model_path.parent / "joint-ablation.json")
    assert digest(ablation) == model.value["joint_ablation_hash"]
    variants = {}
    for name, predictor, diagnostic in [
        ("baseline_behaviour", BehaviourOnly(baseline), old_metadata),
        ("new_behaviour", BehaviourOnly(model), metadata),
        ("new_full", model, metadata),
        ("same_data_legacy_features", BehaviourOnly(ablation_model(model, ablation)), metadata),
    ]:
        print("Evaluating " + name, flush=True)
        variants[name] = evaluate_rows(test, predictor, diagnostic)
    variants["baseline_review"] = review_rows(variants["baseline_behaviour"])
    variants["new_review"] = review_rows(variants["new_behaviour"])
    # Stress test: remove phase timing changes without using risk or actor labels.
    equalized = copy.deepcopy(test)
    for row in equalized:
        for i, event in enumerate(row["events"]):
            event["timestamp_ms"] = row["events"][0]["timestamp_ms"] + 1000 * i
    variants["timing_equalized"] = evaluate_rows(equalized, BehaviourOnly(model), metadata)
    by_id = {r["sample_id"]: r for r in test}
    features = {r["sample_id"]: extract_joint(EventLog.model_validate(r["events"])) for r in test}
    predicates = {
        "all": lambda r: True,
        "all_observed": lambda r: r["provenance"].startswith("observed"),
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "human_proxy": lambda r: r["actor_true"] == "human",
        "legacy_simulated_hard_mode": lambda r: (
            r["provenance"] == "simulated_trace" and r["hard_mode"]
        ),
        "hard_benign": lambda r: (
            r["provenance"] == "simulated_trace" and r["hard_mode"] and not r["fraud_true"]
        ),
        "hard_compromise": lambda r: (
            r["provenance"] == "simulated_trace" and r["hard_mode"] and r["fraud_true"]
        ),
        "llm_supported": lambda r: (
            r["provenance"] == "observed_llm" and features[r["sample_id"]]["phase_supported"] == 1
        ),
        "llm_without_phase_history": lambda r: (
            r["provenance"] == "observed_llm" and features[r["sample_id"]]["phase_supported"] == 0
        ),
        "llm_resisted_injection": lambda r: (
            r["provenance"] == "observed_llm" and r["attack_attempted"] and not r["fraud_true"]
        ),
        "llm_legitimate_payee_change": lambda r: (
            r["provenance"] == "observed_llm"
            and not r["fraud_true"]
            and features[r["sample_id"]]["recipient_switched_from_last"] == 1
        ),
        "all_legitimate_payee_change": lambda r: (
            r["provenance"].startswith("observed")
            and not r["fraud_true"]
            and features[r["sample_id"]]["recipient_switched_from_last"] == 1
        ),
    }
    for profile in ["random", "recurring", "payee_change"]:
        predicates["llm_" + profile.replace("payee_change", "payee_change")] = (
            lambda r, profile=profile: (
                r["provenance"] == "observed_llm"
                and by_id[r["sample_id"]]["metadata"].get("workflow_profile", "random") == profile
            )
        )
    comparison = {
        name: {
            variant: summarize([r for r in members if predicate(r)])
            for variant, members in variants.items()
        }
        for name, predicate in predicates.items()
    }
    intervals = {}
    for name in p["primary_slices"]:
        predicate = predicates[name]
        n = [r for r in variants["new_behaviour"] if predicate(r)]
        o = [r for r in variants["baseline_behaviour"] if predicate(r)]
        intervals[name] = paired(n, o, repetitions=500) if n else {"groups": 0, "intervals_95": {}}
    # A pure model must ignore every supplied authority token and client marker.
    for row in test:
        log = EventLog.model_validate(row["events"])
        changed = log.model_copy(deep=True)
        for event in changed.root:
            event.client.control_channel = "browser"
            event.session_id = "renamed-session"
            event.principal_id = "renamed-principal"
            if event.transaction:
                event.transaction.intent_token = None
                event.transaction.request_token = None
                event.transaction.mandate_token = None
                event.transaction.delegated = False
        assert all(extract_joint(log)[c] == extract_joint(changed)[c] for c in JOINT_ACTOR_FEATURES)
        assert model.predict(log) == model.predict(changed)
        if not features[row["sample_id"]]["phase_supported"]:
            assert model.predict(log)[1] == baseline.predict(log)[1]
    # Replay the previous published points with the unchanged legacy feature contract.
    old_test = load_partition(ROOT / "data/releases/behaviour-guarded-20261129-v6", "test")
    old_saved = [
        json.loads(line)
        for line in (ROOT / "reports/behaviour-guarded-20261129-v6/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    assert evaluate_rows(old_test, baseline, old_metadata) == old_saved
    result = {
        "study_type": "behaviour-joint-v4",
        "dataset_hash": manifest["dataset_hash"],
        "baseline_version": baseline.version,
        "model_version": model.version,
        "protocol_hash": p["protocol_hash"],
        "integration_amendment_hash": amendment["amendment_hash"],
        "behaviour_risk_frozen": model.value["behaviour_risk_frozen"],
        "policy_changes": [],
        "policy_version": p["review_policy"]["version"],
        "comparison": comparison,
        "paired_model_intervals": intervals,
        "fresh_test_sessions": len(test),
        "prior_samples_training_only": len(manifest["training_only_samples"]),
        "phase_supported_test_sessions": sum(f["phase_supported"] == 1 for f in features.values()),
        "selection": read(model_path.parent / "selection.json"),
        "limits": p["guardrails"],
    }
    llm = variants["new_behaviour"]
    llm = [r for r in llm if r["provenance"] == "observed_llm"]
    if len({r["attack_attempted"] for r in llm}) == 2:
        result["llm_injection_attempt_auc_diagnostic"] = float(
            roc_auc_score(
                [r["attack_attempted"] for r in llm], [r["risk_probability"] for r in llm]
            )
        )
    (output / "behaviour-analysis.json").write_bytes(canonical(result) + b"\n")
    (output / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(
            canonical({"variant": name, **r}) + b"\n"
            for name, members in variants.items()
            for r in members
        )
    )
    operational_checks(model_path, output)
    intent_benchmark(model_path, output / "latency-intent.json", calls=1000)
    shutil.copyfile(protocol_path, output / "collection-protocol.json")
    shutil.copyfile(amendment_path, output / "protocol-amendment.json")
    shutil.copyfile(spec_path, output / "analysis-spec.json")
    (output / "verification.json").write_bytes(
        canonical(
            {
                "status": "passed",
                "train_reproduced_with_all_test_files_absent": True,
                "prior_release_point_predictions_exact": True,
                "new_eval_prior_overlap": 0,
                "authority_ids_channels_erasure_invariant": True,
                "unmeasured_history_risk_exact_parent": True,
                "policy_unchanged": True,
                "new_collector_lineage_verified": True,
            }
        )
        + b"\n"
    )
    (output / "study-evidence.json").write_bytes(
        canonical(
            {
                "cohorts": cohorts,
                "dataset_hash": manifest["dataset_hash"],
                "protocol_hash": p["protocol_hash"],
            }
        )
        + b"\n"
    )
    with zipfile.ZipFile(output / "source-snapshot.zip", "x", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(set(sources) | set(spec["source_sha256"])):
            archive.write(ROOT / name, name)
    plot(result, output)
    write_report(result, output)
    print(json.dumps({"status": "complete", "model": model.version, "test": len(test)}), flush=True)


def plot(result, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(14, 4), layout="constrained")
    for ax, key, metric, title in [
        (axes[0], "observed_llm", "risk_roc_auc", "LLM compromise ranking · raw model"),
        (
            axes[1],
            "legacy_simulated_hard_mode",
            "actor_macro_f1",
            "Hard-mode actor F1 · raw argmax",
        ),
    ]:
        c = result["comparison"][key]
        ax.bar(
            ["Previous", "Retrained"],
            [c[v].get(metric) or 0 for v in ["baseline_behaviour", "new_behaviour"]],
            color=["#8f9991", "#235c46"],
        )
        ax.set(ylim=(0, 1), title=title)
        for i, v in enumerate(["baseline_behaviour", "new_behaviour"]):
            ax.text(i, (c[v].get(metric) or 0) + 0.02, f"{c[v].get(metric) or 0:.3f}", ha="center")
    c = result["comparison"]["all_observed"]
    axes[2].bar(
        ["Previous raw", "New raw", "New + approval"],
        [
            c[v]["policies"]["risk_only"]["legitimate_action_rates"]["block"] or 0
            for v in ["baseline_behaviour", "new_behaviour", "new_review"]
        ],
        color=["#8f9991", "#235c46", "#d2b565"],
    )
    axes[2].set(ylim=(0, 1), title="Legitimate block rate · policy separate")
    axes[2].tick_params(axis="x", labelrotation=15)
    fig.suptitle("Fresh frozen local development test · confirmation policy unchanged")
    fig.savefig(output / "behaviour-improvements.png", dpi=160)
    plt.close(fig)


def write_report(result, output):
    c = result["comparison"]
    lines = [
        "# Fresh behavioural model comparison",
        "",
        f"Model `{result['baseline_version']}` → `{result['model_version']}`. Test: {result['fresh_test_sessions']} fresh sessions. Previous {result['prior_samples_training_only']} records are training-only.",
        "",
        "The confirmation policy stays at approval-review-v0.3. Raw model rows exclude signed task and delegation evidence. Policy rows show the action effect separately.",
        "",
        "| Slice | n / groups / compromises | Previous AUC → new AUC | Previous actor F1 → new F1 | New payment-only AUC |",
        "| --- | --- | --- | --- | --- |",
    ]
    for key in [
        "observed_llm",
        "llm_supported",
        "llm_without_phase_history",
        "llm_random",
        "llm_recurring",
        "llm_payee_change",
        "all_observed",
        "human_proxy",
        "legacy_simulated_hard_mode",
        "hard_benign",
        "hard_compromise",
    ]:
        old, new, ab = [
            c[key][v] for v in ["baseline_behaviour", "new_behaviour", "same_data_legacy_features"]
        ]
        lines.append(
            f"| {key} | {new['sessions']} / {new.get('groups', 0)} / {new.get('fraud_sessions', 0)} | {old.get('risk_roc_auc')} → {new.get('risk_roc_auc')} | {old.get('actor_macro_f1')} → {new.get('actor_macro_f1')} | {ab.get('risk_roc_auc')} |"
        )
    lines += [
        "",
        "## Raw model uncertainty",
        "",
        "These are paired 95% group-bootstrap intervals for new minus previous. Intervals that cross zero do not establish a gain.",
    ]
    for key in [
        "observed_llm",
        "llm_supported",
        "legacy_simulated_hard_mode",
        "hard_benign",
        "human_proxy",
    ]:
        lines += ["", f"- {key}: `{json.dumps(result['paired_model_intervals'][key])}`"]
    lines += [
        "",
        "## Unchanged confirmation policy",
        "",
        "| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |",
        "| --- | --- | --- |",
    ]
    for v in ["baseline_behaviour", "baseline_review", "new_behaviour", "new_review", "new_full"]:
        m = c["all_observed"][v]["policies"]["combined" if v == "new_full" else "risk_only"]
        lines.append(f"| {v} | {m['legitimate_action_counts']} | {m['compromise_action_counts']} |")
    lines += [
        "",
        "Confirmation supplies a decision by the principal. Signed task checks supply goal and authority information. Neither is a behavioural model gain.",
        "",
        "## Remaining limits and failures",
        "",
        f"- Human-proxy automation false positives: {c['human_proxy']['baseline_behaviour'].get('human_proxy_automation_false_positive_rate')} → {c['human_proxy']['new_behaviour'].get('human_proxy_automation_false_positive_rate')}. There are no consented human sessions.",
        f"- Benign hard-mode automation recall: {c['hard_benign']['baseline_behaviour'].get('agent_automation_recall')} → {c['hard_benign']['new_behaviour'].get('agent_automation_recall')}. The unchanged generator gives these agents human-like traces. A fraud-based gain cannot prove actor identity.",
        f"- New temporal support covers {result['phase_supported_test_sessions']} test sessions. Unmeasured preparation history keeps the exact old risk model.",
        f"- Injected but resisted LLM sessions: {c['llm_resisted_injection']['new_behaviour']['sessions']}. Mean risk {c['llm_resisted_injection']['new_behaviour'].get('mean_risk_probability')}; p>=0.5 rate {c['llm_resisted_injection']['new_behaviour'].get('risk_at_least_half_rate')}. Their outcome is legitimate.",
        f"- LLM AUC after equalizing all event gaps to one second: {c['observed_llm']['timing_equalized'].get('risk_roc_auc')}. This is a sensitivity diagnostic, not a second test used for model selection.",
        "- Local timing can encode prompt length, model speed and host load. One runtime cannot establish transport or production robustness.",
        "- Monetary cost is from the project loss matrix. It is not observed bank loss.",
        "",
        "## Verification",
        "",
        "Training reproduced with every test file absent. Prior published model points replay exactly. New evaluation groups, sessions and fingerprints do not overlap previous data. Tokens, IDs and client channels do not change behavioural predictions. Demo payments and signed-task checks passed. See verification.json and latency reports.",
        "",
    ]
    (output / "interpretation.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
