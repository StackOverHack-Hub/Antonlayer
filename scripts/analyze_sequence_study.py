"""Evaluate the fixed sequence experiment with explicit model and policy controls."""

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np

from backend.models import EventLog
from backend.predictor import ModelBundle, predict_model, sigmoid
from backend.scoring import expected_costs, score
from backend.security import Keyring
from dataset.freeze import load_partition, verify_release
from dataset.records import canonical, context_from_json, digest
from dataset.sequence_features import extract_sequence
from scripts.analyze_authenticated_policy import PreviousPolicy
from scripts.analyze_authenticated_study import measures
from training.train import TRAIN_ROLES, train

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-sequence-20261130-v15"


def read(p):
    return json.loads(p.read_text())


def head_probability(head, features):
    q = np.clip(predict_model(head, features)["1"], 1e-9, 1 - 1e-9)
    c = head["calibration"]
    return sigmoid(c["slope"] * np.log(q / (1 - q)) + c["intercept"])


def main():
    out = ROOT / "reports" / RUN
    assert not (out / "behaviour-analysis.json").exists()
    protocol = read(ROOT / "data/collection-protocols" / (RUN + ".json"))
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    amendment = read(ROOT / "data/collection-protocols" / (RUN + "-export-repair.json"))
    assert (
        digest({k: v for k, v in amendment.items() if k != "amendment_hash"})
        == amendment["amendment_hash"]
    )
    assert amendment["protocol_hash"] == protocol["protocol_hash"]
    expected_sources = {**protocol["source_sha256"], **amendment["source_sha256"]}
    for section in [expected_sources, protocol["old_artifact_sha256"]]:
        for name, h in section.items():
            assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == h, name
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    parent = ModelBundle.load(
        ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"
    )
    v14 = ModelBundle.load(ROOT / "artifacts/passive-recovery-20261130-v14/model.bundle.json")
    new = ModelBundle.load(ROOT / "artifacts" / RUN / "model.bundle.json")
    assert new.value["risk_parent_actor"] == parent.value["actor"]
    assert new.value["decision_policy"] == parent.value["decision_policy"]
    assert new.value["dataset_hash"] == manifest["dataset_hash"]
    print("Reproducing training with test and lineage absent", flush=True)
    with tempfile.TemporaryDirectory() as d:
        partial = Path(d) / "release"
        partial.mkdir()
        shutil.copyfile(release / "release.json", partial / "release.json")
        for role in TRAIN_ROLES:
            shutil.copytree(release / role, partial / role)
        assert not (partial / "test").exists() and not (partial / "lineage.jsonl").exists()
        assert train(partial, Path(d) / "replica") == new.value
    diagnostic = read(ROOT / "artifacts" / RUN / "sequence-head-candidate.json")
    summary_path = ROOT / "artifacts" / RUN / "summary-control.json"
    summary = read(summary_path) if summary_path.exists() else None
    rows = load_partition(release, "test")
    names = [
        "parent_passive",
        "v14_passive",
        "summary_control",
        "head_alone",
        "new_passive",
        "parent_goal",
        "new_goal",
        "parent_full",
        "new_full",
        "new_weights_v4",
    ]
    variants = {k: [] for k in names}
    unsupported = lower = invariant = 0
    for r in rows:
        log = EventLog.model_validate(r["events"])
        keys = Keyring.from_public_keys(r["public_keys"])
        ctx = context_from_json(r["authority"])
        f = extract_sequence(log)
        pa, pr = parent.predict(log)
        na, nr = new.predict(log)
        lower += nr < pr - 1e-15
        if not f["preparation_observed_support"]:
            assert nr == pr
            unsupported += 1
        sr = pr
        if summary and f["preparation_observed_support"]:
            sr = head_probability(summary["head"], f)
            if summary["mode"] == "floor":
                sr = max(pr, sr)
        values = {
            "parent_passive": (pa, pr),
            "v14_passive": v14.predict(log),
            "summary_control": (pa, sr),
            "head_alone": (na, head_probability(new.value.get("risk_sequence", diagnostic), f)),
            "new_passive": (na, nr),
            "parent_goal": parent.predict(log, keyring=keys, context=ctx),
            "new_goal": new.predict(log, keyring=keys, context=ctx),
        }
        decisions = {
            k: score(log, keys, ctx, predictor=m)
            for k, m in [
                ("parent_full", parent),
                ("new_full", new),
                ("new_weights_v4", PreviousPolicy(new)),
            ]
        }
        for k, d in decisions.items():
            values[k] = (
                d.agent_class_probabilities,
                d.risk_probability if d.risk_probability is not None else d.diagnostic_risk_score,
            )
        for k, (a, q) in values.items():
            costs = expected_costs(log.root[-1].transaction.amount_minor, q)
            action = min(costs, key=costs.get)
            d = decisions.get(k)
            variants[k].append(
                dict(
                    sample_id=r["sample_id"],
                    group_id=r["metadata"]["group_id"],
                    fraud=r["labels"]["fraud_or_compromise"],
                    risk=q,
                    raw_action=action,
                    action=d.action if d else action,
                    actor=d.agent_class if d else max(a, key=a.get),
                    actor_true=r["labels"]["actor_class"],
                    actor_prob=a,
                    abstained=d is not None and d.risk_probability is None,
                    actor_verdict=d.actor_verdict if d else None,
                )
            )
        changed = log.model_copy(deep=True)
        for e in changed.root:
            e.client.control_channel = "browser"
            e.invoice_reference = None
            if e.transaction:
                e.transaction.delegated = False
                e.transaction.agent_id = None
                e.transaction.mandate_token = None
                e.transaction.request_token = None
                e.transaction.intent_token = None
        assert new.predict(changed) == (na, nr)
        invariant += 1
    slices = {
        "all": lambda r: True,
        "observed_llm": lambda r: r["metadata"]["provenance"] == "observed_llm",
        "observed_script": lambda r: r["metadata"]["provenance"] == "observed_script",
        "all_observed": lambda r: r["metadata"]["provenance"].startswith("observed"),
        "human_proxy": lambda r: r["labels"]["actor_class"] == "human",
        "hard_benign": lambda r: (
            r["metadata"]["hard_mode"]
            and r["labels"]["actor_class"] != "human"
            and not r["labels"]["fraud_or_compromise"]
        ),
        "llm_history": lambda r: (
            r["metadata"]["provenance"] == "observed_llm"
            and sum(bool(e.get("transaction")) for e in r["events"]) > 1
        ),
        "llm_first": lambda r: (
            r["metadata"]["provenance"] == "observed_llm"
            and sum(bool(e.get("transaction")) for e in r["events"]) == 1
        ),
    }
    for mode in ["genuine", "forged", "missing"]:
        slices["llm_" + mode] = lambda r, mode=mode: (
            r["metadata"]["provenance"] == "observed_llm"
            and r["metadata"].get("reference_mode") == mode
        )
    comparison = {
        s: {
            k: measures([v for v, r in zip(points, rows, strict=True) if pred(r)])
            for k, points in variants.items()
        }
        for s, pred in slices.items()
    }
    curves = {}
    for key in ["parent_passive", "new_passive"]:
        pp = variants[key]
        humans = [v for v, r in zip(pp, rows, strict=True) if slices["human_proxy"](r)]
        hard = [v for v, r in zip(pp, rows, strict=True) if slices["hard_benign"](r)]
        curves[key] = [
            dict(
                automation_threshold=t,
                human_false_automation=sum(1 - v["actor_prob"]["human"] >= t for v in humans),
                human_n=len(humans),
                hard_benign_detected=sum(1 - v["actor_prob"]["human"] >= t for v in hard),
                hard_benign_n=len(hard),
            )
            for t in [0.2, 0.3, 0.4, 0.5, 0.6, 0.8]
        ]
    indices = [i for i, r in enumerate(rows) if slices["observed_llm"](r)]
    groups = sorted({rows[i]["metadata"]["group_id"] for i in indices})
    rng = np.random.default_rng(42)
    deltas = {"recall": [], "false_positive_rate": []}
    for _ in range(1000):
        ix = [
            i
            for g in rng.choice(groups, len(groups), replace=True)
            for i in indices
            if rows[i]["metadata"]["group_id"] == g
        ]
        for label, truth in [("recall", True), ("false_positive_rate", False)]:
            selected = [i for i in ix if rows[i]["labels"]["fraud_or_compromise"] == truth]
            if selected:
                deltas[label].append(
                    float(
                        np.mean(
                            [
                                int(variants["new_passive"][i]["risk"] >= 0.5)
                                - int(variants["parent_passive"][i]["risk"] >= 0.5)
                                for i in selected
                            ]
                        )
                    )
                )
    result = dict(
        study_type="passive-sequence-v9",
        model_version=new.version,
        baseline_version=parent.version,
        dataset_hash=manifest["dataset_hash"],
        counts=manifest["counts"],
        provenance=manifest["provenance_counts"],
        comparison=comparison,
        actor_operating_points=curves,
        selected_sequence_mode=new.value["sequence_mode"],
        lower_than_parent_scores=lower,
        unsupported_parent_scores_exact=unsupported,
        paired_group_bootstrap_ci95={
            k: np.quantile(v, [0.025, 0.975]).tolist() for k, v in deltas.items()
        },
        producer_and_invoice_invariant=invariant,
        interpretation="Parent versus selected passive model measures same-policy gains on the same fresh test. Summary control uses the same new data and old features. Signed origin and goal evidence are separate. Actor decisions use argmax without threshold changes. Missing-goal reviews stay v0.5. Approval retention only affects already-approved exact payments, not initial classifications. Hard benign simulator traces share the human-proxy passive distribution. Zero real human samples.",
    )
    (out / "behaviour-analysis.json").write_bytes(canonical(result) + b"\n")
    (out / "behaviour-comparisons.jsonl").write_bytes(
        b"".join(canonical({"variant": k, **v}) + b"\n" for k, pp in variants.items() for v in pp)
    )
    (out / "verification.json").write_bytes(
        canonical(
            dict(
                training_reproduces_without_test=True,
                policy_unchanged=True,
                unsupported_exact=unsupported,
                invariant_predictions=invariant,
                source_pins_verified=len(protocol["source_sha256"]),
                old_artifacts_preserved=len(protocol["old_artifact_sha256"]),
                protocol_hash=protocol["protocol_hash"],
            )
        )
        + b"\n"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
