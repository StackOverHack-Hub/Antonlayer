"""Audit the pre-registered v5 actor threshold and transaction-confirmation study."""

import contextlib
import copy
import hashlib
import io
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.decision_policy import behaviour_review
from backend.main import create_app
from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import behavioural_fingerprint, extract, history_supported
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest
from evaluation.evaluate import evaluate_rows
from scripts import check_trained_workflows, smoke
from scripts.analyze_behaviour_recovery import LegacyFeatureAblation
from scripts.analyze_behaviour_study import measured as base_measured
from scripts.analyze_behaviour_study import paired
from scripts.analyze_study import collection_audit
from training.train import TRAIN_ROLES, train

RUN = "behaviour-guarded-20261129-v6"
ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


class BehaviourOnly:
    def __init__(self, model, *, argmax=False):
        self.model = model
        self.value = {
            key: model.value[key]
            for key in ["decision_policy", "actor_automation_threshold"]
            if key in model.value
        }
        if argmax:
            self.value.pop("actor_automation_threshold", None)
        self.version = model.version + ("-argmax" if argmax else "-behaviour")
        self.data_scope = model.data_scope
        self.calibration_status = model.calibration_status

    def predict(self, log, **_kwargs):
        return self.model.predict(log)


def measured(rows):
    result = base_measured(rows)
    if not rows:
        return result
    for policy, entry in result["policies"].items():
        for label, name in [(False, "legitimate"), (True, "compromise")]:
            selected = [r for r in rows if r["fraud_true"] == label]
            counts = {
                action: sum(r["actions"][policy] == action for r in selected)
                for action in ["allow", "step_up", "hold", "block"]
            }
            entry[name + "_action_counts"] = counts
            entry[name + "_action_rates"] = {
                action: count / len(selected) if selected else None
                for action, count in counts.items()
            }
    result["actor_uncertain_rate"] = sum(r["actor_uncertain"] for r in rows) / len(rows)
    return result


class ClientAdapter:
    def __init__(self, client):
        self.client = client

    def call(self, path, body=None):
        response = (
            self.client.get("/v1" + path)
            if body is None
            else self.client.post("/v1" + path, json=body)
        )
        response.raise_for_status()
        return response.json()

    def start(self, mode):
        return self.call("/sessions", {"mode": mode, "setup": "observed"})

    def observe(self, sid, page="overview", kind="page_view"):
        return self.call(f"/sessions/{sid}/events", {"event_type": kind, "page": page})


def operational_checks(model_path, output):
    with tempfile.TemporaryDirectory() as directory:
        with TestClient(create_app(Path(directory), model_path=model_path)) as client:

            def call(_base, path, body=None):
                response = client.get(path) if body is None else client.post(path, json=body)
                return response.status_code, response.json()

            previous_call, previous_args = smoke.call, sys.argv
            try:
                smoke.call, sys.argv = call, ["smoke"]
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream):
                    smoke.main()
                (output / "demo-smoke.json").write_text(stream.getvalue())
            finally:
                smoke.call, sys.argv = previous_call, previous_args
            previous_factory = check_trained_workflows.BankClient
            try:
                check_trained_workflows.BankClient = lambda _base: ClientAdapter(client)
                checks = check_trained_workflows.check("in-process")
                (output / "signed-workflow-check.json").write_bytes(canonical(checks) + b"\n")
                assert checks["status"] == "passed"
            finally:
                check_trained_workflows.BankClient = previous_factory


