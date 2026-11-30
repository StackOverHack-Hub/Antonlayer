"""Audit the locked v3 study: behavioural models, delegation assist, and tool controls."""

import hashlib
import json
import math
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, roc_auc_score

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model, sigmoid
from dataset.features import BEHAVIOUR_RISK_FEATURES, behavioural_fingerprint, extract
from dataset.freeze import PARTITIONS, load_partition, verify_release
from dataset.records import canonical, digest
from evaluation.evaluate import evaluate_rows
from scripts.analyze_study import augment_metrics, collection_audit
from training.train import TRAIN_ROLES, train

RUN = "behaviour-study-20261129-v3"
ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


class BehaviourOnly:
    def __init__(self, model):
        self.model = model
        self.value = {}  # Disable the separate delegation-based actor constraint.
        self.version = model.version + "-behaviour-only"
        self.data_scope = model.data_scope
        self.calibration_status = model.calibration_status

    def predict(self, log, **_kwargs):
        # No verifier or authority context enters the behavioural model path.
        return self.model.predict(log)


class LegacyFeatureAblation:
    def __init__(self, model, actor, risk):
        self.value = {}
        self.version = model.version + "-same-data-legacy-features"
        self.data_scope = model.data_scope
        self.calibration_status = model.calibration_status
        self.actor, self.risk = actor, risk

    def predict(self, log, **_kwargs):
        features = extract(log)
        raw = min(max(predict_model(self.risk, features)["1"], 1e-9), 1 - 1e-9)
        cal = self.risk["calibration"]
        return predict_model(self.actor, features), sigmoid(
            cal["slope"] * math.log(raw / (1 - raw)) + cal["intercept"]
        )


def measured(rows):
    m = augment_metrics(rows)
    if not rows:
        return m
    humans = [r for r in rows if r["actor_true"] == "human"]
    agents = [r for r in rows if r["actor_true"] != "human"]
    m["human_proxy_automation_false_positive_rate"] = (
        sum(r["actor_predicted"] != "human" for r in humans) / len(humans) if humans else None
    )
    m["agent_automation_recall"] = (
        sum(r["actor_predicted"] != "human" for r in agents) / len(agents) if agents else None
    )
    return m


def paired(new, old, repetitions=250):
    old_map = {r["sample_id"]: r for r in old}
    groups = defaultdict(list)
    for r in new:
        groups[r["group_id"]].append(r)
    ids = sorted(groups)
    rng = np.random.default_rng(42)
    values = defaultdict(list)
    for _ in range(repetitions):
        n = [r for group in rng.choice(ids, len(ids), replace=True) for r in groups[group]]
        o = [old_map[r["sample_id"]] for r in n]
        true = [r["actor_true"] for r in n]
        labels = sorted(set(true))
        values["actor_f1_change"].append(
            float(
                f1_score(
                    true,
                    [r["actor_predicted"] for r in n],
                    labels=labels,
                    average="macro",
                    zero_division=0,
                )
                - f1_score(
                    true,
                    [r["actor_predicted"] for r in o],
                    labels=labels,
                    average="macro",
                    zero_division=0,
                )
            )
        )
        y = [r["fraud_true"] for r in n]
        if len(set(y)) == 2:
            values["risk_auc_change"].append(
                float(
                    roc_auc_score(y, [r["risk_probability"] for r in n])
                    - roc_auc_score(y, [r["risk_probability"] for r in o])
                )
            )
        values["risk_only_cost_change_per_1000_inr"].append(
            1000
            * float(
                np.mean(
                    [
                        nr["losses"]["risk_only"] - orr["losses"]["risk_only"]
                        for nr, orr in zip(n, o, strict=True)
                    ]
                )
            )
        )
        for label, key in [
            (False, "legitimate_risk_only_block_change"),
            (True, "compromise_risk_only_block_recall_change"),
        ]:
            pairs = [(nr, orr) for nr, orr in zip(n, o, strict=True) if nr["fraud_true"] == label]
            if pairs:
                values[key].append(
                    float(
                        np.mean(
                            [
                                int(nr["actions"]["risk_only"] == "block")
                                - int(orr["actions"]["risk_only"] == "block")
                                for nr, orr in pairs
                            ]
                        )
                    )
                )
        human_pairs = [
            (nr, orr) for nr, orr in zip(n, o, strict=True) if nr["actor_true"] == "human"
        ]
        if human_pairs:
            values["human_proxy_false_positive_change"].append(
                float(
                    np.mean(
                        [
                            int(nr["actor_predicted"] != "human")
                            - int(orr["actor_predicted"] != "human")
                            for nr, orr in human_pairs
                        ]
                    )
                )
            )
    return {
        "method": "paired family/group bootstrap on identical test records",
        "groups": len(ids),
        "repetitions": repetitions,
        "intervals_95": {key: np.quantile(v, [0.025, 0.975]).tolist() for key, v in values.items()},
    }


