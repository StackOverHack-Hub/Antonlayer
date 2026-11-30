"""Write measured results without calling evidence routing a learning gain."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = "authenticated-context-20261129-v13"


def main():
    out = ROOT / "reports" / RUN
    target = out / "interpretation.md"
    assert not target.exists()
    s = json.loads((out / "behaviour-analysis.json").read_text())
    sel = json.loads((ROOT / "artifacts" / RUN / "selection.json").read_text())
    evidence = json.loads((out / "collection-evidence.json").read_text())
    latency = json.loads((out / "latency.json").read_text())
    policy = json.loads((out / "policy-controls.json").read_text())["comparison"]
    c = s["comparison"]
    llm = c["observed_llm"]
    missing = c["llm_missing"]
    forged = c["llm_forged"]
    hard = c["hard_benign"]
    human = c["human_proxy"]

    def actions(m):
        a = m["raw_legitimate_actions"]
        return f"{a['hold']} / {a['block']}"

    lines = [
        "# Authenticated invoice context: fresh frozen evaluation",
        "",
        f"Dataset: `{s['dataset_hash']}`. Model: `{s['model_version']}`.",
        "",
        f"Frozen roles: {s['counts']}. Test: {llm['new_goal']['n']} actual local LLM sessions, {c['observed_script']['new_goal']['n']} actual script sessions and {c['all']['new_goal']['n'] - c['all_observed']['new_goal']['n']} simulated sessions. Zero consented humans.",
        "",
        "The changes protect the trust boundary. Unsigned invoice fields cannot lower the new risk score. The model uses the verified current principal-approved task goal. When the goal is missing or invalid, the primary risk and trust scores are unavailable. The legacy behaviour score remains a diagnostic. Approval or a hard authority failure controls execution.",
        "",
        "## Measured risk results",
        "",
        "| Control on the same local LLM test | Caught / compromised | False risk flags | Raw legitimate holds / blocks | Brier |",
        "| --- | --- | --- | --- | --- |",
    ]
    for key, label in [
        ("parent_invoice", "Previous unsigned invoice input"),
        ("parent_passive", "Previous passive model"),
        ("passive_refit", "Refit on the same passive inputs"),
        ("parent_goal", "Previous model with verified goal"),
        ("new_goal", "New model with verified goal"),
    ]:
        m = llm[key]
        lines.append(
            f"| {label} | {m['tp']} / {m['compromised']} | {m['fp']} | {actions(m)} | {m['brier']:.6f} |"
        )
    lines += [
        "",
        f"Forged-invoice LLM cases: {forged['new_goal']['n']}. The unsigned invoice control caught {forged['parent_invoice']['tp']}/{forged['parent_invoice']['compromised']} compromises and falsely flagged {forged['parent_invoice']['fp']} legitimate payments. The verified-goal model caught {forged['new_goal']['tp']}/{forged['new_goal']['compromised']} and falsely flagged {forged['new_goal']['fp']}.",
        "",
        f"Missing-invoice LLM cases: {missing['new_goal']['n']}. Raw legitimate holds / blocks changed from {actions(missing['parent_invoice'])} with the old no-goal scoring path to {actions(missing['new_goal'])}. The old model with the same verified goal already produced {actions(missing['parent_goal'])}.",
        "",
        "## Learning, evidence, and policy",
        "",
        f"The trusted-goal refit selected `{sel['selected_risk']}`. At the fixed 0.5 boundary, the same-input passive refit changed LLM true positives from {llm['parent_passive']['tp']} to {llm['passive_refit']['tp']}, false flags from {llm['parent_passive']['fp']} to {llm['passive_refit']['fp']}, and raw legitimate holds / blocks from {actions(llm['parent_passive'])} to {actions(llm['passive_refit'])}. This candidate is a diagnostic control. It is not served as a reliable intent estimate without authenticated task evidence.",
        "",
        f"With the same verified-goal inputs, the old and new models caught {llm['parent_goal']['tp']} and {llm['new_goal']['tp']} compromises. Their Brier scores were {llm['parent_goal']['brier']:.8f} and {llm['new_goal']['brier']:.8f}. Classification changes between the unsigned-invoice and trusted-goal rows are authenticated-input and routing effects. They are not passive learning gains. The labels in this sandbox directly measure deviation from the approved task. A verified equality check can solve that task without machine learning.",
        "",
        f"Policy v0.5 adds an explicit abstention when a verified goal is unavailable. It requires exact payment approval and keeps hard failures above review. {c['all']['new_full']['abstentions']} fresh test sessions abstained; this count is separate from detected compromises. All {s['missing_goal_abstentions']} observed no-goal diagnostics also abstained and kept the required-goal execution block. Erasing a goal changes a request digest, so this diagnostic also triggers signature checks. It does not isolate a new execution-policy gain.",
        "",
        f"Changing or erasing unsigned invoice fields left trusted-goal scores unchanged in all {s['authenticated_invoice_invariance_sessions']} observed test sessions. Header agreement does not authenticate an invoice. Current session, principal, agent, issuer signature, expiry, active task and replay state determine whether a task goal is usable.",
        "",
        "## Actor results and limits",
        "",
        f"Actor selection retained `{sel['selected_actor']}`. Logistic and ExtraTrees passive actor candidates were fitted on train, calibrated on the calibration role and checked on a separate selection role. The guards prevent lower human-proxy recall, lower observed automation recall, or more confident human claims on benign hard-mode traces.",
        "",
        f"Benign hard-mode passive automation estimates changed from {hard['parent_passive']['actor_automation']}/{hard['parent_passive']['n']} to {hard['new_goal']['actor_automation']}/{hard['new_goal']['n']}. The same-input candidate estimated automation in {hard['passive_refit']['actor_automation']} cases. Human-proxy false automation changed from {human['parent_passive']['actor_automation']}/{human['parent_passive']['n']} to {human['new_goal']['actor_automation']}/{human['new_goal']['n']}.",
        "",
        f"The operational verified-origin result identifies {hard['new_full']['actor_automation']} benign hard-mode requests as delegated automation. This is credential evidence, not passive hidden-producer detection. The earlier model already had origin constraints. The API now makes the distinction explicit with `actor_verdict`: verified agent request or unresolved. A passive human estimate is not proof of a human.",
        "",
        "The simulator still gives benign hard-mode agents the same event-generation distribution as humans. Passive inputs cannot reliably reveal that hidden label. The unresolved actor result remains a limitation. Real consented human data and independent origin evidence are still needed.",
        "",
        "## Collection and verification",
        "",
        f"The local model was Qwen3 4B Instruct through Ollama. Development and test seeds, invoice modes, model recipes, selection rules and analysis controls were registered before collection. Existing development roles stayed fixed. The opened reference test was excluded. Frozen checksums and linked groups were verified. {evidence['preserved_old_artifacts']} earlier model/report artifacts kept their hashes.",
        "",
        f"Observed attempts: {sum(x['attempted'] for x in evidence['cohorts'])}; accepted: {sum(x['accepted'] for x in evidence['cohorts'])}; quarantined: {sum(x['quarantined'] for x in evidence['cohorts'])}. Failed attempts were retained and not replaced. Forged beneficiaries were chosen before proposals. Prior history tasks used genuine invoice fields.",
        "",
        f"Training reproduced exactly from development-role files with no test or lineage files present. The official 10,000-call mixed handler benchmark p95 was {latency['overall']['p95_ms']:.3f} ms against the <100 ms target. This workload includes diagnostic no-goal paths. See the signed-goal latency report for the trusted scoring path.",
        "",
        "The standard evaluation files keep numeric legacy diagnostics for compatibility and mark them with `risk_diagnostic_only`. Risk accuracy on those rows is diagnostic accuracy. It is not coverage by the primary abstaining estimator. The comparison report records abstentions separately. No result establishes performance at a real bank.",
        "",
    ]
    lines += [
        "## Fixed-weight policy controls",
        "",
        f"On all observed sessions, old full-pipeline actions were {dict(policy['all_observed']['parent_full'])}. New actions were {dict(policy['all_observed']['new_full'])}. These counts include authority checks.",
        "",
        f"The new weights with the previous review policy produced {dict(policy['all']['new_weights_old_policy'])}. The same weights with explicit abstention produced {dict(policy['all']['new_full'])}. This supplemental counterfactual isolates the abstention hook from weight changes. Its numerical risk scores without goal evidence are diagnostics.",
        "",
        f"Verified-origin automation estimates on benign hard-mode cases were {policy['hard_benign']['parent_full']['automation_estimates']} before and {policy['hard_benign']['new_full']['automation_estimates']} after. The origin constraint already existed.",
        "",
        "The principal approval endpoint is a local mock. It does not authenticate a real bank customer. A forged invoice that a principal approves as the task goal, or a compromised approval issuer, requires independent evidence that this dataset does not provide. A valid task signature does not prove the invoice is commercially genuine.",
        "",
        "Preflight integration repairs were recorded before test collection. They correct the metadata-control filename and the abstention API response for costs and event-only logs. The original sources and each amendment remain available. These repairs do not change model features, fitting rules, thresholds, or transaction probabilities.",
        "",
    ]
    target.write_text("\n".join(lines))
    print(target)


if __name__ == "__main__":
    main()
