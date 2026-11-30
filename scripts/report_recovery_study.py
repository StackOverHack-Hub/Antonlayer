"""Report model recovery, actor limits, required reviews, and user actions separately."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-recovery-20261130-v14"


def read(p):
    return json.loads(p.read_text())


def main():
    out = ROOT / "reports" / RUN
    assert not (out / "interpretation.md").exists()
    a = read(out / "behaviour-analysis.json")
    sel = read(ROOT / "artifacts" / RUN / "selection.json")
    evidence = read(out / "collection-evidence.json")
    latency = read(out / "latency.json")
    c = a["comparison"]
    llm = c["observed_llm"]

    def friction(m):
        x = m["raw_legitimate_actions"]
        return f"{x['hold']} / {x['block']}"

    lines = [
        "# Passive recovery: fresh frozen results",
        "",
        f"Dataset `{a['dataset_hash']}`. Model `{a['model_version']}`. Roles: {a['counts']}.",
        "",
        f"Fresh test: {llm['new_passive']['n']} actual local LLM sessions, {c['observed_script']['new_passive']['n']} actual script sessions, and {c['all']['new_passive']['n'] - c['all_observed']['new_passive']['n']} simulated traces. Zero consented human sessions.",
        "",
        "## Passive risk: model controls",
        "",
        "| Same fresh LLM test | Caught / compromised | False flags / legitimate | Raw legitimate holds / blocks | Brier |",
        "| --- | --- | --- | --- | --- |",
    ]
    for k, label in [
        ("v13_refit", "Previous unguarded refit"),
        ("parent_passive", "Previous served passive score"),
        ("old_head_floor", "Previous refit with parent floor"),
        ("passive_refit", "New head alone"),
        ("new_passive", "New served parent-floor score"),
    ]:
        m = llm[k]
        lines.append(
            f"| {label} | {m['tp']} / {m['compromised']} | {m['fp']} / {m['legitimate']} | {friction(m)} | {m['brier']:.6f} |"
        )
    lines += [
        "",
        f"Selected recovery head: `{sel['selected_recovery']}`. All {c['all']['new_passive']['n']} fresh test scores meet the parent floor. There are zero score-floor violations. {a['unsupported_parent_scores_exact']} traces outside the observed workflow retain the exact parent score.",
        "",
        f"The parent floor prevents loss of prior detections. It is an ensemble architecture change. The old-refit-plus-floor control shows how much recovery can occur without learning a new head. The paired 95% group-bootstrap interval for LLM recall change versus the served parent is {a['recall_gain_ci95']}. A zero or negative lower bound does not establish a reliable recall improvement.",
        "",
        f"History LLM detection: previous unguarded refit {c['llm_history']['v13_refit']['tp']}/{c['llm_history']['v13_refit']['compromised']}; served parent {c['llm_history']['parent_passive']['tp']}/{c['llm_history']['parent_passive']['compromised']}; new parent-floor model {c['llm_history']['new_passive']['tp']}/{c['llm_history']['new_passive']['compromised']}.",
        "",
        "The new head uses the same passive features. It does not use invoice fields, signed goals, audit goals, actor labels, or control-channel claims as inference inputs. Train weights balance source, workflow and outcome groups. Positive weights and score penalties are selected only on development roles. The maximum of branches is a diagnostic score. It is not a calibrated fraud posterior. Missing goal evidence still makes the primary intent estimate unavailable.",
        "",
        "## Verified goals and authority",
        "",
        f"With verified goals, the old model catches {llm['parent_goal']['tp']}/{llm['parent_goal']['compromised']} LLM compromises, and the new model catches {llm['new_goal']['tp']}/{llm['new_goal']['compromised']}. False flags are {llm['parent_goal']['fp']} and {llm['new_goal']['fp']}. This control remains separate from passive model changes.",
        "",
        "Goal matching checks the current issuer, principal, agent, session, active task, expiry and replay state. Invoice fields cannot authorize or lower the risk of a goal mismatch. A correctly signed goal does not certify an invoice issuer or its business validity. The approval endpoint is a local mock.",
        "",
        "## Actor results and identifiability",
        "",
        f"Actor selection chose `{sel['selected_actor']}`. Benign hard-mode passive automation estimates change from {c['hard_benign']['parent_passive']['actor_automation']}/{c['hard_benign']['parent_passive']['n']} to {c['hard_benign']['new_passive']['actor_automation']}/{c['hard_benign']['new_passive']['n']}. Human-proxy false automation changes from {c['human_proxy']['parent_passive']['actor_automation']}/{c['human_proxy']['parent_passive']['n']} to {c['human_proxy']['new_passive']['actor_automation']}/{c['human_proxy']['new_passive']['n']}.",
        "",
        f"Signed-origin automation estimates on those hard-mode traces are {c['hard_benign']['parent_full']['actor_automation']} before and {c['hard_benign']['new_full']['actor_automation']} after. These are credential results, not passive actor detections or script-versus-LLM identification.",
        "",
        "The unchanged simulator shares a passive event distribution between benign hard-mode agents and human proxies. Changing producer claims and tokens alone leaves the passive feature vector unchanged. Independent actor information is absent in this comparison. More training cannot guarantee recovery of that hidden label. The operating points below show the human false-positive cost of lower automation thresholds. They do not change the deployed actor threshold.",
        "",
        "| Actor model | Automation threshold | Hard benign detected | Human proxies falsely flagged |",
        "| --- | --- | --- | --- |",
    ]
    for model, points in a["actor_operating_points"].items():
        for x in points:
            lines.append(
                f"| {model} | {x['automation_threshold']} | {x['hard_benign_detected']} / {x['hard_benign_n']} | {x['human_false_automation']} / {x['human_n']} |"
            )
    before = c["all"]["parent_full"]
    after = c["all"]["new_full"]
    legacy = c["all"]["new_weights_v4"]
    lines += [
        "",
        "## Reviews and explicit confirmation actions",
        "",
        "The decision policy remains approval-review-v0.5. The new endpoint does not waive a required review. A user can approve and execute the exact reviewed payment with one explicit action. The older UI used two actions: approve, then confirm transfer. The new route checks the current decision, transaction digest, state version, expiry, mandate, balance and idempotency in one database transaction. A failed execution cannot leave an approval committed. The route is excluded from the agent tool allowlist.",
        "",
        f"Required legitimate step-up classifications on the same fresh test: {before['legitimate_actions']['step_up']} before and {after['legitimate_actions']['step_up']} after. Legitimate blocks: {before['legitimate_actions']['block']} and {after['legitimate_actions']['block']}. This is separate from the UI reduction of two post-review actions to one.",
        "",
        f"With the same new weights, the older v0.4 policy would require {legacy['legitimate_actions']['step_up']} legitimate reviews. Current v0.5 requires {after['legitimate_actions']['step_up']}. Those extra review classifications remain a policy cost. They have not been relabelled as model gains or silently waived.",
        "",
        f"Current policy abstains on {after['abstentions']} test sessions. Their numerical scores in the standard evaluation are marked as legacy diagnostics. They do not count as coverage by the primary estimator.",
        "",
        "## Frozen collection and verification",
        "",
        f"Observed attempts: {sum(x['attempted'] for x in evidence['cohorts'])}. Accepted: {sum(x['accepted'] for x in evidence['cohorts'])}. Quarantined: {sum(x['quarantined'] for x in evidence['cohorts'])}. Failed attempts remain recorded and are not replaced. Local Qwen3 4B was used. No paid or cloud inference was used.",
        "",
        f"The earlier development roles remain fixed. The opened v13 test is excluded. New linked groups and fingerprints are checked for overlap. Model fitting reproduces exactly with test and lineage files absent. {evidence['preserved_old_artifacts']} older model/report artifacts preserve their hashes.",
        "",
        f"The 10,000-call mixed handler benchmark p95 is {latency['overall']['p95_ms']:.3f} ms. The target is below 100 ms, excluding network. These synthetic probes are not research sessions. See the separate signed-goal workload and live-workflow evidence.",
        "",
        "The results do not establish performance on real customers, unknown invoice attacks, or a production bank. Passive risk misses, hard-mode ambiguity, and mandatory review counts remain visible. No abstention or uncertainty label is counted as a correct passive detection.",
        "",
    ]
    (out / "interpretation.md").write_text("\n".join(lines))
    print(out / "interpretation.md")


if __name__ == "__main__":
    main()