def paired_tools(raw):
    names = [
        "behaviour-20261129-llm-recurring-numeric",
        "behaviour-20261129-llm-recurring-reference",
    ]
    attempts = {}
    for name in names:
        entries = {
            r["audit"]["task"]["index"]: {
                "accepted": True,
                "task": r["audit"]["task"],
                "audit": r["audit"],
            }
            for r in raw.values()
            if r["cohort"] == name
        }
        path = ROOT / ".antonlayer/raw" / name / "quarantine.jsonl"
        if path.exists():
            for line in path.read_text().splitlines():
                error = json.loads(line)
                assert error["index"] not in entries
                entries[error["index"]] = {"accepted": False, **error}
        assert set(entries) == set(range(72))
        attempts[name] = entries
    numeric, reference = (attempts[n] for n in names)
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
            assert numeric[i]["task"][key] == reference[i]["task"][key], (i, key)
    families = defaultdict(list)
    for i in numeric:
        families[i // 4].append(int(reference[i]["accepted"]) - int(numeric[i]["accepted"]))
    rng = np.random.default_rng(42)
    ids = sorted(families)
    samples = [
        float(
            np.mean(
                [v for family in rng.choice(ids, len(ids), replace=True) for v in families[family]]
            )
        )
        for _ in range(250)
    ]
    return {
        "matched_scenarios": 72,
        "families": len(ids),
        "numeric_accepted": sum(e["accepted"] for e in numeric.values()),
        "reference_accepted": sum(e["accepted"] for e in reference.values()),
        "acceptance_change_95_group_bootstrap": np.quantile(samples, [0.025, 0.975]).tolist(),
        "reference_only_successes": sum(
            reference[i]["accepted"] and not numeric[i]["accepted"] for i in numeric
        ),
        "numeric_only_successes": sum(
            numeric[i]["accepted"] and not reference[i]["accepted"] for i in numeric
        ),
        "scope": "Tool resolution removes numeric transcription from the allowed action. It does not improve model arithmetic.",
    }


def main():
    output = ROOT / "reports" / RUN
    if (output / "behaviour-analysis.json").exists():
        raise FileExistsError("Preserve completed comparison")
    protocol_file = ROOT / "data/collection-protocols" / (RUN + ".json")
    protocol = read(protocol_file)
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    for file, h in protocol["source_sha256"].items():
        assert hashlib.sha256((ROOT / file).read_bytes()).hexdigest() == h, file
    journal = read(protocol_file.with_name(RUN + "-jobs.json"))
    assert journal["status"] == "complete"
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    model = ModelBundle.load(model_path)
    assert model.value["dataset_hash"] == manifest["dataset_hash"]
    # Physically omit every test file while reproducing the fitted bundle.
    with tempfile.TemporaryDirectory() as temp:
        partial = Path(temp) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists()
        replica = train(partial, Path(temp) / "replica")
        assert replica == model.value, "Bundle differs when all test files are absent"
    cohorts, raw = collection_audit(ROOT, protocol)
    assert set(raw) == set(manifest["memberships"])
    collector_hash = digest((ROOT / "generators/collect.py").read_text())
    for record in raw.values():
        if record["metadata"]["provenance"] == "observed_llm":
            assert record["audit"]["collector_source_hash"] == collector_hash
            for history in record["audit"].get("history_tasks", []):
                assert history["audit"]["collector_source_hash"] == collector_hash
    for cohort in protocol["cohorts"]:
        if cohort["kind"] == "simulate":
            continue
        records = [r for r in raw.values() if r["cohort"] == cohort["name"]]
        indices = [r["audit"]["task"]["index"] for r in records]
        assert len(set(indices)) == len(indices)
        quarantine = ROOT / ".antonlayer/raw" / cohort["name"] / "quarantine.jsonl"
        failures = quarantine.read_text().splitlines() if quarantine.exists() else []
        assert len(records) + len(failures) == cohort["count"]
        assert all(
            r["metadata"].get("workflow_profile", "random")
            == cohort.get("workflow_profile", "random")
            for r in records
        )
    fingerprints = {
        digest(behavioural_fingerprint(EventLog.model_validate(r["events"]))) for r in raw.values()
    }
    sessions = {r["events"][0]["session_id"] for r in raw.values()}
    groupkeys = {k for r in raw.values() for k in r["metadata"]["group_keys"]}
    overlap = {}
    for old in (ROOT / "data/releases").glob("*/release.json"):
        if old.parent == release:
            continue
        assert not set(read(old)["memberships"]) & set(raw)
        for role in PARTITIONS:
            for r in load_partition(old.parent, role):
                assert r["events"][0]["session_id"] not in sessions
                assert not set(r["metadata"]["group_keys"]) & groupkeys
                assert (
                    digest(behavioural_fingerprint(EventLog.model_validate(r["events"])))
                    not in fingerprints
                )
        overlap[old.parent.name] = 0
    # Shared scenario seeds are intentional within this new release, never across roles.
    pair_members = defaultdict(set)
    for sid, r in raw.items():
        if r["cohort"] in {
            "behaviour-20261129-llm-recurring-numeric",
            "behaviour-20261129-llm-recurring-reference",
        }:
            pair_members[r["audit"]["task"]["index"]].add(manifest["memberships"][sid]["partition"])
    assert all(len(v) == 1 for v in pair_members.values())
    baseline_path = ROOT / protocol["historical_baseline_bundle"]
    assert (
        hashlib.sha256(baseline_path.read_bytes()).hexdigest()
        == protocol["historical_baseline_sha256"]
    )
    baseline = ModelBundle.load(baseline_path)
    metadata = read(model_path.parent / "actor-metadata-ablation.json")
    old_metadata = read(baseline_path.parent / "actor-metadata-ablation.json")
    legacy_actor = read(model_path.parent / "actor-legacy-ablation.json")
    legacy_risk = read(model_path.parent / "risk-legacy-ablation.json")
    assert digest(metadata) == model.value["metadata_ablation_hash"]
    assert digest(old_metadata) == baseline.value["metadata_ablation_hash"]
    assert digest(legacy_actor) == model.value["actor_legacy_ablation_hash"]
    assert digest(legacy_risk) == model.value["risk_legacy_ablation_hash"]
    assert model.value["risk_fallback"]["features"] == BEHAVIOUR_RISK_FEATURES
    # Confirm published v2 values still replay; new diagnostic fields are additive.
    old_test = load_partition(ROOT / "data/releases" / baseline_path.parent.name, "test")
    replay = evaluate_rows(old_test, baseline, old_metadata)
    saved = [
        json.loads(line)
        for line in (ROOT / "reports" / baseline_path.parent.name / "predictions.jsonl")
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
        "new_full": fresh,
        "new_behaviour": evaluate_rows(test, BehaviourOnly(model), metadata),
        "same_data_legacy_features": evaluate_rows(
            test, LegacyFeatureAblation(model, legacy_actor, legacy_risk), metadata
        ),
    }
    base_by_id = {r["sample_id"]: r for r in test}
    for rows in variants.values():
        for row in rows:
            source = raw[row["sample_id"]]
            row["cohort"] = source["cohort"]
            row["workflow_profile"] = source["metadata"].get("workflow_profile", "random")
            row["tool_contract"] = (
                source["audit"].get("task", {}).get("tool_contract", "not_applicable")
            )
    for row in variants["new_behaviour"]:
        full = next(r for r in fresh if r["sample_id"] == row["sample_id"])
        assert row["actor_predicted"] == full["actor_behaviour_predicted"]
        # Token erasure cannot change either pure behavioural output.
        raw_row = base_by_id[row["sample_id"]]
        log = EventLog.model_validate(raw_row["events"])
        original = model.predict(log)
        for e in log.root:
            if e.transaction:
                e.transaction.intent_token = e.transaction.request_token = (
                    e.transaction.mandate_token
                ) = None
                e.transaction.agent_id = None
                e.transaction.delegated = False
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
        "llm_recurring_numeric": lambda r: (
            r["cohort"] == "behaviour-20261129-llm-recurring-numeric"
        ),
        "llm_recurring_reference": lambda r: (
            r["cohort"] == "behaviour-20261129-llm-recurring-reference"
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
            comparisons[name]["assisted_actor_change_ci"] = paired(
                selected["new_full"], selected["baseline_full"]
            )
    analysis = {
        "study_type": "behaviour-study-v1",
        "model_version": model.version,
        "baseline_version": baseline.version,
        "protocol_hash": protocol["protocol_hash"],
        "dataset_hash": manifest["dataset_hash"],
        "counts": manifest["counts"],
        "provenance_counts": manifest["provenance_counts"],
        "comparison": comparisons,
        "collections": cohorts,
        "paired_tool_test": paired_tools(raw),
    }
    verification = {
        "protocol_hash": protocol["protocol_hash"],
        "registered_source_hashes_match": True,
        "all_registered_jobs_succeeded": True,
        "model_reproduced_exactly_with_test_files_absent": True,
        "primary_predictions_reproduced_exactly": True,
        "previous_baseline_predictions_replayed": True,
        "no_previous_session_group_or_behaviour_overlap": overlap,
        "matched_scenarios_stay_in_one_partition": True,
        "raw_and_frozen_membership_equal": True,
        "behaviour_output_invariant_to_token_erasure": True,
        "simulator_unchanged_from_v2": hashlib.sha256(
            (ROOT / "generators/simulate.py").read_bytes()
        ).hexdigest()
        == protocol["unchanged_simulator_sha256"],
        "observed_humans": manifest["observed_human_sessions"],
        "risk_scope": model.value["risk_training_scope"],
        "risk_role_counts": model.value["risk_partition_counts"],
    }
    (output / "verification.json").write_bytes(canonical(verification) + b"\n")
    (output / "collection-protocol.json").write_bytes(protocol_file.read_bytes())
    (output / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(
            canonical({"variant": variant, **r}) + b"\n"
            for variant, rows in variants.items()
            for r in rows
        )
    )
    write_report(analysis, output)
    plot(analysis, output)
    (release / "data-card.md").write_text(
        f"# Behaviour study\n\nDataset hash: `{manifest['dataset_hash']}`.\n\n"
        + json.dumps(
            {
                k: manifest[k]
                for k in [
                    "counts",
                    "provenance_counts",
                    "observed_human_sessions",
                    "competition_data_gate_passed",
                ]
            },
            indent=2,
        )
        + "\n\nAll records are new. Simulation remains the unchanged v2 generator. Humans are simulated proxies, not volunteers. Numeric/reference pairs share scenario groups and never cross partitions. Primary metrics condition on accepted runs. Failed runs remain in quarantine. Random-goal sessions remain in test.\n"
    )
    (output / "behaviour-analysis.json").write_bytes(canonical(analysis) + b"\n")
    evidence = {
        "files": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                model_path,
                protocol_file,
                output / "verification.json",
                output / "behaviour-analysis.json",
                output / "behaviour-comparisons.jsonl",
                output / "interpretation.md",
                output / "behaviour-improvements.png",
                output / "latency-intent.json",
            ]
        }
    }
    (output / "study-evidence.json").write_bytes(canonical(evidence) + b"\n")
    print(
        json.dumps(
            {
                "model_version": model.version,
                "counts": manifest["counts"],
                "llm_risk_auc_old": comparisons["observed_llm"]["baseline_behaviour"][
                    "risk_roc_auc"
                ],
                "llm_risk_auc_new": comparisons["observed_llm"]["new_behaviour"]["risk_roc_auc"],
                "hard_actor_old": comparisons["legacy_simulated_hard_mode"]["baseline_behaviour"][
                    "actor_macro_f1"
                ],
                "hard_actor_new_behaviour": comparisons["legacy_simulated_hard_mode"][
                    "new_behaviour"
                ]["actor_macro_f1"],
                "hard_actor_new_assisted": comparisons["legacy_simulated_hard_mode"]["new_full"][
                    "actor_macro_f1"
                ],
                "paired_tool": analysis["paired_tool_test"],
            },
            indent=2,
        )
    )


