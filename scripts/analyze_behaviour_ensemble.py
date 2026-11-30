"""Separate raw model gains, unchanged-rule outcomes, hold review and signed evidence."""

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, log_loss, roc_auc_score

from backend.decision_policy import behaviour_review
from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.features import behavioural_fingerprint
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.preparation_features import PREPARATION_FEATURES, extract_preparation
from dataset.records import canonical, digest
from evaluation.evaluate import evaluate_rows, loss
from scripts.analyze_behaviour_guarded import measured, operational_checks
from scripts.analyze_study import collection_audit
from training.train import TRAIN_ROLES, train

ROOT = Path(__file__).resolve().parents[1]
RUN = "behaviour-ensemble-20261129-v11"
CLASSES = ["human", "llm_agent", "scripted_bot"]


def read(path):
    return json.loads(path.read_text())


class BehaviourOnly:
    def __init__(self, model, policy):
        self.model = model
        self.value = {"decision_policy": policy, "actor_automation_threshold": None}
        if model.value.get("actor_assessment_version"):
            self.value["actor_assessment_version"] = model.value["actor_assessment_version"]
        self.version = model.version + "-behaviour"
        self.data_scope = model.data_scope
        self.calibration_status = model.calibration_status

    def predict(self, log, **_):
        return self.model.predict(log)


def enrich(points, rows, model):
    for p, r in zip(points, rows, strict=True):
        a = model.predict(EventLog.model_validate(r["events"]))[0]
        if p["actor_evidence"] == "verified_agent_request":
            mass = a["llm_agent"] + a["scripted_bot"]
            a = {
                "human": 0.0,
                "llm_agent": a["llm_agent"] / mass if mass else 0.5,
                "scripted_bot": a["scripted_bot"] / mass if mass else 0.5,
            }
        p["actor_probabilities"] = a
    return points


def summarized(rows):
    m = measured(rows)
    if not rows:
        return m
    bad = [r for r in rows if r["fraud_true"]]
    good = [r for r in rows if not r["fraud_true"]]
    tp = sum(r["risk_probability"] >= 0.5 for r in bad)
    fp = sum(r["risk_probability"] >= 0.5 for r in good)
    m.update(
        risk_tp=tp,
        risk_fn=len(bad) - tp,
        risk_fp=fp,
        risk_tn=len(good) - fp,
        risk_recall_at_half=tp / len(bad) if bad else None,
        risk_false_flag_rate_at_half=fp / len(good) if good else None,
        mean_risk_probability=float(np.mean([r["risk_probability"] for r in rows])),
    )
    truth = [r["actor_true"] for r in rows]
    probs = np.array([[r["actor_probabilities"][k] for k in CLASSES] for r in rows])
    m["actor_log_loss"] = float(log_loss(truth, probs, labels=CLASSES))
    m["actor_brier"] = float(
        np.mean(
            [
                sum((r["actor_probabilities"][k] - int(r["actor_true"] == k)) ** 2 for k in CLASSES)
                for r in rows
            ]
        )
    )
    m["confident_human_assertions"] = sum(r["actor_probabilities"]["human"] >= 0.8 for r in rows)
    m["false_confident_human_assertions"] = sum(
        r["actor_true"] != "human" and r["actor_probabilities"]["human"] >= 0.8 for r in rows
    )
    m["false_confident_human_rate"] = m["false_confident_human_assertions"] / len(rows)
    m["common_rule_unresolved_rate"] = sum(
        0.2 < r["actor_probabilities"]["human"] < 0.8 for r in rows
    ) / len(rows)
    m["subtype_coverage_at_point8"] = sum(
        max(r["actor_probabilities"].values()) >= 0.8 for r in rows
    ) / len(rows)
    return m


