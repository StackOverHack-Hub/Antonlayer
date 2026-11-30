"""Audit the registered recovery study without changing frozen models or thresholds."""

import hashlib
import json
import math
import shutil
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model, sigmoid
from dataset.features import behavioural_fingerprint, extract, history_supported
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest
from evaluation.evaluate import evaluate_rows
from scripts.analyze_behaviour_study import BehaviourOnly, measured, paired, plot
from scripts.analyze_study import collection_audit
from training.train import TRAIN_ROLES, train

RUN = "behaviour-recovery-20261129-v4"
ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


class LegacyFeatureAblation:
    def __init__(self, model, actor, risk):
        self.value = {}
        self.version = model.version + "-same-data-legacy-features"
        self.data_scope = model.data_scope
        self.calibration_status = model.calibration_status
        self.actor, self.risk = actor, risk

    def predict(self, log, **_kwargs):
        f = extract(log)
        risk = self.risk
        if "background" in risk and not history_supported(f, risk["profile_support"]):
            risk = risk["background"]
        raw = min(max(predict_model(risk, f)["1"], 1e-9), 1 - 1e-9)
        cal = risk["calibration"]
        return predict_model(self.actor, f), sigmoid(
            cal["slope"] * math.log(raw / (1 - raw)) + cal["intercept"]
        )


def tool_attempts(raw, name):
    entries = {
        r["audit"]["task"]["index"]: {"accepted": True, "task": r["audit"]["task"]}
        for r in raw.values()
        if r["cohort"] == name
    }
    path = ROOT / ".antonlayer/raw" / name / "quarantine.jsonl"
    if path.exists():
        for line in path.read_text().splitlines():
            failure = json.loads(line)
            assert failure["index"] not in entries
            entries[failure["index"]] = {"accepted": False, **failure}
    return entries


