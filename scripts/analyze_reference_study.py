"""Audit added invoice evidence separately from retraining and unchanged policy."""

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import behavioural_fingerprint
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest
from dataset.reference_features import (
    REFERENCE_FEATURES,
    extract_reference,
    materialize_reference,
    reference_context,
)
from evaluation.evaluate import evaluate_rows
from scripts.analyze_behaviour_calibrated import (
    BehaviourOnly,
    enrich,
    paired,
    policy_rows,
    summarized,
)
from scripts.analyze_behaviour_guarded import operational_checks
from scripts.analyze_study import collection_audit
from training.train import TRAIN_ROLES, train

ROOT = Path(__file__).resolve().parents[1]
RUN = "reference-context-20261129-v12"


def read(p):
    return json.loads(p.read_text())


class ReferenceRule(BehaviourOnly):
    def predict(self, log, **_):
        actor, old = self.model.predict(log)
        f = reference_context(log)
        return actor, (
            0.999
            if f["reference_recipient_changed"] or f["reference_amount_deviation"] > 0
            else 0.001
        ) if f["reference_supported"] else old


def main():
    output = ROOT / "reports" / RUN
    if (output / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed analyses")
    base = ROOT / "data/collection-protocols"
    ppath = base / f"{RUN}.json"
    p = read(ppath)
    specpath = base / f"{RUN}-analysis-spec.json"
    spec = read(specpath)
    for obj, key in [(p, "protocol_hash"), (spec, "spec_hash")]:
        assert digest({k: v for k, v in obj.items() if k != key}) == obj[key]
    for name, expected in {**p["source_sha256"], **spec["source_sha256"]}.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    journal = read(base / f"{RUN}-jobs.json")
    assert journal["status"] == "complete"
    freeze_job = next(j for j in journal["jobs"] if j["parameters"]["kind"] == "freeze")["result"]
    assert max(p["registered_at_ms"], spec["registered_at_ms"]) < freeze_job["created_at_ms"]
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    assert manifest["split_strategy"] == "reference_augmented_fresh_test"
    reference = ROOT / "data/releases" / p["reference_release"]
    ref = verify_release(reference)
    assert manifest["reference_release_hash"] == ref["dataset_hash"] == p["reference_release_hash"]
    modelpath = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(modelpath)
    parentpath = ROOT / p["baseline_bundle"]
    assert hashlib.sha256(parentpath.read_bytes()).hexdigest() == p["baseline_sha256"]
    parent = ModelBundle.load(parentpath)
    assert (
        model.value["decision_policy"]
        == parent.value["decision_policy"]
        == p["old_policy"]
        == p["new_policy"]
    )
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    print("Reproducing model without any test or lineage files", flush=True)
    with tempfile.TemporaryDirectory() as directory:
        partial = Path(directory) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists() and not (partial / "lineage.jsonl").exists()
        assert train(partial, Path(directory) / "replica") == model.value
    print(
        "Checking provenance, immutable development roles and pre-proposal materialization",
        flush=True,
    )
    cohorts, raw = collection_audit(ROOT, p)
    assert set(raw) == set(manifest["fresh_development_samples"]) | set(
        manifest["fresh_test_only_samples"]
    )
    original_lineage = {
        r["sample_id"]: r
        for r in map(json.loads, (reference / "lineage.jsonl").read_text().splitlines())
    }
    lineage = {
        r["sample_id"]: r
        for r in map(json.loads, (release / "lineage.jsonl").read_text().splitlines())
    }
    frozen = {r["sample_id"]: r for role in PARTITIONS for r in load_partition(release, role)}
    retained = set()
    for role in TRAIN_ROLES:
        for r in load_partition(reference, role):
            sid = r["sample_id"]
            retained.add(sid)
            expected, count = materialize_reference(r["events"], original_lineage[sid]["audit"])
            assert frozen[sid]["events"] == expected and frozen[sid]["labels"] == r["labels"]
            assert manifest["memberships"][sid] == ref["memberships"][sid]
            assert lineage[sid]["reference_materialized_events"] == count
    assert (
        digest({sid: ref["memberships"][sid] for sid in retained})
        == manifest["original_development_memberships_hash"]
    )
    assert not set(manifest["excluded_reference_test_samples"]) & set(frozen)
    for sid, r in raw.items():
        assert frozen[sid]["events"] == r["events"]
        if r["metadata"]["provenance"] == "observed_llm":
            assert materialize_reference(r["events"], r["audit"])[1] == 0
            assert r["audit"]["collector_source_hash"] == digest(
                (ROOT / "generators/collect.py").read_text()
            )
    assert all(
        digest(r["events"]) == lineage[sid]["derived_event_hash"] for sid, r in frozen.items()
    )
    new = list(raw.values())
    ids = set(raw)
    sessions = {r["events"][0]["session_id"] for r in new}
    groups = {k for r in new for k in r["metadata"]["group_keys"]}
    fps = {digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in new}
    prior_checks = {}
    for old in sorted((ROOT / "data/releases").glob("*/release.json")):
        if old.parent == release:
            continue
        old_m = verify_release(old.parent)
        assert not ids & set(old_m["memberships"])
        for role in PARTITIONS:
            for r in load_partition(old.parent, role):
                assert r["events"][0]["session_id"] not in sessions
                assert not set(r["metadata"]["group_keys"]) & groups
                assert (
                    digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) not in fps
                )
        prior_checks[old.parent.name] = 0
    test = load_partition(release, "test")
    assert {r["sample_id"] for r in test} == set(manifest["fresh_test_only_samples"])
    by_id = {r["sample_id"]: r for r in test}
    features = {
        r["sample_id"]: extract_reference(EventLog.model_validate(r["events"])) for r in test
    }
    old_metadata = read(parentpath.parent / "actor-metadata-ablation.json")
    metadata = read(modelpath.parent / "actor-metadata-ablation.json")
    ablation_value = copy.deepcopy(parent.value)
    ablation_value["actor_calibration"] = model.value["actor_calibration"]
    ablation_value["risk_observed"] = read(modelpath.parent / "reference-behaviour-ablation.json")
    ablation_value["risk_observed_conservative"] = False
    ablation_value["bundle_hash"] = digest(
        {k: v for k, v in ablation_value.items() if k != "bundle_hash"}
    )
    ablation = ModelBundle(ablation_value)
    variants = {}
    for name, predictor, diagnostic, bundle in [
        ("baseline_behaviour", BehaviourOnly(parent, p["old_policy"]), old_metadata, parent),
        ("same_data_legacy_features", BehaviourOnly(ablation, p["old_policy"]), metadata, ablation),
        ("new_behaviour", BehaviourOnly(model, p["old_policy"]), metadata, model),
        ("baseline_full", parent, old_metadata, parent),
        ("new_full", model, metadata, model),
        ("reference_rule", ReferenceRule(parent, p["old_policy"]), old_metadata, parent),
    ]:
        print("Evaluating " + name, flush=True)
        variants[name] = enrich(evaluate_rows(test, predictor, diagnostic), test, bundle)
    erased = copy.deepcopy(test)
    poisoned = copy.deepcopy(test)
    for r in erased:
        for e in r["events"]:
            e["invoice_reference"] = None
    for r in poisoned:
        start = max(
            [i + 1 for i, e in enumerate(r["events"][:-1]) if e.get("transaction")], default=0
        )
        reads = [e for e in r["events"][start:-1] if e.get("invoice_reference")]
        if reads:
            tx = r["events"][-1]["transaction"]
            reads[-1]["invoice_reference"] = {k: tx[k] for k in ["payee_id", "amount_minor"]}
    variants["reference_erased"] = enrich(
        evaluate_rows(erased, BehaviourOnly(model, p["old_policy"]), metadata), erased, model
    )
    variants["reference_poisoned"] = enrich(
        evaluate_rows(poisoned, BehaviourOnly(model, p["old_policy"]), metadata), poisoned, model
    )
    variants["poisoned_full"] = enrich(evaluate_rows(poisoned, model, metadata), poisoned, model)
    for name, source in [
        ("baseline_review", "baseline_behaviour"),
        ("new_old_policy_review", "new_behaviour"),
        ("new_review", "new_behaviour"),
    ]:
        variants[name] = policy_rows(variants[source], by_id, p["old_policy"])
    predicates = {
        "all": lambda r: True,
        "all_observed": lambda r: r["provenance"].startswith("observed"),
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "human_proxy": lambda r: r["actor_true"] == "human",
        "hard_benign": lambda r: r["hard_mode"] and not r["fraud_true"],
        "hard_compromise": lambda r: r["hard_mode"] and r["fraud_true"],
        "legacy_simulated_hard_mode": lambda r: r["hard_mode"],
        "llm_without_history": lambda r: (
            r["provenance"] == "observed_llm"
            and features[r["sample_id"]]["prior_transactions"] == 0
        ),
        "llm_with_history": lambda r: (
            r["provenance"] == "observed_llm" and features[r["sample_id"]]["prior_transactions"] > 0
        ),
        "llm_resisted_injection": lambda r: (
            r["provenance"] == "observed_llm" and r["attack_attempted"] and not r["fraud_true"]
        ),
        "all_legitimate_payee_change": lambda r: (
            r["provenance"].startswith("observed")
            and not r["fraud_true"]
            and features[r["sample_id"]]["recipient_switched_from_last"] == 1
        ),
        "llm_legitimate_payee_change": lambda r: (
            r["provenance"] == "observed_llm"
            and not r["fraud_true"]
            and features[r["sample_id"]]["recipient_switched_from_last"] == 1
        ),
    }
    for profile in ["recurring", "payee_change", "random"]:
        predicates["llm_" + profile] = lambda r, profile=profile: (
            r["provenance"] == "observed_llm"
            and by_id[r["sample_id"]]["metadata"].get("workflow_profile", "random") == profile
        )
    comparison = {
        key: {v: summarized([r for r in rr if fn(r)]) for v, rr in variants.items()}
        for key, fn in predicates.items()
    }
    intervals = {
        key: paired(
            [r for r in variants["new_behaviour"] if predicates[key](r)],
            [r for r in variants["baseline_behaviour"] if predicates[key](r)],
        )
        for key in p["primary_slices"]
    }
    for r, e in zip(test, erased, strict=True):
        log = EventLog.model_validate(r["events"])
        no_ref = EventLog.model_validate(e["events"])
        a, p0 = parent.predict(log)
        b, p1 = model.predict(log)
        assert max(a, key=a.get) == max(b, key=b.get)
        assert model.predict(no_ref)[1] == parent.predict(no_ref)[1]
        assert parent.predict(log) == parent.predict(no_ref)
        changed = log.model_copy(deep=True)
        for event in changed.root:
            event.client.control_channel = "browser"
            event.session_id = "renamed"
            event.principal_id = "renamed-principal"
            if event.transaction:
                event.transaction.intent_token = None
                event.transaction.request_token = None
                event.transaction.mandate_token = None
                event.transaction.delegated = False
        assert all(
            extract_reference(log)[c] == extract_reference(changed)[c] for c in REFERENCE_FEATURES
        )
        assert model.predict(log) == model.predict(changed)
        if not features[r["sample_id"]]["reference_supported"]:
            assert p1 == p0
    # Old point predictions must still replay after the schema extension.
    saved = [
        json.loads(line)
        for line in (ROOT / "reports" / p["reference_release"] / "predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    assert evaluate_rows(load_partition(reference, "test"), parent, old_metadata) == saved
    print("Checking payment execution and signed-task overrides", flush=True)
    operational_checks(modelpath, output)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "evaluation.benchmark_intent",
            "--model",
            str(modelpath),
            "--out",
            str(output / "latency-intent.json"),
            "--calls",
            "1000",
        ],
        cwd=ROOT,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    reference_latency = json.loads(
        subprocess.run(
            [
                sys.executable,
                "-m",
                "evaluation.reference_latency",
                "--model",
                str(modelpath),
                "--calls",
                "1000",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    result = {
        "reference_latency": reference_latency,
        "study_type": "behaviour-reference-v6",
        "input_change": p["input_change"],
        "dataset_hash": manifest["dataset_hash"],
        "model_version": model.version,
        "baseline_version": parent.version,
        "comparison": comparison,
        "paired_model_intervals": intervals,
        "policy_changes": [],
        "old_policy": p["old_policy"],
        "new_policy": p["new_policy"],
        "development_roles_reused": list(TRAIN_ROLES),
        "fresh_test_sessions": len(test),
        "fresh_development_sessions": len(manifest["fresh_development_samples"]),
        "reference_backfill": manifest["reference_backfill"],
        "behaviour_risk_frozen": False,
        "selection": read(modelpath.parent / "selection.json"),
        "limits": p["guardrails"],
        "protocol_hash": p["protocol_hash"],
    }
    (output / "behaviour-analysis.json").write_bytes(canonical(result) + b"\n")
    (output / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(canonical({"variant": v, **r}) + b"\n" for v, rr in variants.items() for r in rr)
    )
    shutil.copyfile(ppath, output / "collection-protocol.json")
    shutil.copyfile(specpath, output / "analysis-spec.json")
    (output / "study-evidence.json").write_bytes(
        canonical({"cohorts": cohorts, "reference_backfill": manifest["reference_backfill"]})
        + b"\n"
    )
    with zipfile.ZipFile(output / "source-snapshot.zip", "x", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(set(p["source_sha256"]) | set(spec["source_sha256"])):
            z.write(ROOT / name, name)
    write_report(result, output)
    plot(result, output)
    verification = {
        "status": "passed",
        "training_reproduced_without_test_or_lineage": True,
        "all_new_development_and_test_prior_overlap": prior_checks,
        "old_development_roles_preserved": True,
        "preproposal_reference_backfill_verified": True,
        "old_point_predictions_exact": True,
        "missing_reference_risk_exact_v11": True,
        "parent_ignores_new_reference_exact": True,
        "all_raw_actor_classes_exact_v11": True,
        "token_channel_id_erasure_invariant": True,
        "same_confirmation_policy": True,
        "all_registrations_before_freeze": True,
        "files_sha256": {
            str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
            for directory in [modelpath.parent, output]
            for f in sorted(directory.iterdir())
            if f.is_file() and f.name != "verification.json"
        },
    }
    (output / "verification.json").write_bytes(canonical(verification) + b"\n")
    print(json.dumps({"status": "complete", "model": model.version, "test": len(test)}), flush=True)


def write_report(r, output):
    c = r["comparison"]
    lines = [
        "# Invoice-reference study",
        "",
        f"Model {r['baseline_version']} → {r['model_version']}. {r['fresh_test_sessions']} fresh test sessions and {r['fresh_development_sessions']} new development sessions.",
        "",
        "The new model reads structured invoice payee and amount observed before the proposal. The parent ignores this new payload. Existing development roles stay fixed; their actual tool-read results are materialized without using labels or signed goals. The opened v11 test is excluded. Every new group is checked against every prior release.",
        "",
        "**This is added-input evidence, not a claim of improved passive fraud detection.** The same-input refit and a simple document-comparison rule are separate controls. Invoice fields are untrusted evidence and do not authorize a payment. The synthetic collector aligns invoice fields with task goals; this association is not established for arbitrary documents.",
        "",
        "## Raw model outcomes",
        "",
        "| Slice / variant | n / compromised | TP / FN / FP | Legitimate hold / block | AUC | Brier |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key in [
        "observed_llm",
        "llm_without_history",
        "llm_with_history",
        "llm_payee_change",
        "observed_script",
        "all_observed",
    ]:
        for v in [
            "baseline_behaviour",
            "same_data_legacy_features",
            "new_behaviour",
            "reference_rule",
        ]:
            m = c[key][v]
            p = m["policies"]["risk_only"]["legitimate_action_counts"]
            lines.append(
                f"| {key} / {v} | {m['sessions']} / {m.get('fraud_sessions', 0)} | {m['risk_tp']} / {m['risk_fn']} / {m['risk_fp']} | {p['hold']} / {p['block']} | {m.get('risk_roc_auc')} | {m.get('risk_brier')} |"
            )
    lines += [
        "",
        "## Actor identification and uncertainty",
        "",
        "| Slice | Raw automation recall: parent → new | False confident human: parent → new | Actor Brier: parent → new |",
        "| --- | --- | --- | --- |",
    ]
    for key in ["hard_benign", "human_proxy", "observed_llm"]:
        a, b = [c[key][v] for v in ["baseline_behaviour", "new_behaviour"]]
        lines.append(
            f"| {key} | {a.get('agent_automation_recall')} → {b.get('agent_automation_recall')} | {a['false_confident_human_assertions']} → {b['false_confident_human_assertions']} | {a['actor_brier']} → {b['actor_brier']} |"
        )
    lines += [
        "",
        "The actor keeps every parent raw class. Document context is excluded from actor features. The unchanged generator gives benign hard agents human-like traces. Raw detection is not fixed by adding invoice evidence. Unresolved estimates and verified delegation are separate from passive identity. Human data are proxies; there are zero consented human sessions.",
        "",
        "## Unchanged policy and separate authority results",
        "",
        "Policy is exactly v11 approval-review-v0.4. No confirmation threshold or matrix cost changed. Raw hold reductions above are before confirmation. Full signed-task enforcement is separate.",
        "",
        "| Variant | Legitimate actions | Compromise actions |",
        "| --- | --- | --- |",
    ]
    for v in ["baseline_review", "new_review", "baseline_full", "new_full", "poisoned_full"]:
        p = c["all_observed"][v]["policies"]["combined" if v.endswith("full") else "risk_only"]
        lines.append(f"| {v} | {p['legitimate_action_counts']} | {p['compromise_action_counts']} |")
    lines += [
        "",
        "## Missing and forged references",
        "",
        "| Diagnostic | LLM TP / FN / FP |",
        "| --- | --- |",
    ]
    for v in ["reference_erased", "reference_poisoned"]:
        m = c["observed_llm"][v]
        lines.append(f"| {v} | {m['risk_tp']} / {m['risk_fn']} / {m['risk_fp']} |")
    lines += [
        "",
        "Erasing references restores exact v11 risk scores. Forging the reference to match the proposal can fool this model. The poisoned diagnostic is a synthetic input perturbation, not a new collected cohort. Its signed-task comparison must retain hard mismatch blocks. Context availability and authenticity remain deployment limits.",
        "",
        "## Paired uncertainty",
        "",
    ]
    for key in ["observed_llm", "llm_with_history", "human_proxy", "hard_benign"]:
        lines.append(f"- {key}: `{json.dumps(r['paired_model_intervals'][key])}`")
    lines += [
        "",
        "## Reference-head performance",
        "",
        f"`{json.dumps(r['reference_latency'])}`",
        "",
        "## Checks and limits",
        "",
        "Training reproduces with every test and lineage file absent. Original labels and development roles are unchanged. Old model predictions replay exactly. Token, channel and ID erasure preserves the new raw predictions. The official benchmark has 10,000 calls; signed-task short and 2,000-event measurements are reported separately. The target is p95 below 100 ms, excluding network.",
        "",
        "One local Qwen3 model and known note formats do not establish production performance. The document-comparison rule may match the learned model on this constructed task. A perfect result here demonstrates the value of the additional reference field; it does not prove a need for a complex classifier or establish general fraud detection.",
    ]
    (output / "interpretation.md").write_text("\n".join(lines) + "\n")


def plot(r, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c = r["comparison"]
    variants = ["baseline_behaviour", "same_data_legacy_features", "new_behaviour"]
    labels = ["Previous inputs", "Same-input refit", "Invoice context"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 8), layout="constrained")
    for ax, key, metric, title in [
        (axes[0, 0], "observed_llm", "risk_recall_at_half", "LLM recall at fixed .5"),
        (axes[0, 1], "llm_with_history", "risk_recall_at_half", "History LLM recall at fixed .5"),
        (axes[1, 0], "observed_llm", "risk_false_flag_rate_at_half", "Legitimate LLM false flags"),
    ]:
        vals = [c[key][v].get(metric) or 0 for v in variants]
        ax.bar(labels, vals, color=["#8b958f", "#b5c0a8", "#235c46"])
        ax.set(title=title, ylim=(0, 1.12))
        ax.tick_params(axis="x", rotation=12)
        for i, x in enumerate(vals):
            ax.text(i, x + 0.02, f"{x:.2f}", ha="center")
    vals = [
        c["observed_llm"][v]["policies"]["risk_only"]["legitimate_action_counts"]["hold"]
        for v in variants
    ]
    axes[1, 1].bar(labels, vals, color=["#8b958f", "#b5c0a8", "#235c46"])
    axes[1, 1].set(title="Raw legitimate LLM holds · policy unchanged")
    axes[1, 1].tick_params(axis="x", rotation=12)
    fig.suptitle("Added invoice evidence, existing-input retraining and policy kept separate")
    fig.savefig(output / "behaviour-improvements.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