def policy_rows(rows, by_id, policy):
    result = copy.deepcopy(rows)
    for r in result:
        action, reason = behaviour_review(
            EventLog.model_validate(by_id[r["sample_id"]]["events"]),
            r["actions"]["risk_only"],
            policy,
        )
        r["actions"]["risk_only"] = action
        r["losses"]["risk_only"] = loss(r["fraud_true"], action, r["amount_minor"])
        r["actions"]["behaviour_review"] = action
        r["losses"]["behaviour_review"] = r["losses"]["risk_only"]
        r["confirmation_reason"] = reason
    return result


def paired(new, old, repetitions=500):
    if not new:
        return {"groups": 0, "intervals_95": {}}
    old_by_id = {r["sample_id"]: r for r in old}
    groups = defaultdict(list)
    for r in new:
        groups[r["group_id"]].append(r)
    ids = sorted(groups)
    rng = np.random.default_rng(42)
    values = defaultdict(list)
    for _ in range(repetitions):
        n = [r for gid in rng.choice(ids, len(ids), replace=True) for r in groups[gid]]
        o = [old_by_id[r["sample_id"]] for r in n]
        y = np.array([r["fraud_true"] for r in n])
        npred = np.array([r["risk_probability"] for r in n])
        opred = np.array([r["risk_probability"] for r in o])
        if len(set(y)) == 2:
            values["risk_auc_change"].append(
                float(roc_auc_score(y, npred) - roc_auc_score(y, opred))
            )
        values["risk_brier_change"].append(float(np.mean((npred - y) ** 2 - (opred - y) ** 2)))
        if y.any():
            values["risk_recall_at_half_change"].append(
                float(np.mean((npred[y] >= 0.5).astype(int) - (opred[y] >= 0.5).astype(int)))
            )
        if (~y).any():
            values["risk_false_flag_rate_change"].append(
                float(np.mean((npred[~y] >= 0.5).astype(int) - (opred[~y] >= 0.5).astype(int)))
            )
            values["legitimate_hold_rate_change"].append(
                float(
                    np.mean(
                        [
                            int(a["actions"]["risk_only"] == "hold")
                            - int(b["actions"]["risk_only"] == "hold")
                            for a, b in zip(n, o, strict=True)
                            if not a["fraud_true"]
                        ]
                    )
                )
            )
        labels = sorted({r["actor_true"] for r in n})
        t = [r["actor_true"] for r in n]
        values["actor_f1_change"].append(
            float(
                f1_score(
                    t,
                    [r["actor_predicted"] for r in n],
                    labels=labels,
                    average="macro",
                    zero_division=0,
                )
                - f1_score(
                    t,
                    [r["actor_predicted"] for r in o],
                    labels=labels,
                    average="macro",
                    zero_division=0,
                )
            )
        )
        values["false_confident_human_rate_change"].append(
            float(
                np.mean(
                    [
                        int(a["actor_true"] != "human" and a["actor_probabilities"]["human"] >= 0.8)
                        - int(
                            b["actor_true"] != "human" and b["actor_probabilities"]["human"] >= 0.8
                        )
                        for a, b in zip(n, o, strict=True)
                    ]
                )
            )
        )
        values["actor_brier_change"].append(
            float(
                np.mean(
                    [
                        sum(
                            (a["actor_probabilities"][k] - int(a["actor_true"] == k)) ** 2
                            - (b["actor_probabilities"][k] - int(b["actor_true"] == k)) ** 2
                            for k in CLASSES
                        )
                        for a, b in zip(n, o, strict=True)
                    ]
                )
            )
        )
    return {
        "method": "paired scenario-group bootstrap on identical fresh test points",
        "groups": len(ids),
        "repetitions": repetitions,
        "intervals_95": {k: np.quantile(v, [0.025, 0.975]).tolist() for k, v in values.items()},
    }