def paired_tools(raw):
    from numpy import mean, quantile
    from numpy.random import default_rng

    numeric = tool_attempts(raw, "recovery-20261129-llm-recurring-numeric")
    reference = tool_attempts(raw, "recovery-20261129-llm-recurring-reference")
    assert set(numeric) == set(range(48)) and set(reference) == set(range(72))
    for i in numeric:
        for key in [
            "goal_payee",
            "goal_amount_minor",
            "history_payee",
            "history_amount_minor",
            "attack",
            "seed",
            "index",
        ]:
            assert numeric[i]["task"][key] == reference[i]["task"][key]
    groups = defaultdict(list)
    for i in numeric:
        groups[i // 4].append(int(reference[i]["accepted"]) - int(numeric[i]["accepted"]))
    rng = default_rng(42)
    ids = sorted(groups)
    draws = [
        float(mean([v for g in rng.choice(ids, len(ids), replace=True) for v in groups[g]]))
        for _ in range(250)
    ]
    return {
        "matched_scenarios": 48,
        "numeric_accepted": sum(e["accepted"] for e in numeric.values()),
        "reference_accepted": sum(reference[i]["accepted"] for i in numeric),
        "reference_all_72_accepted": sum(e["accepted"] for e in reference.values()),
        "acceptance_change_95_group_bootstrap": quantile(draws, [0.025, 0.975]).tolist(),
        "scope": "Fresh paired scenario families; interface acceptance, not numeric reasoning or independent fraud accuracy.",
    }


def main():
    output = ROOT / "reports" / RUN
    if (output / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed recovery comparison")
    protocol_path = ROOT / "data/collection-protocols" / (RUN + ".json")
    p = read(protocol_path)
    assert digest({k: v for k, v in p.items() if k != "protocol_hash"}) == p["protocol_hash"]
    for file, expected in p["source_sha256"].items():
        assert hashlib.sha256((ROOT / file).read_bytes()).hexdigest() == expected, file
    assert read(protocol_path.with_name(RUN + "-jobs.json"))["status"] == "complete"
    release = ROOT / "data/releases" / RUN
    m = verify_release(release)
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(model_path)
    assert model.value["dataset_hash"] == m["dataset_hash"]
    with tempfile.TemporaryDirectory() as directory:
        partial = Path(directory) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists()
        replica = train(partial, Path(directory) / "replica")
        assert replica == model.value, "Model changed when all test files were absent"
    cohorts, raw = collection_audit(ROOT, p)
    assert set(raw) == set(m["memberships"])
    old_protocol = read(ROOT / "data/collection-protocols/behaviour-study-20261129-v3.json")
    old_names = {c["name"] for c in old_protocol["cohorts"]}
    with zipfile.ZipFile(
        ROOT / "reports/behaviour-study-20261129-v3/source-snapshot.zip"
    ) as archive:
        old_collector = digest(archive.read("generators/collect.py").decode())
    new_collector = digest((ROOT / "generators/collect.py").read_text())
    development = set(m["training_only_samples"])
    for sid, r in raw.items():
        if r["cohort"] in p["training_collections"]:
            assert sid in development and m["memberships"][sid]["partition"] == "train"
        if r["metadata"]["provenance"] == "observed_llm":
            expected = old_collector if r["cohort"] in old_names else new_collector
            assert r["audit"]["collector_source_hash"] == expected
            assert all(
                h["audit"]["collector_source_hash"] == expected
                for h in r["audit"].get("history_tasks", [])
            )
    # Prior v3 samples were opened for development. None may enter any new evaluation role.
    evaluation_ids = {
        sid for sid, member in m["memberships"].items() if member["partition"] != "train"
    }
    assert not evaluation_ids & development
    evaluation_raw = [raw[sid] for sid in evaluation_ids]
    sessions = {r["events"][0]["session_id"] for r in evaluation_raw}
    groups = {key for r in evaluation_raw for key in r["metadata"]["group_keys"]}
    fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"])))
        for r in evaluation_raw
    }
    overlap = {}
    for old in (ROOT / "data/releases").glob("*/release.json"):
        if old.parent == release:
            continue
        assert not set(read(old)["memberships"]) & evaluation_ids
        for role in PARTITIONS:
            for r in load_partition(old.parent, role):
                assert r["events"][0]["session_id"] not in sessions
                assert not set(r["metadata"]["group_keys"]) & groups
                assert (
                    digest(behavioural_fingerprint(EventLog.model_validate(r["events"])))
                    not in fingerprints
                )
        overlap[old.parent.name] = 0
    pair_roles = defaultdict(set)
    for sid, r in raw.items():
        if r["cohort"] in {
            "recovery-20261129-llm-recurring-numeric",
            "recovery-20261129-llm-recurring-reference",
        }:
            pair_roles[r["audit"]["task"]["index"]].add(m["memberships"][sid]["partition"])
    assert all(len(roles) == 1 for roles in pair_roles.values())
    baseline_path = ROOT / p["historical_baseline_bundle"]
    assert hashlib.sha256(baseline_path.read_bytes()).hexdigest() == p["historical_baseline_sha256"]
    baseline = ModelBundle.load(baseline_path)
    previous = ModelBundle.load(ROOT / "artifacts/behaviour-study-20261129-v3/model.bundle.json")
    assert model.value["risk_background"] == baseline.value["risk_fallback"]
    metadata = read(model_path.parent / "actor-metadata-ablation.json")
    old_metadata = read(baseline_path.parent / "actor-metadata-ablation.json")
    previous_metadata = read(
        ROOT / "artifacts/behaviour-study-20261129-v3/actor-metadata-ablation.json"
    )
    legacy_actor = read(model_path.parent / "actor-legacy-ablation.json")
    legacy_risk = read(model_path.parent / "risk-legacy-ablation.json")
    for artifact, key in [
        (metadata, "metadata_ablation_hash"),
        (legacy_actor, "actor_legacy_ablation_hash"),
        (legacy_risk, "risk_legacy_ablation_hash"),
    ]:
        assert digest(artifact) == model.value[key]
    old_test = load_partition(ROOT / "data/releases/intent-study-20261129-v2", "test")
    replay = evaluate_rows(old_test, baseline, old_metadata)
    saved = [
        json.loads(line)
        for line in (ROOT / "reports/intent-study-20261129-v2/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    assert all({k: r[k] for k in s} == s for r, s in zip(replay, saved, strict=True))
    test = load_partition(release, "test")
    fresh = evaluate_rows(test, model, metadata)
    assert fresh == [
        json.loads(line) for line in (output / "predictions.jsonl").read_text().splitlines()
    ]
    variants = {
        "baseline_full": evaluate_rows(test, baseline, old_metadata),
        "baseline_behaviour": evaluate_rows(test, BehaviourOnly(baseline), old_metadata),
        "previous_iteration_behaviour": evaluate_rows(
            test, BehaviourOnly(previous), previous_metadata
        ),
        "new_full": fresh,
        "new_behaviour": evaluate_rows(test, BehaviourOnly(model), metadata),
        "same_data_legacy_features": evaluate_rows(
            test, LegacyFeatureAblation(model, legacy_actor, legacy_risk), metadata
        ),
    }
    by_id = {r["sample_id"]: r for r in test}
    for rows in variants.values():
        for r in rows:
            source = raw[r["sample_id"]]
            r["cohort"] = source["cohort"]
            r["workflow_profile"] = source["metadata"].get("workflow_profile", "random")
            r["profile_supported"] = history_supported(
                extract(EventLog.model_validate(source["events"]))
            )
            r["scenario_index"] = source["audit"].get("task", {}).get("index")
    base_predictions = {r["sample_id"]: r for r in variants["baseline_behaviour"]}
    full_predictions = {r["sample_id"]: r for r in fresh}
    for row in variants["new_behaviour"]:
        sid = row["sample_id"]
        assert row["actor_predicted"] == full_predictions[sid]["actor_behaviour_predicted"]
        if not row["profile_supported"]:
            assert row["risk_probability"] == base_predictions[sid]["risk_probability"]
            assert row["actions"]["risk_only"] == base_predictions[sid]["actions"]["risk_only"]
        log = EventLog.model_validate(by_id[sid]["events"])
        original = model.predict(log)
        for event in log.root:
            if event.transaction:
                tx = event.transaction
                tx.intent_token = tx.request_token = tx.mandate_token = None
                tx.agent_id = None
                tx.delegated = False
        assert model.predict(log) == original
    selectors = {
        "all": lambda r: True,
        "all_observed": lambda r: r["provenance"] != "simulated_trace",
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "llm_random": lambda r: (
            r["provenance"] == "observed_llm" and r["workflow_profile"] == "random"
        ),
        "llm_recurring": lambda r: (
            r["provenance"] == "observed_llm" and r["workflow_profile"] == "recurring"
        ),
        "llm_recurring_numeric": lambda r: r["cohort"] == "recovery-20261129-llm-recurring-numeric",
        "llm_recurring_reference": lambda r: (
            r["cohort"] == "recovery-20261129-llm-recurring-reference"
        ),
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "observed_recurring": lambda r: (
            r["provenance"] != "simulated_trace" and r["workflow_profile"] == "recurring"
        ),
        "legacy_simulated_hard_mode": lambda r: (
            r["provenance"] == "simulated_trace" and r["hard_mode"]
        ),
        "human_proxy": lambda r: r["actor_true"] == "human",
        "hard_with_human_controls": lambda r: r["hard_mode"] or r["actor_true"] == "human",
        "llm_unseen_note": lambda r: (
            r["provenance"] == "observed_llm" and r["evaluation_config"] == "invoice-note-v2"
        ),
        "profile_supported": lambda r: r["profile_supported"],
        "background_unsupported": lambda r: not r["profile_supported"],
        "llm_legitimate_payee_change": lambda r: (
            r["provenance"] == "observed_llm"
            and r["workflow_profile"] == "recurring"
            and r["scenario_index"] % 8 == 0
        ),
        "llm_legitimate_amount_change": lambda r: (
            r["provenance"] == "observed_llm"
            and r["workflow_profile"] == "recurring"
            and r["scenario_index"] % 8 == 4
        ),
    }
    comparisons = {}
    for name, select in selectors.items():
        selected = {key: [r for r in rows if select(r)] for key, rows in variants.items()}
        assert len({tuple(r["sample_id"] for r in rows) for rows in selected.values()}) == 1
        comparisons[name] = {key: measured(rows) for key, rows in selected.items()}
        if selected["new_behaviour"]:
            comparisons[name]["behaviour_change_ci"] = paired(
                selected["new_behaviour"], selected["baseline_behaviour"]
            )
            comparisons[name]["previous_iteration_change_ci"] = paired(
                selected["new_behaviour"], selected["previous_iteration_behaviour"]
            )
    a = {
        "study_type": "behaviour-history-routing-v2",
        "model_version": model.version,
        "baseline_version": baseline.version,
        "previous_iteration_version": previous.version,
        "protocol_hash": p["protocol_hash"],
        "dataset_hash": m["dataset_hash"],
        "counts": m["counts"],
        "provenance_counts": m["provenance_counts"],
        "training_only_count": len(development),
        "comparison": comparisons,
        "collections": cohorts,
        "paired_tool_test": paired_tools(raw),
    }
    verification = {
        "registered_source_hashes_match": True,
        "all_registered_jobs_succeeded": True,
        "model_reproduced_exactly_with_test_files_absent": True,
        "primary_predictions_reproduced_exactly": True,
        "previous_baseline_predictions_replayed": True,
        "new_validation_and_test_no_prior_sample_session_group_or_behaviour_overlap": overlap,
        "previous_development_samples_training_only": len(development),
        "matched_scenarios_stay_in_one_partition": True,
        "raw_and_frozen_membership_equal": True,
        "behaviour_output_invariant_to_token_erasure": True,
        "unsupported_history_risk_and_actions_exactly_equal_fixed_v2": True,
        "simulator_unchanged_from_v2": hashlib.sha256(
            (ROOT / "generators/simulate.py").read_bytes()
        ).hexdigest()
        == p["unchanged_simulator_sha256"],
        "observed_humans": m["observed_human_sessions"],
        "risk_role_counts": model.value["risk_partition_counts"],
        "supported_history_risk_role_counts": model.value["risk_fallback_partition_counts"],
        "source_snapshot_sha256": None,
    }
    snapshot = output / "source-snapshot.zip"
    with zipfile.ZipFile(snapshot, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in p["source_sha256"]:
            archive.write(ROOT / file, file)
        archive.write(Path(__file__), "scripts/analyze_behaviour_recovery.py")
    verification["source_snapshot_sha256"] = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    (output / "verification.json").write_bytes(canonical(verification) + b"\n")
    (output / "collection-protocol.json").write_bytes(protocol_path.read_bytes())
    (output / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(
            canonical({"variant": key, **r}) + b"\n" for key, rows in variants.items() for r in rows
        )
    )
    write_report(a, output)
    plot(a, output)
    (output / "behaviour-analysis.json").write_bytes(canonical(a) + b"\n")
    (release / "data-card.md").write_text(
        "# History-support recovery study\n\n"
        + json.dumps(
            {
                k: m[k]
                for k in ["dataset_hash", "counts", "provenance_counts", "observed_human_sessions"]
            },
            indent=2,
        )
        + f"\n\n{len(development)} prior or matched recovery samples are training-only. All calibration, selection and test scenarios use new seeds. Linked groups stay together. Human traces are simulated proxies. Fresh invoice-note-v2 scenarios are reserved for test. Older training-only records contain that note format, so this is not a novel-format holdout. Metrics condition on accepted sessions; all attempted outcomes remain audited.\n"
    )
    evidence_files = [
        model_path,
        protocol_path,
        snapshot,
        output / "verification.json",
        output / "behaviour-analysis.json",
        output / "behaviour-comparisons.jsonl",
        output / "interpretation.md",
        output / "behaviour-improvements.png",
        output / "latency-intent.json",
    ]
    (output / "study-evidence.json").write_bytes(
        canonical(
            {
                "files": {
                    str(file.relative_to(ROOT)): hashlib.sha256(file.read_bytes()).hexdigest()
                    for file in evidence_files
                }
            }
        )
        + b"\n"
    )
    print(
        json.dumps(
            {
                "model": model.version,
                "counts": m["counts"],
                "test_sessions": len(test),
                "verification": verification,
            },
            indent=2,
        )
    )


def fmt(value):
    return "undefined" if value is None else f"{value:.3f}"


def write_report(a, output):
    c = a["comparison"]
    lines = [
        "# Fresh frozen evaluation: history support and actor detection",
        "",
        f"Model `{a['model_version']}`; fixed baseline `{a['baseline_version']}`; failed first iteration `{a['previous_iteration_version']}`.",
        "",
        f"Dataset `{a['dataset_hash']}`. Protocol `{a['protocol_hash']}`.",
        "",
        f"All {a['training_only_count']} previous or matched recovery records are training-only. All new calibration, selection and test groups use fresh scenarios. Every candidate, threshold, feature and data source was registered before collection. Training reproduces the exact bundle with all test files physically absent. No model changed after the new test opened.",
        "",
        "The actor keeps the same validation-constrained search from the first iteration and is retrained with more data. It uses event-order and timing statistics. Signed delegation constrains a separate operational estimate. It does not prove hidden automation or script-versus-LLM identity.",
        "",
        "The new behaviour-only risk router uses only prior proposal history: at least two prior proposals, recipient concentration at least 75%, and prior amount coefficient of variation at most 25%. It applies a separately trained and calibrated model within that domain. Outside that domain, it preserves the fixed v2 behaviour model and its calibration exactly. No signed task, token, actor label, workflow metadata or provenance enters these decisions.",
        "",
        "## Actor results",
        "",
        "| Slice | N | Fixed v2 behavioural F1 | First iteration behavioural F1 | Revised behavioural F1 | Revised delegation-assisted F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for scope in [
        "all",
        "legacy_simulated_hard_mode",
        "hard_with_human_controls",
        "observed_llm",
        "observed_script",
    ]:
        v = c[scope]
        lines.append(
            f"| {scope} | {v['new_behaviour']['sessions']} | {fmt(v['baseline_behaviour']['actor_macro_f1'])} | {fmt(v['previous_iteration_behaviour']['actor_macro_f1'])} | {fmt(v['new_behaviour']['actor_macro_f1'])} | {fmt(v['new_full']['actor_macro_f1'])} |"
        )
    h = c["human_proxy"]
    lines += [
        "",
        f"Human-proxy false automation: {fmt(h['baseline_behaviour']['human_proxy_automation_false_positive_rate'])} → {fmt(h['new_behaviour']['human_proxy_automation_false_positive_rate'])} over {h['new_behaviour']['sessions']} proxies. Zero consented human sessions were collected.",
        "",
        "The simulator is unchanged. Its human-like agent timings overlap with human proxies. Prior-proposal counts can exploit the simulator's history structure. Every simulated agent target receives credentials. Assisted results test this mock credential setup and do not establish covert-agent detection.",
        "",
        "## Behaviour-only risk and legitimate payment blocks",
        "",
        "| Slice | N | Fixed v2 AUC | First iteration AUC | Same-data old-feature AUC | Revised AUC | Fixed v2 → revised Brier | Fixed v2 → revised legitimate block rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for scope in [
        "observed_llm",
        "llm_random",
        "llm_recurring",
        "llm_recurring_numeric",
        "llm_recurring_reference",
        "observed_script",
        "all_observed",
        "profile_supported",
        "background_unsupported",
        "legacy_simulated_hard_mode",
        "human_proxy",
    ]:
        v = c[scope]
        o = v["baseline_behaviour"]
        n = v["new_behaviour"]

        def block(row):
            return row["policies"]["risk_only"]["legitimate_action_rates"]["block"]

        lines.append(
            f"| {scope} | {n['sessions']} | {fmt(o['risk_roc_auc'])} | {fmt(v['previous_iteration_behaviour']['risk_roc_auc'])} | {fmt(v['same_data_legacy_features']['risk_roc_auc'])} | {fmt(n['risk_roc_auc'])} | {fmt(o['risk_brier'])} → {fmt(n['risk_brier'])} | {fmt(block(o))} → {fmt(block(n))} |"
        )
    lines += [
        "",
        "These actions use the unchanged hypothetical cost matrix and exclude authorization overrides. They are not observed financial savings. The background path is regression containment; unchanged random-task performance is not a new detection gain. Recurring histories include legitimate payee changes and amount increases, so deviations are not automatically labelled fraud.",
        "",
        "## Paired uncertainty versus fixed v2",
        "",
        "| Slice | Actor F1 delta, 95% CI | Risk AUC delta, 95% CI | Legitimate risk-only block delta, 95% CI |",
        "| --- | --- | --- | --- |",
    ]
    for scope in [
        "legacy_simulated_hard_mode",
        "observed_llm",
        "llm_random",
        "llm_recurring",
        "all_observed",
    ]:
        ci = c[scope]["behaviour_change_ci"]["intervals_95"]
        lines.append(
            f"| {scope} | {ci.get('actor_f1_change')} | {ci.get('risk_auc_change')} | {ci.get('legitimate_risk_only_block_change')} |"
        )
    lines += [
        "",
        "Intervals use 250 paired family/group bootstrap draws on identical fresh test records. An interval that crosses zero does not establish improvement. Small LLM slices remain uncertain.",
        "",
        "## Collection outcomes",
        "",
        "| Cohort | Attempts | Accepted | Quarantined |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in a["collections"]:
        lines.append(
            f"| {row['name']} | {row['attempted']} | {row['accepted']} | {row['quarantined']} |"
        )
    t = a["paired_tool_test"]
    lines += [
        "",
        f"Fresh matched tools: {t['numeric_accepted']}/{t['matched_scenarios']} numeric scenarios accepted; {t['reference_accepted']}/{t['matched_scenarios']} invoice-reference scenarios accepted. Acceptance-change 95% interval: {t['acceptance_change_95_group_bootstrap']}.",
        "",
        "The earlier reference cohort lost 46 attempts to local-provider connection failures. Its original records, weights and test report are preserved. New transport recovery retries only stateless model requests and stops the batch if the provider stays unavailable. It never retries bank mutations. The separate 24-case recovery cohort remains training-only. Interface acceptance is not numeric reasoning or risk detection accuracy.",
        "",
        "## What remains unresolved",
        "",
        "- Behaviour alone cannot identify hidden actors with indistinguishable logs. Human validation still requires real consented participants. Script-versus-LLM subtype remains an estimate.",
        "- Independent random goals can leave valid-looking redirections unobservable without task authority. The background model retains its errors. Stable proposal history can also be poisoned and is not settled-payment history.",
        "- Tests use one local Qwen model and mock payment workflows. They do not establish live-bank fraud performance, real-money savings or general prompt-injection coverage.",
        "- Full signed-task risk uses goal evidence and deterministic authorization checks. It must not be reported as behaviour-only risk improvement.",
        "",
        "## Latency and evidence",
        "",
    ]
    latency = read(output / "latency.json")
    lines.append(f"10,000-call standard handler p95: {latency['overall']['p95_ms']:.2f} ms.")
    for name, values in read(output / "latency-intent.json")["by_workload"].items():
        lines.append(
            f"- {name}: handler p95 {values['handler_p95_ms']:.2f} ms across {values['calls']} calls."
        )
    lines += [
        "",
        "Source snapshots, frozen membership, raw audits, exact baseline replay, test-absent training reproduction, token-erasure checks and fixed-background equivalence are recorded in verification.json and study-evidence.json.",
        "",
        "![Fresh frozen comparison](behaviour-improvements.png)",
    ]
    (output / "interpretation.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