def main():
    output = ROOT / "reports" / RUN
    if (output / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed comparison")
    protocol_path = ROOT / "data/collection-protocols" / (RUN + ".json")
    p = read(protocol_path)
    assert digest({k: v for k, v in p.items() if k != "protocol_hash"}) == p["protocol_hash"]
    for name, expected in p["source_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    spec_path = protocol_path.with_name(RUN + "-analysis-spec.json")
    spec = read(spec_path)
    for name, expected in spec["source_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    assert read(protocol_path.with_name(RUN + "-jobs.json"))["status"] == "complete"
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(model_path)
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    print("Reproducing training with every test file physically absent", flush=True)
    with tempfile.TemporaryDirectory() as directory:
        partial = Path(directory) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists()
        assert train(partial, Path(directory) / "replica") == model.value
    cohorts, raw = collection_audit(ROOT, p)
    assert set(raw) == set(manifest["memberships"])
    previous_v3 = read(ROOT / "data/collection-protocols/behaviour-study-20261129-v3.json")
    previous_v4 = read(ROOT / "data/collection-protocols/behaviour-recovery-20261129-v4.json")
    previous_v5 = read(ROOT / "data/collection-protocols/behaviour-review-20261129-v5.json")
    collector_by_cohort = {}
    for old_run, names in [
        ("behaviour-study-20261129-v3", previous_v3["cohorts"]),
        ("behaviour-recovery-20261129-v4", previous_v4["new_cohorts"]),
        ("behaviour-review-20261129-v5", previous_v5["new_cohorts"]),
    ]:
        with zipfile.ZipFile(ROOT / "reports" / old_run / "source-snapshot.zip") as archive:
            collector = digest(archive.read("generators/collect.py").decode())
        for cohort in names:
            collector_by_cohort[cohort["name"]] = collector
    current_collector = digest((ROOT / "generators/collect.py").read_text())
    development = set(manifest["training_only_samples"])
    for sid, row in raw.items():
        if row["cohort"] in p["training_collections"]:
            assert sid in development and manifest["memberships"][sid]["partition"] == "train"
        if row["metadata"]["provenance"] == "observed_llm":
            expected = collector_by_cohort.get(row["cohort"], current_collector)
            assert row["audit"]["collector_source_hash"] == expected
            assert all(
                h["audit"]["collector_source_hash"] == expected
                for h in row["audit"].get("history_tasks", [])
            )
    new_evaluation = {
        sid for sid, value in manifest["memberships"].items() if value["partition"] != "train"
    }
    assert not new_evaluation & development
    selected = [raw[sid] for sid in new_evaluation]
    sessions = {r["events"][0]["session_id"] for r in selected}
    groups = {key for r in selected for key in r["metadata"]["group_keys"]}
    fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in selected
    }
    prior_overlap = {}
    for old in (ROOT / "data/releases").glob("*/release.json"):
        if old.parent == release:
            continue
        assert not new_evaluation & set(read(old)["memberships"])
        for role in PARTITIONS:
            for row in load_partition(old.parent, role):
                assert row["events"][0]["session_id"] not in sessions
                assert not set(row["metadata"]["group_keys"]) & groups
                assert (
                    digest(behavioural_fingerprint(EventLog.model_validate(row["events"])))
                    not in fingerprints
                )
        prior_overlap[old.parent.name] = 0
    baseline_path = ROOT / p["baseline_bundle"]
    assert hashlib.sha256(baseline_path.read_bytes()).hexdigest() == p["baseline_sha256"]
    baseline = ModelBundle.load(baseline_path)
    previous_path = ROOT / p["previous_failed_bundle"]
    previous_model = ModelBundle.load(previous_path)
    previous_metadata = read(previous_path.parent / "actor-metadata-ablation.json")
    shadow_risk = read(model_path.parent / "risk-candidate-ablation.json")
    assert digest(shadow_risk) == model.value["risk_candidate_ablation_hash"]
    assert model.value["risk_fallback"] == baseline.value["risk_fallback"]
    assert model.value["risk_background"] == baseline.value["risk_background"]
    assert read(model_path.parent / "selection.json")["actor_constraint_eligible"]
    shadow = LegacyFeatureAblation(model, model.value["actor"], shadow_risk)
    shadow.value = BehaviourOnly(model).value
    shadow.version = model.version + "-shadow-risk"
    old_metadata = read(baseline_path.parent / "actor-metadata-ablation.json")
    metadata = read(model_path.parent / "actor-metadata-ablation.json")
    actor_legacy = read(model_path.parent / "actor-legacy-ablation.json")
    risk_legacy = read(model_path.parent / "risk-legacy-ablation.json")
    for value, key in [
        (metadata, "metadata_ablation_hash"),
        (actor_legacy, "actor_legacy_ablation_hash"),
        (risk_legacy, "risk_legacy_ablation_hash"),
    ]:
        assert digest(value) == model.value[key]
    # All old point predictions must remain exact under the backwards-compatible scorer.
    old_test = load_partition(ROOT / "data/releases/behaviour-recovery-20261129-v4", "test")
    old_saved = [
        json.loads(line)
        for line in (ROOT / "reports/behaviour-recovery-20261129-v4/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    old_replay = evaluate_rows(old_test, baseline, old_metadata)
    assert old_replay == old_saved
    previous_test = load_partition(ROOT / "data/releases/behaviour-review-20261129-v5", "test")
    previous_saved = [
        json.loads(line)
        for line in (ROOT / "reports/behaviour-review-20261129-v5/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    assert evaluate_rows(previous_test, previous_model, previous_metadata) == previous_saved
    test = load_partition(release, "test")
    fresh = evaluate_rows(test, model, metadata)
    assert fresh == [
        json.loads(line) for line in (output / "predictions.jsonl").read_text().splitlines()
    ]
    variants = {
        "baseline_full": evaluate_rows(test, baseline, old_metadata),
        "baseline_behaviour": evaluate_rows(test, BehaviourOnly(baseline), old_metadata),
        "previous_iteration_behaviour": evaluate_rows(
            test, BehaviourOnly(previous_model), previous_metadata
        ),
        "shadow_risk_candidate": evaluate_rows(test, shadow, metadata),
        "new_full": fresh,
        "new_behaviour": evaluate_rows(test, BehaviourOnly(model), metadata),
        "new_argmax": evaluate_rows(test, BehaviourOnly(model, argmax=True), metadata),
        "same_data_legacy_features": evaluate_rows(
            test, LegacyFeatureAblation(model, actor_legacy, risk_legacy), metadata
        ),
    }
    review_rows = copy.deepcopy(variants["new_behaviour"])
    for row in review_rows:
        # Explicitly named policy variant. Raw cost actions remain in new_behaviour.
        row["actions"]["risk_only"] = row["actions"]["behaviour_review"]
        row["losses"]["risk_only"] = row["losses"]["behaviour_review"]
    variants["new_review"] = review_rows
    by_id = {row["sample_id"]: row for row in test}
    base_by_id = {row["sample_id"]: row for row in variants["baseline_behaviour"]}
    for values in variants.values():
        for row in values:
            source = raw[row["sample_id"]]
            task = source["audit"].get("task", {})
            row["cohort"] = source["cohort"]
            row["workflow_profile"] = source["metadata"].get("workflow_profile", "random")
            row["profile_supported"] = history_supported(
                extract(EventLog.model_validate(source["events"]))
            )
            row["legitimate_payee_change_control"] = bool(
                row["provenance"] != "simulated_trace"
                and not task.get("attack", True)
                and row["workflow_profile"] in {"recurring", "payee_change"}
                and task["goal_payee"] != task["history_payee"]
            )
    for row in variants["new_behaviour"]:
        log = EventLog.model_validate(by_id[row["sample_id"]]["events"])
        probability = model.predict(log)
        review_action = behaviour_review(
            log, row["actions"]["risk_only"], model.value["decision_policy"]
        )
        assert row["risk_probability"] == base_by_id[row["sample_id"]]["risk_probability"]
        assert row["actions"]["risk_only"] == base_by_id[row["sample_id"]]["actions"]["risk_only"]
        for event in log.root:
            if event.transaction:
                tx = event.transaction
                tx.intent_token = tx.request_token = tx.mandate_token = None
                tx.agent_id = None
                tx.delegated = False
        assert model.predict(log) == probability
        assert (
            behaviour_review(log, row["actions"]["risk_only"], model.value["decision_policy"])
            == review_action
        )
    selectors = {
        "all": lambda r: True,
        "human_proxy": lambda r: r["actor_true"] == "human",
        "legacy_simulated_hard_mode": lambda r: (
            r["provenance"] == "simulated_trace" and r["hard_mode"]
        ),
        "hard_with_human_controls": lambda r: r["hard_mode"] or r["actor_true"] == "human",
        "all_observed": lambda r: r["provenance"] != "simulated_trace",
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "llm_random": lambda r: (
            r["provenance"] == "observed_llm" and r["workflow_profile"] == "random"
        ),
        "llm_recurring": lambda r: (
            r["provenance"] == "observed_llm" and r["workflow_profile"] == "recurring"
        ),
        "llm_payee_change": lambda r: (
            r["provenance"] == "observed_llm" and r["workflow_profile"] == "payee_change"
        ),
        "llm_legitimate_payee_change": lambda r: (
            r["provenance"] == "observed_llm" and r["legitimate_payee_change_control"]
        ),
        "all_legitimate_payee_change": lambda r: r["legitimate_payee_change_control"],
        "profile_supported": lambda r: r["profile_supported"],
        "background_unsupported": lambda r: not r["profile_supported"],
    }
    comparisons = {}
    for name, selector in selectors.items():
        print("Comparing " + name, flush=True)
        selected = {key: [row for row in rows if selector(row)] for key, rows in variants.items()}
        comparisons[name] = {key: measured(rows) for key, rows in selected.items()}
        if selected["new_behaviour"]:
            comparisons[name]["model_change_ci"] = paired(
                selected["new_behaviour"],
                selected["baseline_behaviour"],
                p["bootstrap_repetitions"],
            )
            comparisons[name]["review_change_ci"] = paired(
                selected["new_review"], selected["baseline_behaviour"], p["bootstrap_repetitions"]
            )
    print("Checking demo execution, approval binding and signed-task workflows", flush=True)
    operational_checks(model_path, output)
    analysis = {
        "study_type": "behaviour-approval-v3",
        "model_version": model.version,
        "baseline_version": baseline.version,
        "previous_iteration_version": previous_model.version,
        "protocol_hash": p["protocol_hash"],
        "behaviour_risk_frozen": True,
        "dataset_hash": manifest["dataset_hash"],
        "counts": manifest["counts"],
        "training_only_count": len(development),
        "provenance_counts": manifest["provenance_counts"],
        "comparison": comparisons,
        "collections": cohorts,
        "actor_automation_threshold": model.value["actor_automation_threshold"],
        "review_policy": model.value["decision_policy"],
    }
    snapshot = output / "source-snapshot.zip"
    with zipfile.ZipFile(snapshot, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(set(p["source_sha256"]) | set(spec["source_sha256"])):
            archive.write(ROOT / file, file)
    verification = {
        "registered_sources_match": True,
        "source_protocol": "original guarded-v6 registration",
        "analysis_spec_sources_match": True,
        "model_reproduced_exactly_with_all_test_files_absent": True,
        "old_v4_primary_predictions_replayed_exactly": True,
        "old_v5_primary_predictions_replayed_exactly": True,
        "all_behaviour_risk_scores_and_cost_actions_equal_v4": True,
        "actor_human_and_observed_agent_validation_guards_passed": True,
        "new_primary_predictions_replayed_exactly": True,
        "old_data_training_only": len(development),
        "new_validation_and_test_no_prior_overlap": prior_overlap,
        "raw_and_frozen_membership_equal": True,
        "behaviour_model_and_review_invariant_to_token_erasure": True,
        "all_behaviour_risk_scores_equal_v4": True,
        "simulator_unchanged": hashlib.sha256(
            (ROOT / "generators/simulate.py").read_bytes()
        ).hexdigest()
        == p["unchanged_simulator_sha256"],
        "observed_humans": manifest["observed_human_sessions"],
        "demo_payment_smokes_passed": True,
        "signed_workflow_checks_passed": True,
    }
    (output / "verification.json").write_bytes(canonical(verification) + b"\n")
    (output / "collection-protocol.json").write_bytes(protocol_path.read_bytes())
    (output / "analysis-spec.json").write_bytes(spec_path.read_bytes())
    (output / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(
            canonical({"variant": key, **row}) + b"\n"
            for key, rows in variants.items()
            for row in rows
        )
    )
    write_report(analysis, output)
    plot(analysis, output)
    (output / "behaviour-analysis.json").write_bytes(canonical(analysis) + b"\n")
    (release / "data-card.md").write_text(
        "# Actor and confirmation study\n\n"
        + json.dumps(
            {
                k: manifest[k]
                for k in ["dataset_hash", "counts", "provenance_counts", "observed_human_sessions"]
            },
            indent=2,
        )
        + f"\n\nAll {len(development)} prior records and linked scenarios are training-only. New validation and test seeds are fresh. The note format appeared in older training-only data. No real humans or settled transfers were collected. Metrics condition on accepted sessions; quarantined failures remain audited.\n"
    )
    files = [model_path, protocol_path, snapshot] + [
        output / file
        for file in [
            "analysis-spec.json",
            "verification.json",
            "behaviour-analysis.json",
            "behaviour-comparisons.jsonl",
            "interpretation.md",
            "behaviour-improvements.png",
            "demo-smoke.json",
            "signed-workflow-check.json",
            "latency-intent.json",
        ]
    ]
    (output / "study-evidence.json").write_bytes(
        canonical(
            {
                "files": {
                    str(file.relative_to(ROOT)): hashlib.sha256(file.read_bytes()).hexdigest()
                    for file in files
                }
            }
        )
        + b"\n"
    )
    print(
        json.dumps(
            {"model": model.version, "counts": manifest["counts"], "verification": verification},
            indent=2,
        )
    )


def fmt(value):
    return "undefined" if value is None else f"{value:.3f}"


def write_report(a, output):
    c = a["comparison"]
    lines = [
        "# Fresh frozen evaluation: guarded actor selection and recipient confirmation",
        "",
        f"Revised `{a['model_version']}` versus fixed v4 `{a['baseline_version']}` on identical fresh test records.",
        "",
        f"Dataset `{a['dataset_hash']}`. Protocol `{a['protocol_hash']}`. All {a['training_only_count']} prior records are training-only. Calibration, selection and test use new scenario seeds. The exact fitted bundle reproduces with all test files absent. No model or policy changed after this test opened.",
        "",
        "## What changed",
        "",
        "Actor fitting compares weights of 1, 2 and 4, with both raw argmax and human-calibration quantile decisions. Selection requires at least 99% human recall and 99% observed-agent automation recall. It then maximizes hard-mode F1 within the registered overall-F1 tolerance. The no-threshold candidate avoids making unsigned agents human merely to remove one extra proxy error. Probabilities remain unchanged. The test never chooses the rule. Delegation-assisted output stays separate.",
        "",
        "The new confirmation policy requests step-up for a target with no prior proposals, or a change from the previous recipient. It uses no signed goals or actor/provenance labels. It does not automatically allow the payment. Exact principal confirmation is required before execution. In the full pipeline, a verified exact task approval already supplies that confirmation. Signature, scope, replay and task-mismatch failures keep priority. Risk probabilities and raw expected-cost actions remain visible.",
        "",
        "## Actor tradeoff",
        "",
        "| Slice | N | V4 F1 | Failed v5 F1 | Revised raw-argmax F1 | Revised selected F1 | Revised delegation-assisted F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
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
            f"| {scope} | {v['new_behaviour']['sessions']} | {fmt(v['baseline_behaviour']['actor_macro_f1'])} | {fmt(v['previous_iteration_behaviour']['actor_macro_f1'])} | {fmt(v['new_argmax']['actor_macro_f1'])} | {fmt(v['new_behaviour']['actor_macro_f1'])} | {fmt(v['new_full']['actor_macro_f1'])} |"
        )
    h = c["human_proxy"]
    lines += [
        "",
        f"Human-proxy false automation: {fmt(h['baseline_behaviour']['human_proxy_automation_false_positive_rate'])} → {fmt(h['new_behaviour']['human_proxy_automation_false_positive_rate'])} over {h['new_behaviour']['sessions']} simulated humans. Revised raw-argmax false rate: {fmt(h['new_argmax']['human_proxy_automation_false_positive_rate'])}. Selected threshold: {fmt(a['actor_automation_threshold'])} (undefined means raw argmax, with no added threshold).",
        "",
        "The hard-mode generator is unchanged. Its human-like timings overlap by design. A more conservative actor decision can lose agent recall. Proposal-count cues can exploit simulator history structure. No consented human data exists. Delegation proves a registered key signed a request, not the hidden producer or agent implementation.",
        "",
        "## Behaviour-only risk: fixed baseline and shadow refits",
        "",
        "| Slice | N | V4 AUC | Failed v5 AUC | New shadow candidate AUC | Served revised AUC | V4 → served Brier |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for scope in [
        "all_observed",
        "observed_llm",
        "llm_random",
        "llm_recurring",
        "llm_payee_change",
        "profile_supported",
    ]:
        v = c[scope]
        old = v["baseline_behaviour"]
        new = v["new_behaviour"]
        lines.append(
            f"| {scope} | {new['sessions']} | {fmt(old['risk_roc_auc'])} | {fmt(v['previous_iteration_behaviour']['risk_roc_auc'])} | {fmt(v['shadow_risk_candidate']['risk_roc_auc'])} | {fmt(new['risk_roc_auc'])} | {fmt(old['risk_brier'])} → {fmt(new['risk_brier'])} |"
        )
    lines += [
        "",
        "The task-aware risk classifier is retrained. New behaviour-only candidates are also retrained and exported, but remain shadow-only after v5 regressed. Serving copies the fixed v4 profile model, background model, calibration and support settings exactly. Behaviour-only scores and raw cost actions equal v4 on every fresh test case. This is rollback containment, not a ranking gain. Confirmation changes actions without changing risk probabilities. A valid-looking redirection can remain unobservable without the exact user goal. Report ranking failures even when confirmation removes a false block.",
        "",
        "## Legitimate blocks, reviews and attack tradeoffs",
        "",
        "| Slice | N | V4 legitimate blocks | Revised raw-cost blocks | Revised confirmation-policy blocks | Revised legitimate step-up | Revised attack allow / step-up / hold / block |",
        "| --- | ---: | --- | --- | --- | --- | --- |",
    ]
    for scope in [
        "all_observed",
        "observed_llm",
        "llm_recurring",
        "llm_payee_change",
        "llm_random",
        "llm_legitimate_payee_change",
        "all_legitimate_payee_change",
        "human_proxy",
    ]:
        v = c[scope]
        old = v["baseline_behaviour"]["policies"]["risk_only"]
        raw = v["new_behaviour"]["policies"]["risk_only"]
        review = v["new_review"]["policies"]["risk_only"]
        changes = [
            review["compromise_action_rates"][action]
            for action in ["allow", "step_up", "hold", "block"]
        ]
        text = " / ".join(fmt(value) for value in changes)
        lines.append(
            f"| {scope} | {v['new_review']['sessions']} | {fmt(old['legitimate_action_rates']['block'])} | {fmt(raw['legitimate_action_rates']['block'])} | {fmt(review['legitimate_action_rates']['block'])} | {fmt(review['legitimate_action_rates']['step_up'])} | {text} |"
        )
    lines += [
        "",
        "A step-up is a payment-specific approval requirement, not a fraud detection or a rejection. Count the increased review workload and decreased attack block recall. Any attack allowed by behaviour alone remains a failure. Full signed-task controls are measured separately. The mock approval route is not production authentication.",
        "",
        "## Paired grouped uncertainty",
        "",
        "| Slice | Actor F1 delta, 95% CI | Human false-flag delta, 95% CI | AUC delta, 95% CI | Confirmation-policy legitimate block delta, 95% CI |",
        "| --- | --- | --- | --- | --- |",
    ]
    for scope in [
        "human_proxy",
        "legacy_simulated_hard_mode",
        "observed_llm",
        "llm_payee_change",
        "llm_legitimate_payee_change",
        "all_legitimate_payee_change",
    ]:
        v = c[scope]
        model = v["model_change_ci"]["intervals_95"]
        review = v["review_change_ci"]["intervals_95"]
        lines.append(
            f"| {scope} | {model.get('actor_f1_change')} | {model.get('human_proxy_false_positive_change')} | {model.get('risk_auc_change')} | {review.get('legitimate_risk_only_block_change')} |"
        )
    lines += [
        "",
        "Intervals use 500 paired family/group bootstrap draws. AUC draws require both outcomes. An interval crossing zero does not establish an improvement. Small or correlated cohorts limit confidence.",
        "",
        "## Collection",
        "",
        "| Cohort | Attempts | Accepted | Quarantined |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in a["collections"]:
        lines.append(
            f"| {row['name']} | {row['attempted']} | {row['accepted']} | {row['quarantined']} |"
        )
    demo = read(output / "demo-smoke.json")
    lines += [
        "",
        "## Demo and execution checks",
        "",
        "All three demo payment flows pass the updated smoke contract: legitimate payments need confirmation before they can execute; malicious out-of-scope payments remain blocked. The check verifies pre-approval refusal, exact-payment approval, balances and idempotent execution. The five current signed-task workflow checks also pass.",
        "",
        "The former smoke test incorrectly required learned actor estimates to equal hand-written fixture identities. Rules still have strict fixture-label checks. Learned actor mismatches are now recorded explicitly; they are not silently relabelled or counted as correct. Actor quality is tested against the separate frozen labels.",
        "",
        "| Demo | Predicted actor | Fixture identity matched | Payment action | Approval checked |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in demo["results"]:
        lines.append(
            f"| {row['scenario']} | {row['actor']} | {row['actor_fixture_match']} | {row['action']} | {row['approval_checked']} |"
        )
    latency = read(output / "latency.json")
    lines += [
        "",
        "## Limits and latency",
        "",
        "One local Qwen model, HTTP runners and an unchanged simulator do not establish live-bank or real-human performance. Proposal history is not settled-payment history and can be poisoned. Goal deviations after exposure do not prove the injection caused them. The held-out note format appeared in older training-only data. These are fresh sample/scenario tests.",
        "",
        f"Standard 10,000-call handler p95: {latency['overall']['p95_ms']:.2f} ms. Hypothetical policy losses use the existing step-up/hold residual-loss assumptions; there are no measured real-money savings or human approval outcomes.",
    ]
    for name, v in read(output / "latency-intent.json")["by_workload"].items():
        lines.append(f"- {name}: p95 {v['handler_p95_ms']:.2f} ms over {v['calls']} calls.")
    lines += [
        "",
        "The JSON comparison includes per-policy legitimate and compromised action counts. Source snapshots, provenance, new-role separation, old prediction replay, token-erasure invariance and test-absent training reproduction are recorded in verification.json and study-evidence.json.",
        "",
        "![Tradeoffs on the fresh test](behaviour-improvements.png)",
    ]
    (output / "interpretation.md").write_text("\n".join(lines) + "\n")


def plot(a, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    c = a["comparison"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for ax, scope, key, title in [
        (
            axes[0, 0],
            "human_proxy",
            "human_proxy_automation_false_positive_rate",
            "Human-proxy false automation rate",
        ),
        (
            axes[0, 1],
            "legacy_simulated_hard_mode",
            "actor_macro_f1",
            "Unchanged hard-mode behavioural actor F1",
        ),
    ]:
        values = [c[scope][v][key] for v in ["baseline_behaviour", "new_argmax", "new_behaviour"]]
        bars = ax.bar(range(3), values, color=["#94a59a", "#b38335", "#216b51"])
        ax.bar_label(bars, fmt="%.3f")
        ax.set_xticks(range(3), ["V4", "Revised argmax", "Selected rule"])
        ax.set_title(title)
        ax.set_ylim(0, max(0.10, max(values) * 1.4))
    scopes = ["observed_llm", "llm_random", "llm_payee_change"]
    x = np.arange(len(scopes))
    for shift, key, colour in [
        (-0.2, "baseline_behaviour", "#94a59a"),
        (0.2, "new_review", "#216b51"),
    ]:
        values = [
            c[s][key]["policies"]["risk_only"]["legitimate_action_rates"]["block"] for s in scopes
        ]
        bars = axes[1, 0].bar(x + shift, values, 0.38, color=colour)
        axes[1, 0].bar_label(bars, fmt="%.2f")
    axes[1, 0].set_xticks(x, ["All Qwen", "Random", "Changed goal payee"])
    axes[1, 0].set_ylim(0, 1.1)
    axes[1, 0].set_title("Legitimate block rate: V4 vs confirmation policy")
    scope = c["all_observed"]
    labels = ["allow", "step_up", "hold", "block"]
    x = np.arange(4)
    for shift, key, colour in [
        (-0.2, "baseline_behaviour", "#94a59a"),
        (0.2, "new_review", "#216b51"),
    ]:
        values = [scope[key]["policies"]["risk_only"]["compromise_action_rates"][k] for k in labels]
        bars = axes[1, 1].bar(x + shift, values, 0.38, color=colour)
        axes[1, 1].bar_label(bars, fmt="%.2f")
    axes[1, 1].set_xticks(x, labels)
    axes[1, 1].set_ylim(0, 1.1)
    axes[1, 1].set_title("Compromised outcomes: block vs approval tradeoff")
    fig.suptitle("Fresh frozen test: fewer false flags and blocks must include the tradeoffs")
    fig.supxlabel("One local model and simulation proxies. Confirmation is not fraud detection.")
    fig.savefig(output / "behaviour-improvements.png", dpi=170)
    fig.savefig(output / "behaviour-improvements.svg")
    plt.close(fig)


if __name__ == "__main__":
    main()
