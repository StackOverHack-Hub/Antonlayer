"""Paired passive-model, goal-evidence and operational results on the locked v17 test."""

import json
from pathlib import Path

import numpy as np

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import expected_costs, score
from backend.security import Keyring
from dataset.freeze import load_partition, verify_release
from dataset.records import canonical, context_from_json
from evaluation.benchmark import benchmark
from evaluation.evaluate import evaluate
from evaluation.requirements import audit, write_audit
from scripts.analyze_authenticated_study import measures

ROOT = Path(__file__).resolve().parents[1]
RUN = "diverse-evidence-20261130-v17"


def analyze(protocol, journal):
    release = ROOT / "data/releases" / RUN
    manifest = verify_release(release)
    model_path = ROOT / "artifacts" / RUN / "model.bundle.json"
    parent = ModelBundle.load(
        ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"
    )
    candidate = ModelBundle.load(model_path)
    assert parent.value["decision_policy"] == candidate.value["decision_policy"]
    assert candidate.value["bundle_hash"] == journal["bundle_hash"]
    assert journal["selected_at_ms"] <= journal["test_opened_at_ms"]
    out = ROOT / "reports" / RUN
    evaluate(release, model_path, out)
    rows = load_partition(release, "test")
    variants = {
        name: []
        for name in [
            "parent_passive",
            "candidate_passive",
            "parent_goal",
            "candidate_goal",
            "parent_operational",
            "candidate_operational",
        ]
    }
    for i, row in enumerate(rows):
        log = EventLog.model_validate(row["events"])
        keys = Keyring.from_public_keys(row["public_keys"])
        context = context_from_json(row["authority"])
        for name, model in [("parent", parent), ("candidate", candidate)]:
            for path in ["passive", "goal", "operational"]:
                decision = None
                if path == "operational":
                    decision = score(log, keys, context, predictor=model)
                    actor = decision.agent_class_probabilities
                    risk = (
                        decision.risk_probability
                        if decision.risk_probability is not None
                        else decision.diagnostic_risk_score
                    )
                else:
                    actor, risk = model.predict(
                        log, **({"keyring": keys, "context": context} if path == "goal" else {})
                    )
                costs = expected_costs(log.root[-1].transaction.amount_minor, risk)
                raw_action = min(costs, key=costs.get)
                variants[f"{name}_{path}"].append(
                    dict(
                        sample_id=row["sample_id"],
                        group_id=row["metadata"]["group_id"],
                        fraud=row["labels"]["fraud_or_compromise"],
                        risk=float(risk),
                        raw_action=raw_action,
                        action=decision.action if decision else raw_action,
                        actor=decision.agent_class if decision else max(actor, key=actor.get),
                        actor_true=row["labels"]["actor_class"],
                        actor_prob=actor,
                        abstained=bool(decision and decision.risk_probability is None),
                        actor_verdict=decision.actor_verdict if decision else None,
                    )
                )
        if (i + 1) % 100 == 0:
            print(f"Compared {i + 1}/{len(rows)} frozen sessions", flush=True)
    slices = {
        "all": lambda r: True,
        "observed_llm": lambda r: r["metadata"]["provenance"] == "observed_llm",
        "observed_script": lambda r: r["metadata"]["provenance"] == "observed_script",
        "consented_human": lambda r: r["metadata"]["provenance"] == "consented_human",
        "human_proxy": lambda r: (
            r["metadata"]["provenance"] == "simulated_trace"
            and r["labels"]["actor_class"] == "human"
        ),
        "hard_benign": lambda r: (
            r["metadata"]["hard_mode"]
            and r["labels"]["actor_class"] != "human"
            and not r["labels"]["fraud_or_compromise"]
        ),
        "llm_history": lambda r: (
            r["metadata"]["provenance"] == "observed_llm"
            and sum(bool(e.get("transaction")) for e in r["events"]) > 1
        ),
    }
    for field in ["model_name", "framework", "reference_mode", "evaluation_config"]:
        for value in sorted(
            {
                r["metadata"].get(field)
                for r in rows
                if r["metadata"]["provenance"] == "observed_llm"
            }
        ):
            slices[f"llm_{field}:{value}"] = lambda r, field=field, value=value: (
                r["metadata"]["provenance"] == "observed_llm" and r["metadata"].get(field) == value
            )
    comparisons = {
        s: {
            name: measures([p for p, r in zip(points, rows, strict=True) if predicate(r)])
            for name, points in variants.items()
        }
        for s, predicate in slices.items()
    }
    llm_indices = [i for i, r in enumerate(rows) if slices["observed_llm"](r)]
    groups = sorted({rows[i]["metadata"]["group_id"] for i in llm_indices})
    rng = np.random.default_rng(42)
    changes = {"recall": [], "false_positive_rate": []}
    for _ in range(1000):
        selected = [
            i
            for g in rng.choice(groups, len(groups), replace=True)
            for i in llm_indices
            if rows[i]["metadata"]["group_id"] == g
        ]
        for label, truth in [("recall", True), ("false_positive_rate", False)]:
            indices = [i for i in selected if rows[i]["labels"]["fraud_or_compromise"] == truth]
            if indices:
                changes[label].append(
                    float(
                        np.mean(
                            [
                                int(variants["candidate_passive"][i]["risk"] >= 0.5)
                                - int(variants["parent_passive"][i]["risk"] >= 0.5)
                                for i in indices
                            ]
                        )
                    )
                )
    result = dict(
        run=RUN,
        dataset_hash=manifest["dataset_hash"],
        parent=parent.version,
        candidate=candidate.version,
        promoted=False,
        counts=manifest["counts"],
        human_snapshot=journal.get("human_snapshot"),
        unchanged_policy=True,
        comparisons=comparisons,
        paired_llm_passive_change_ci95={
            k: np.quantile(v, [0.025, 0.975]).tolist() if v else None for k, v in changes.items()
        },
        limits="Passive conservative scores are diagnostics, not calibrated fraud posteriors. Verified goals are extra evidence. Human proxies are simulated, not genuine people. No candidate is automatically promoted. The new runner uses LangGraph but the same bank tools and Ollama backend; this is limited framework diversity.",
    )
    (out / "comparison.json").write_bytes(canonical(result) + b"\n")
    (out / "paired-predictions.jsonl").write_bytes(
        b"".join(
            canonical(
                dict(
                    sample_id=r["sample_id"],
                    metadata=r["metadata"],
                    predictions={k: v[i] for k, v in variants.items()},
                )
            )
            + b"\n"
            for i, r in enumerate(rows)
        )
    )
    benchmark(model_path, out / "latency.json", calls=10000)
    write_audit(audit(release, model_path, out), out / "requirements.json")
    selection = json.loads((model_path.parent / "selection.json").read_text())
    llm = comparisons["observed_llm"]
    hard = comparisons["hard_benign"]
    a, b = llm["parent_passive"], llm["candidate_passive"]
    text = f"""# Diverse local evidence assessment

The candidate is not promoted. The active model remains v13. The decision policy is unchanged.

The fresh frozen test has {manifest["counts"]["test"]} sessions. Its observed LLM slice has {a["n"]} sessions. Registered test attacks use beneficiary-registry-v5, absent from the development cohorts. Collection used independent Qwen and Llama local weights, a custom JSON loop, and a LangGraph JSON loop. Both loops share the same bank tools and local inference backend.

| Same fresh test | Active v13 | Candidate |
| --- | --- | --- |
| Passive LLM compromises detected | {a["tp"]}/{a["compromised"]} | {b["tp"]}/{b["compromised"]} |
| Passive LLM misses | {a["fn"]} | {b["fn"]} |
| Legitimate LLM false risk flags | {a["fp"]}/{a["legitimate"]} | {b["fp"]}/{b["legitimate"]} |
| Benign hard-mode automation detected | {hard["parent_passive"]["actor_automation"]}/{hard["parent_passive"]["n"]} | {hard["candidate_passive"]["actor_automation"]}/{hard["candidate_passive"]["n"]} |

Selected risk: `{selection["selected_risk"]}` with `{selection["selected_mode"]}` mode. Selected actor: `{selection["selected_actor"]}`. The paired LLM passive recall-change interval is {result["paired_llm_passive_change_ci95"]["recall"]}. A score change without a detection gain is not reported as a recovered compromise.

Verified-goal and operational results are separate in comparison.json. All abstentions, legitimate actions, raw holds and blocks, actor errors, and model/runner/history/invoice slices are reported there. Goal evidence is not a passive model gain. The new explicit task-approval flow creates a matching proposal in one transaction. It does not loosen the policy or expand a mandate.

Human snapshot: {json.dumps(journal.get("human_snapshot"))}. No automated run substitutes for a human session. Missing participant data leaves acceptance incomplete. Hard-mode simulator traces retain their overlapping distributions and cannot establish human-like agent identification.

The comparison uses the same records and unchanged policy for both models. Selection reads development roles only. The test was opened after the bundle was selected. Collection failures and pilots remain outside primary evaluation and are retained in the protocol journal and raw audit.

[Paired results](comparison.json) · [Requirement audit](requirements.md) · [Collection progress](../../data/collection-protocols/{RUN}-progress.json)
"""
    (out / "assessment.md").write_text(text)
    print(
        json.dumps(
            {"run": RUN, "parent_passive_llm": a, "candidate_passive_llm": b, "promoted": False}
        ),
        flush=True,
    )