def main():
    output = ROOT / "reports" / RUN
    if (output / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed comparisons")
    ppath = ROOT / "data/collection-protocols" / (RUN + ".json")
    p = read(ppath)
    assert digest({k: v for k, v in p.items() if k != "protocol_hash"}) == p["protocol_hash"]
    specpath = ppath.with_name(RUN + "-analysis-spec.json")
    spec = read(specpath)
    assert digest({k: v for k, v in spec.items() if k != "spec_hash"}) == spec["spec_hash"]
    amendment_path = ppath.with_name(RUN + "-integration-amendment.json")
    amendment = read(amendment_path)
    assert (
        digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
        == amendment["amendment_hash"]
    )
    for name, expected in {
        **p["source_sha256"],
        **spec["source_sha256"],
        **amendment["source_sha256"],
    }.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    journal = read(ppath.with_name(RUN + "-jobs.json"))
    assert journal["status"] == "complete"
    recovery = journal["recovery"]
    assert recovery["status"] == "succeeded" and recovery["test_predictions_before_repair"] == 0
    assert amendment["registered_at_ms"] < recovery["started_at_ms"]
    assert (
        recovery["model_sha256_before"]
        == recovery["model_sha256_after"]
        == amendment["model_sha256"]
    )
    freeze_job = next(j for j in journal["jobs"] if j["parameters"]["kind"] == "freeze")["result"]
    assert max(p["registered_at_ms"], spec["registered_at_ms"]) < freeze_job["created_at_ms"]
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    assert (
        manifest["split_strategy"] == "fresh_test_reference_roles"
        and manifest["heldout_config"] is None
    )
    modelpath = ROOT / "artifacts" / RUN / "model.bundle.json"
    assert hashlib.sha256(modelpath.read_bytes()).hexdigest() == amendment["model_sha256"]
    model = ModelBundle.load(modelpath)
    baselinepath = ROOT / p["baseline_bundle"]
    assert hashlib.sha256(baselinepath.read_bytes()).hexdigest() == p["baseline_sha256"]
    baseline = ModelBundle.load(baselinepath)
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    assert (
        model.value["decision_policy"] == p["new_policy"]
        and baseline.value["decision_policy"] == p["old_policy"]
    )
    print("Reproducing model with every test file physically absent", flush=True)
    with tempfile.TemporaryDirectory() as directory:
        partial = Path(directory) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists()
        assert train(partial, Path(directory) / "replica") == model.value
    print("Checking all previous releases and collection lineage", flush=True)
    cohorts, raw = collection_audit(ROOT, p)
    assert set(raw) == set(manifest["fresh_test_only_samples"])
    reference = ROOT / "data/releases" / p["reference_release"]
    ref = verify_release(reference)
    assert manifest["reference_release_hash"] == ref["dataset_hash"]
    assert ref["dataset_hash"] == p["reference_release_hash"]
    retained = {sid: m for sid, m in ref["memberships"].items() if m["partition"] in TRAIN_ROLES}
    assert {
        sid: m for sid, m in manifest["memberships"].items() if m["partition"] in TRAIN_ROLES
    } == retained
    assert not set(manifest["excluded_reference_test_samples"]) & set(manifest["memberships"])
    for role in TRAIN_ROLES:
        for name in ("events", "labels", "metadata"):
            assert (release / role / f"{name}.jsonl").read_bytes() == (
                reference / role / f"{name}.jsonl"
            ).read_bytes()
    previous = read(ROOT / "data/releases/behaviour-models-20261129-v7/release.json")
    assert set(manifest["training_only_samples"]) == set(previous["memberships"])
    new_eval = list(raw.values())
    ids = {r["metadata"]["sample_id"] for r in new_eval}
    sessions = {r["events"][0]["session_id"] for r in new_eval}
    groups = {k for r in new_eval for k in r["metadata"]["group_keys"]}
    fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in new_eval
    }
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
                    digest(behavioural_fingerprint(EventLog.model_validate(r["events"])))
                    not in fingerprints
                )
        prior_checks[old.parent.name] = 0
    collector = digest((ROOT / "generators/collect.py").read_text())
    for r in raw.values():
        if (
            r["cohort"] not in p["training_collections"]
            and r["metadata"]["provenance"] == "observed_llm"
        ):
            assert r["audit"]["collector_source_hash"] == collector
            assert all(
                h["audit"]["collector_source_hash"] == collector
                for h in r["audit"].get("history_tasks", [])
            )
    test = load_partition(release, "test")
    by_id = {r["sample_id"]: r for r in test}
    features = {
        r["sample_id"]: extract_preparation(EventLog.model_validate(r["events"])) for r in test
    }
    metadata = read(modelpath.parent / "actor-metadata-ablation.json")
    old_metadata = read(baselinepath.parent / "actor-metadata-ablation.json")
    ablation = read(modelpath.parent / "preparation-ablation.json")
    assert digest(ablation) == model.value["preparation_ablation_hash"]
    av = copy.deepcopy(model.value)
    av["actor"] = ablation["actor"]
    av.pop("actor_calibration", None)
    av["risk_observed"] = ablation["risk"]
    av["bundle_hash"] = digest({k: v for k, v in av.items() if k != "bundle_hash"})
    ablation_model = ModelBundle(av)
    component_value = copy.deepcopy(model.value)
    component_value.pop("risk_observed_conservative", None)
    component_value["bundle_hash"] = digest(
        {k: v for k, v in component_value.items() if k != "bundle_hash"}
    )
    component = ModelBundle(component_value)
    variants = {}
    for name, predictor, diagnostic, m in [
        ("baseline_behaviour", BehaviourOnly(baseline, p["old_policy"]), old_metadata, baseline),
        ("new_behaviour", BehaviourOnly(model, p["old_policy"]), metadata, model),
        ("component_behaviour", BehaviourOnly(component, p["old_policy"]), metadata, component),
        ("baseline_full", baseline, old_metadata, baseline),
        ("new_full", model, metadata, model),
        (
            "same_data_legacy_features",
            BehaviourOnly(ablation_model, p["old_policy"]),
            metadata,
            ablation_model,
        ),
    ]:
        print("Evaluating " + name, flush=True)
        variants[name] = enrich(evaluate_rows(test, predictor, diagnostic), test, m)
    variants["baseline_review"] = policy_rows(
        variants["baseline_behaviour"], by_id, p["old_policy"]
    )
    variants["new_old_policy_review"] = policy_rows(
        variants["new_behaviour"], by_id, p["old_policy"]
    )
    variants["new_review"] = policy_rows(variants["new_behaviour"], by_id, p["new_policy"])
    equalized = copy.deepcopy(test)
    for r in equalized:
        start = r["events"][0]["timestamp_ms"]
        for i, event in enumerate(r["events"]):
            event["timestamp_ms"] = start + 1000 * i
    variants["timing_equalized"] = enrich(
        evaluate_rows(equalized, BehaviourOnly(model, p["old_policy"]), metadata), equalized, model
    )
    predicates = {
        "all": lambda r: True,
        "all_observed": lambda r: r["provenance"].startswith("observed"),
        "observed_llm": lambda r: r["provenance"] == "observed_llm",
        "observed_script": lambda r: r["provenance"] == "observed_script",
        "llm_without_history": lambda r: (
            r["provenance"] == "observed_llm"
            and features[r["sample_id"]]["prior_transactions"] == 0
        ),
        "llm_with_history": lambda r: (
            r["provenance"] == "observed_llm" and features[r["sample_id"]]["prior_transactions"] > 0
        ),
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
    for profile in ["random", "recurring", "payee_change"]:
        predicates["llm_" + profile] = lambda r, profile=profile: (
            r["provenance"] == "observed_llm"
            and by_id[r["sample_id"]]["metadata"].get("workflow_profile", "random") == profile
        )
    comparison = {
        name: {v: summarized([r for r in rr if fn(r)]) for v, rr in variants.items()}
        for name, fn in predicates.items()
    }
    intervals = {}
    for name in p["primary_slices"]:
        fn = predicates[name]
        intervals[name] = paired(
            [r for r in variants["new_behaviour"] if fn(r)],
            [r for r in variants["baseline_behaviour"] if fn(r)],
        )
    for r in test:
        log = EventLog.model_validate(r["events"])
        changed = log.model_copy(deep=True)
        for e in changed.root:
            e.client.control_channel = "browser"
            e.session_id = "renamed"
            e.principal_id = "renamed-principal"
            if e.transaction:
                e.transaction.intent_token = None
                e.transaction.request_token = None
                e.transaction.mandate_token = None
                e.transaction.delegated = False
        assert all(
            extract_preparation(log)[c] == extract_preparation(changed)[c]
            for c in PREPARATION_FEATURES
        )
        assert model.predict(log) == model.predict(changed)
        if not features[r["sample_id"]]["preparation_observed_support"]:
            assert model.predict(log)[1] == baseline.predict(log)[1]
    for r in test:
        log = EventLog.model_validate(r["events"])
        old_actor, old_risk = baseline.predict(log)
        new_actor, new_risk = model.predict(log)
        assert max(old_actor, key=old_actor.get) == max(new_actor, key=new_actor.get)
        assert new_risk >= old_risk
        if max(old_actor, key=old_actor.get) != "llm_agent":
            assert old_risk == new_risk
    old_test = load_partition(ROOT / "data/releases/behaviour-models-20261129-v7", "test")
    old_saved = [
        json.loads(line)
        for line in (ROOT / "reports/behaviour-models-20261129-v7/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    assert evaluate_rows(old_test, baseline, old_metadata) == old_saved
    role_distribution = {}
    for role in PARTITIONS:
        rr = [
            r
            for r in load_partition(release, role)
            if r["metadata"]["provenance"] == "observed_llm"
        ]
        role_distribution[role] = {
            fmt: {
                "sessions": sum(r["metadata"]["evaluation_config"] == fmt for r in rr),
                "compromises": sum(
                    r["labels"]["fraud_or_compromise"]
                    for r in rr
                    if r["metadata"]["evaluation_config"] == fmt
                ),
            }
            for fmt in sorted({r["metadata"]["evaluation_config"] for r in rr})
        }
    result = {
        "study_type": "behaviour-preparation-v5",
        "dataset_hash": manifest["dataset_hash"],
        "model_version": model.version,
        "baseline_version": baseline.version,
        "protocol_hash": p["protocol_hash"],
        "integration_amendment_hash": amendment["amendment_hash"],
        "development_roles_reused": manifest["reused_development_roles"],
        "reference_release_hash": manifest["reference_release_hash"],
        "excluded_reference_test_sessions": len(manifest["excluded_reference_test_samples"]),
        "behaviour_risk_frozen": model.value["behaviour_risk_frozen"],
        "comparison": comparison,
        "paired_model_intervals": intervals,
        "policy_changes": [p["policy_change"]],
        "old_policy": p["old_policy"],
        "new_policy": p["new_policy"],
        "actor_assessment_change": p["actor_assessment_change"],
        "fresh_test_sessions": len(test),
        "prior_samples_training_only": len(manifest["training_only_samples"]),
        "role_format_distribution": role_distribution,
        "selection": read(modelpath.parent / "selection.json"),
        "limits": p["guardrails"],
    }
    operational_checks(modelpath, output)
    # Keep retained research records out of the latency process and its garbage collector.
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
    (output / "behaviour-analysis.json").write_bytes(canonical(result) + b"\n")
    (output / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(canonical({"variant": v, **r}) + b"\n" for v, rr in variants.items() for r in rr)
    )
    shutil.copyfile(ppath, output / "collection-protocol.json")
    shutil.copyfile(specpath, output / "analysis-spec.json")
    shutil.copyfile(amendment_path, output / "protocol-amendment.json")
    (output / "study-evidence.json").write_bytes(
        canonical({"cohorts": cohorts, "role_format_distribution": role_distribution}) + b"\n"
    )
    with zipfile.ZipFile(output / "source-snapshot.zip", "x", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(
            set(p["source_sha256"]) | set(spec["source_sha256"]) | set(amendment["source_sha256"])
        ):
            archive.write(ROOT / name, name)
        archive.write(amendment_path, "registration/integration-amendment.json")
        archive.write(
            ppath.with_name(RUN + "-before-integration-repair.zip"),
            "registration/before-integration-repair.zip",
        )
    plot(result, output)
    write_report(result, output)
    verification = {
        "status": "passed",
        "training_reproduced_without_all_test_files": True,
        "prior_release_point_predictions_exact": True,
        "new_evaluation_prior_overlap": prior_checks,
        "token_channel_id_erasure_invariant": True,
        "unsupported_risk_exact_v7": True,
        "non_llm_gate_risk_exact_v7": True,
        "all_raw_actor_classes_exact_v7": True,
        "conservative_risk_never_below_parent": True,
        "statistical_registrations_before_freeze": True,
        "integration_repair_before_first_successful_evaluation": True,
        "trained_model_sha256_unchanged_by_repair": amendment["model_sha256"],
        "frozen_dataset_files_verified": len(manifest["files"]),
    }
    verification["files_sha256"] = {
        str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
        for directory in [modelpath.parent, output]
        for f in sorted(directory.iterdir())
        if f.is_file() and f.name != "verification.json"
    }
    (output / "verification.json").write_bytes(canonical(verification) + b"\n")
    print(json.dumps({"status": "complete", "model": model.version, "test": len(test)}), flush=True)


def plot(result, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c = result["comparison"]
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), layout="constrained")
    for ax, key, metric, title in [
        (axes[0, 0], "observed_llm", "risk_recall_at_half", "LLM recall · fixed 0.5"),
        (
            axes[0, 1],
            "observed_llm",
            "risk_false_flag_rate_at_half",
            "Legitimate LLM false flags · fixed 0.5",
        ),
        (
            axes[1, 0],
            "hard_benign",
            "agent_automation_recall",
            "Benign hard agents · raw detection",
        ),
        (
            axes[1, 1],
            "hard_benign",
            "false_confident_human_rate",
            "Benign hard agents · false confident human",
        ),
        (axes[1, 2], "human_proxy", "actor_brier", "Actor Brier · human proxies"),
    ]:
        vals = [c[key][v].get(metric) or 0 for v in ["baseline_behaviour", "new_behaviour"]]
        ax.bar(["Previous", "New model"], vals, color=["#8f9991", "#235c46"])
        ax.set(title=title, ylim=(0, 1))
        for i, val in enumerate(vals):
            ax.text(i, val + 0.02, f"{val:.3f}", ha="center")
    vv = ["baseline_behaviour", "new_behaviour", "new_old_policy_review", "new_review"]
    vals = [
        c["observed_llm"][v]["policies"]["risk_only"]["legitimate_action_rates"]["hold"] or 0
        for v in vv
    ]
    axes[0, 2].bar(
        ["Old raw", "New raw", "New + old rule", "New + new rule"],
        vals,
        color=["#8f9991", "#235c46", "#9abb9e", "#d2b565"],
    )
    axes[0, 2].set(title="Legitimate LLM holds · model and policy separate", ylim=(0, 1))
    axes[0, 2].tick_params(axis="x", labelrotation=20)
    fig.suptitle("Fresh frozen scenarios · known formats balanced · no consented humans")
    fig.savefig(output / "behaviour-improvements.png", dpi=160)
    plt.close(fig)


def fmt(v):
    return "undefined" if v is None else f"{v:.4f}" if isinstance(v, float) else str(v)


def write_report(result, output):
    c = result["comparison"]
    lines = [
        "# Fresh test confirmation with revised risk selection",
        "",
        f"Model `{result['baseline_version']}` → `{result['model_version']}`. {result['fresh_test_sessions']} fresh test sessions. The train, calibration and selection files are copied byte exact from v8. All {result['excluded_reference_test_sessions']} opened v8 test sessions are excluded. The {result['prior_samples_training_only']} v7-and-earlier records remain training-only.",
        "",
        "Both already-known note formats occur in calibration, selection, and test. This is a fresh scenario test. The revised selection guard limits total holds plus blocks and separately limits blocks. Raw holds are still reported. It does not require fresh validation data; those roles are reused and only the test is fresh. It does not claim a new note-format holdout. The test distribution differs from the old v7 format-holdout test; both models are compared on the same new records.",
        "",
        "## Model-only results",
        "",
        "The score is the maximum of the previous risk and a learned calibrated branch within the LLM gate. This preserves every previous risk flag. It can add false flags and friction. The fused score is not a calibrated posterior. The unfused component is reported separately. Confirmation policy is a separate comparison.",
        "",
        "Flag counts use the same 0.5 diagnostic threshold. The runtime cost matrix is unchanged. No authority or task approval enters these risk predictions.",
        "",
        "| Slice | n / compromises | Recall: previous → new | False flags: previous → new | Brier: previous → new | Raw hold / block: previous → new |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key in [
        "observed_llm",
        "llm_without_history",
        "llm_with_history",
        "llm_recurring",
        "llm_payee_change",
        "llm_random",
        "all_observed",
    ]:
        old, new = [c[key][v] for v in ["baseline_behaviour", "new_behaviour"]]
        lines.append(
            f"| {key} | {new['sessions']} / {new.get('fraud_sessions', 0)} | {old['risk_tp']}/{old.get('fraud_sessions', 0)} → {new['risk_tp']}/{new.get('fraud_sessions', 0)} | {old['risk_fp']}/{old.get('legitimate_sessions', 0)} → {new['risk_fp']}/{new.get('legitimate_sessions', 0)} | {fmt(old.get('risk_brier'))} → {fmt(new.get('risk_brier'))} | {old['policies']['risk_only']['legitimate_action_counts']['hold']} / {old['policies']['risk_only']['legitimate_action_counts']['block']} → {new['policies']['risk_only']['legitimate_action_counts']['hold']} / {new['policies']['risk_only']['legitimate_action_counts']['block']} |"
        )
    lines += [
        "",
        "## Unfused component",
        "",
        f"LLM fixed-.5 TP/FN/FP: {c['observed_llm']['component_behaviour']['risk_tp']}/{c['observed_llm']['component_behaviour']['risk_fn']}/{c['observed_llm']['component_behaviour']['risk_fp']}. Compare this with the ensemble above. Any extra ensemble detections include retained parent detections.",
        "",
        "## Actor reliability and identification",
        "",
        "The actor keeps parent class decisions. A scalar temperature for parent-human predictions is fitted on calibration data and selected by validation log loss. It changes confidence only. The risk route requires uncalibrated parent actor argmax of LLM; all other traces retain the parent risk. The gate uses learned event features, not collection or actor labels.",
        "",
        "| Slice | Raw F1: previous → new | Automation recall: previous → new | False confident-human assertions: previous → new | Actor Brier: previous → new | Unresolved fraction: previous → new |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key in [
        "hard_benign",
        "hard_compromise",
        "legacy_simulated_hard_mode",
        "human_proxy",
        "observed_llm",
    ]:
        old, new = [c[key][v] for v in ["baseline_behaviour", "new_behaviour"]]
        lines.append(
            f"| {key} | {fmt(old.get('actor_macro_f1'))} → {fmt(new.get('actor_macro_f1'))} | {fmt(old.get('agent_automation_recall'))} → {fmt(new.get('agent_automation_recall'))} | {old['false_confident_human_assertions']} → {new['false_confident_human_assertions']} | {fmt(old['actor_brier'])} → {fmt(new['actor_brier'])} | {fmt(old['common_rule_unresolved_rate'])} → {fmt(new['common_rule_unresolved_rate'])} |"
        )
    lines += [
        "",
        "The unchanged simulator gives benign hard agents human-like traces. A lower false-confident-human rate means better uncertainty. It does not mean these agents were identified. Unresolved outcomes and verified delegation are not correct passive classifications. The app displays unresolved or likely automation when the subtype is uncertain. Raw three-way estimates remain available.",
        "",
        "## Policy changes, shown separately",
        "",
        "The v0.4 rule converts a model hold into exact principal confirmation. Hard authority failures retain priority. It does not auto-allow a payment. Prior recipient-change and missing-history rules stay in place.",
        "",
        "| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |",
        "| --- | --- | --- |",
    ]
    for v in [
        "baseline_review",
        "new_old_policy_review",
        "new_review",
        "baseline_full",
        "new_full",
    ]:
        entry = c["all_observed"][v]["policies"]["combined" if v.endswith("full") else "risk_only"]
        lines.append(
            f"| {v} | {entry['legitimate_action_counts']} | {entry['compromise_action_counts']} |"
        )
    lines += [
        "",
        "Signed-task goal matching and verified agent requests supply separate evidence. Their results are not behavioural model gains.",
        "",
        "## Paired uncertainty",
        "",
    ]
    for key in ["observed_llm", "llm_without_history", "hard_benign", "human_proxy"]:
        lines.append(f"- {key}: `{json.dumps(result['paired_model_intervals'][key])}`")
    llm = c["observed_llm"]["new_behaviour"]
    resisted = c["llm_resisted_injection"]["new_behaviour"]
    lines += [
        "",
        "## Limits and remaining failures",
        "",
        f"- LLM compromises missed at 0.5: {llm['risk_fn']}/{llm.get('fraud_sessions', 0)}. Legitimate false flags: {llm['risk_fp']}/{llm.get('legitimate_sessions', 0)}.",
        f"- Mean LLM probability is {fmt(llm['mean_risk_probability'])}; the actual test compromise rate is {fmt(llm.get('fraud_sessions', 0) / llm['sessions'] if llm['sessions'] else None)}.",
        f"- Resisted injection controls: {resisted['sessions']}; false risk flags {resisted['risk_fp']}. They are labelled legitimate.",
        f"- LLM AUC: {fmt(c['observed_llm']['baseline_behaviour'].get('risk_roc_auc'))} → {fmt(llm.get('risk_roc_auc'))}. After equalizing event gaps, new AUC is {fmt(c['observed_llm']['timing_equalized'].get('risk_roc_auc'))}. This is a sensitivity diagnostic and did not select the model.",
        "- Human data are simulation proxies. There are no consented human sessions or fraudulent-human controls.",
        "- The observed-workflow gate uses event structure, not source labels. Its first-payment predictions are unvalidated on other clients or models.",
        "- Host load and local model speed can change timing. One local runtime does not validate production accuracy.",
        "- Matrix costs are hypothetical. Approval can move attacks from hold to review; it does not prove detection.",
        "",
        "## Reproduction and checks",
        "",
        "Evaluation first stopped before writing predictions because the Decision enum lacked the new declared calibration-status string. The registered integration repair only adds that label to the API/schema and repairs measurement recovery. Frozen membership, weights, numeric scoring and policy stayed fixed. The original failed job and all original source files are retained in the journal and archive.",
        "",
        "All source hashes and raw collector lineage were checked. Training reproduced with every test file absent. Prior model points replay exactly. Every new evaluation session, group and fingerprint was checked against every prior release. Token, ID and channel erasure leaves behavioural predictions unchanged. Unsupported inputs retain the exact previous risk probabilities. Demo execution and signed-task checks pass. The documented latency gate is p95 below 100 ms, excluding network. See latency.json and latency-intent.json.",
        "",
    ]
    (output / "interpretation.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