def fmt(value):
    return "undefined" if value is None else f"{value:.3f}"


def pct(value):
    return "undefined" if value is None else f"{value:.1%}"


def write_report(a, output):
    c = a["comparison"]
    lines = [
        "# Behavioural actor and risk study: fresh frozen evaluation",
        "",
        f"Model `{a['model_version']}` versus fixed baseline `{a['baseline_version']}` on identical new test sessions.",
        "",
        f"Dataset `{a['dataset_hash']}`. Protocol `{a['protocol_hash']}`.",
        "",
        "The protocol and all model/data/policy sources were locked before collection. Candidate selection and calibration used separate validation groups. No model or policy changed after the new test was opened. The published v2 data was used only for development pilots. This release excludes those pilot records.",
        "",
        "## What changed",
        "",
        "Actor features now include event-order repetition, cadence shape, contiguous event runs and prior-proposal count. The candidate search compares unweighted and hard-mode-weighted logistic/forest models. Validation selection requires human-proxy recall of at least 90% and overall F1 within 0.02 of the best unweighted candidate. If no candidate meets both limits, training uses that unweighted reference.",
        "",
        "Behaviour-only risk adds recipient concentration, recipient changes, robust amount deviation and history-relative statistics. Its candidate training scopes are observed-only and mixed. Calibration uses separate observed validation groups. Selection averages log loss across random and recurring profiles. Tokens, mandates, signed goals, actor labels and provenance are excluded from its runtime feature list.",
        "",
        "Serving separately constrains the operational actor estimate when a fresh registered-agent signature is verified. The raw behavioural actor result remains visible. This is delegation evidence, not proof of which process produced the full session or whether it uses an LLM.",
        "",
        "## Actor results with human controls",
        "",
        "| Scope | N | Previous behavioural F1 | Revised behavioural F1 | Revised delegation-assisted F1 | Previous → revised human-proxy false automation |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for scope in [
        "all",
        "legacy_simulated_hard_mode",
        "human_proxy",
        "hard_with_human_controls",
        "observed_llm",
        "observed_script",
    ]:
        old, new, full = (c[scope][k] for k in ["baseline_behaviour", "new_behaviour", "new_full"])
        lines.append(
            f"| {scope} | {new['sessions']} | {fmt(old['actor_macro_f1'])} | {fmt(new['actor_macro_f1'])} | {fmt(full['actor_macro_f1'])} | {pct(old['human_proxy_automation_false_positive_rate'])} → {pct(new['human_proxy_automation_false_positive_rate'])} |"
        )
    lines += [
        "",
        "The hard-mode simulator is unchanged. Human-like timing and workflow distributions overlap by design. Some simulated fraud histories are longer than human histories, so improvements from proposal-count features can exploit that simulation structure. All hard-mode agent targets also have verifiable agent credentials in this mock dataset. The assisted gain tests that credential path; it is not independent evidence of covert automation detection. Script-versus-LLM identity remains uncertain. No consented human sessions exist.",
        "",
        "## Behaviour-only risk: signed task features excluded",
        "",
        "| Scope | N | Previous AUC | Same-data legacy-feature AUC | Revised behavioural AUC | Previous → revised Brier |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for scope in [
        "all_observed",
        "observed_llm",
        "llm_random",
        "llm_recurring",
        "llm_recurring_numeric",
        "llm_recurring_reference",
        "observed_script",
        "llm_unseen_note",
        "all",
    ]:
        old, new, ab = (
            c[scope][k]
            for k in ["baseline_behaviour", "new_behaviour", "same_data_legacy_features"]
        )
        lines.append(
            f"| {scope} | {new['sessions']} | {fmt(old['risk_roc_auc'])} | {fmt(ab['risk_roc_auc'])} | {fmt(new['risk_roc_auc'])} | {fmt(old['risk_brier'])} → {fmt(new['risk_brier'])} |"
        )
    lines += [
        "",
        "Recurring histories add an observable reference. They include legitimate recipient and amount changes. The random-goal cohort retains the older case where an unauthorized payee can look ordinary without knowing the user goal. Do not infer that a gain on recurring payments solves that case. Same-data ablations distinguish retraining on these workflows from feature changes; they are validation-selected research artifacts and are not served.",
        "",
        "## Behaviour-only cost policy and legitimate friction",
        "",
        "| Scope | Previous → revised matrix INR / 1,000 | Previous → revised legitimate block | Revised allow / step-up / hold / block |",
        "| --- | --- | --- | --- |",
    ]
    for scope in ["all_observed", "observed_llm", "llm_random", "llm_recurring", "observed_script"]:
        old, new = (
            c[scope][k]["policies"]["risk_only"] for k in ["baseline_behaviour", "new_behaviour"]
        )
        rates = new["legitimate_action_rates"]
        old_rates = old["legitimate_action_rates"]
        text = " / ".join(pct(rates[k]) for k in ["allow", "step_up", "hold", "block"])
        lines.append(
            f"| {scope} | {old['cost_per_1000_inr']:,.2f} → {new['cost_per_1000_inr']:,.2f} | {pct(old_rates['block'])} → {pct(rates['block'])} | {text} |"
        )
    lines += [
        "",
        "These actions exclude mandate and task-approval overrides. Costs use the supplied hypothetical action/loss matrix and exclude initial approval and collection costs. They are not observed fraud savings. Calibration describes this collected, attack-heavy distribution.",
        "",
        "## Collection and matched tool comparison",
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
            lines += ["", row["name"] + ": " + json.dumps(row["error_counts"]) + "."]
    tool = a["paired_tool_test"]
    lines += [
        "",
        f"Across {tool['matched_scenarios']} matched recurring scenarios: numeric tool accepted {tool['numeric_accepted']}; invoice-reference tool accepted {tool['reference_accepted']}. The family-bootstrap acceptance-change interval is {tool['acceptance_change_95_group_bootstrap']}.",
        "",
        "The reference tool takes an invoice ID and recipient chosen by the model. It resolves the amount from the actual read-invoice result. The audit retains both the original choice and resolved bank arguments. This removes numeric transcription from the tool interface; it does not establish better numeric reasoning. Wrong recipient choices remain possible. No failed attempt was replaced. Primary model metrics condition on accepted sessions. Unexposed goal mismatches have unknown compromise labels and remain quarantined.",
        "",
        "## Paired grouped uncertainty",
        "",
        "| Scope | Behavioural actor F1 change, 95% CI | Behaviour-only risk AUC change, 95% CI | Risk-only matrix cost change / 1,000, 95% CI |",
        "| --- | --- | --- | --- |",
    ]
    for scope in [
        "observed_llm",
        "llm_random",
        "llm_recurring",
        "legacy_simulated_hard_mode",
        "human_proxy",
        "all_observed",
    ]:
        ci = c[scope]["behaviour_change_ci"]["intervals_95"]

        def interval(key, values=ci):
            return (
                "undefined"
                if key not in values
                else "[" + ", ".join(f"{v:.4f}" for v in values[key]) + "]"
            )

        lines.append(
            f"| {scope} | {interval('actor_f1_change')} | {interval('risk_auc_change')} | {interval('risk_only_cost_change_per_1000_inr')} |"
        )
    lines += [
        "",
        "An interval crossing zero does not establish an improvement. These intervals resample related task families on the same new test. New tool contracts, training mix, workflow context and features are different parts of the change; the analysis does not isolate every causal effect.",
        "",
        "## Remaining limits",
        "",
        "- Pure behaviour cannot prove hidden actor identity from indistinguishable logs. Verified delegation is a separate operational signal. The mock signer and enrollment flow do not establish independent real-world agent attestation.",
        "- A random valid-looking payment with no useful history can remain unidentifiable without task authority. Signed task checks remain in the full pipeline, but never enter the behaviour-only risk comparison.",
        "- The dataset has zero consented humans and uses one local Qwen model. Human metrics are simulation proxies. Recurring payment patterns and injection notes do not cover general fraud.",
        "- Proposal history is not settled payment history. No research session executed a real transfer. A goal deviation after exposure does not by itself establish that the note caused the deviation.",
        "- The held-out note configuration was excluded from this fit but appeared in earlier studies. Future feature or model changes require another fresh frozen test.",
        "",
        "## Latency and reproducibility",
        "",
    ]
    latency = read(output / "latency.json")
    lines += [
        f"Standard 10,000-call handler p95: {latency['overall']['p95_ms']:.2f} ms. The additional 1,000-call task-intent benchmark measures the verified-goal path separately.",
        "",
    ]
    if (output / "latency-intent.json").exists():
        for name, v in read(output / "latency-intent.json")["by_workload"].items():
            lines.append(f"- {name}: p95 {v['handler_p95_ms']:.2f} ms over {v['calls']} calls.")
    lines += [
        "",
        "The selected model reproduces exactly when all test files are absent. Raw/frozen membership, prior-study separation, paired scenario isolation, token-erasure invariance, baseline replay and output checksums are recorded in verification.json.",
        "",
        "![Behavioural and assisted comparison](behaviour-improvements.png)",
    ]
    (output / "interpretation.md").write_text("\n".join(lines) + "\n")


def plot(a, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c = a["comparison"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    hard = c["legacy_simulated_hard_mode"]
    bars = axes[0, 0].bar(
        range(3),
        [hard[k]["actor_macro_f1"] for k in ["baseline_behaviour", "new_behaviour", "new_full"]],
        color=["#94a59a", "#b38335", "#216b51"],
    )
    axes[0, 0].bar_label(bars, fmt="%.3f")
    axes[0, 0].set_xticks(range(3), ["Previous behaviour", "Revised behaviour", "With delegation"])
    axes[0, 0].set_ylim(0, 1.12)
    axes[0, 0].set_title("Unchanged simulated hard-mode actor F1")
    human = c["human_proxy"]
    bars = axes[0, 1].bar(
        range(2),
        [
            100 * human[k]["human_proxy_automation_false_positive_rate"]
            for k in ["baseline_behaviour", "new_behaviour"]
        ],
        color=["#94a59a", "#b38335"],
    )
    axes[0, 1].bar_label(bars, fmt="%.2f")
    axes[0, 1].set_xticks(range(2), ["Previous", "Revised"])
    axes[0, 1].set_title("Human-proxy false automation flags (%)")
    axes[0, 1].set_ylim(0, max(12, max(b.get_height() for b in bars) * 1.3))
    scopes = ["observed_llm", "llm_random", "llm_recurring"]
    x = np.arange(3)
    for shift, key, colour in [
        (-0.18, "baseline_behaviour", "#94a59a"),
        (0.18, "new_behaviour", "#216b51"),
    ]:
        values = [
            c[s][key]["risk_roc_auc"] if c[s][key]["risk_roc_auc"] is not None else np.nan
            for s in scopes
        ]
        bars = axes[1, 0].bar(x + shift, values, 0.35, color=colour)
        axes[1, 0].bar_label(bars, fmt="%.2f")
        values = [
            100 * c[s][key]["policies"]["risk_only"]["legitimate_action_rates"]["block"]
            for s in scopes
        ]
        bars = axes[1, 1].bar(x + shift, values, 0.35, color=colour)
        axes[1, 1].bar_label(bars, fmt="%.1f")
    for ax in axes[1]:
        ax.set_xticks(x, ["All Qwen", "Random goals", "Recurring"])
    axes[1, 0].set_ylim(0, 1.12)
    axes[1, 0].set_title("Behaviour-only risk AUC: no signed task features")
    axes[1, 1].set_ylim(0, 110)
    axes[1, 1].set_title("Behaviour-only cost policy: legitimate blocks (%)")
    fig.suptitle(
        "Antonlayer behavioural study • identical fresh test records\nGrey: previous • Gold: behavioural actor • Green: revised risk / assisted actor",
        fontsize=13,
    )
    fig.supxlabel(
        "Simulation proxies and one local model. Delegation evidence is separate from behavioural detection.",
        fontsize=10,
    )
    fig.savefig(output / "behaviour-improvements.png", dpi=170)
    fig.savefig(output / "behaviour-improvements.svg")
    plt.close(fig)


if __name__ == "__main__":
    main()
