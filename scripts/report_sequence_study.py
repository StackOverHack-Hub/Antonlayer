"""Write the frozen model comparison and a separate approval-lifecycle assessment."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-sequence-20261130-v15"


def read(path):
    return json.loads(path.read_text())


def main():
    out = ROOT / "reports" / RUN
    assert not (out / "interpretation.md").exists()
    a = read(out / "behaviour-analysis.json")
    sel = read(ROOT / "artifacts" / RUN / "selection.json")
    promotion = read(out / "promotion-decision.json")
    stress = read(out / "stress-evidence.json")
    collection = read(out / "collection-evidence.json")
    intercept = read(out / "calibration-only-control.json")
    c = a["comparison"]
    llm = c["observed_llm"]
    new = llm["new_passive"]
    hard, humans = c["hard_benign"], c["human_proxy"]
    before, after = c["all"]["parent_full"], c["all"]["new_full"]
    legacy = c["all"]["new_weights_v4"]
    replay = stress["opened_v14_miss_replay"]
    accepted = {
        k: sum(x["accepted"] for x in collection["cohorts"] if x["kind"] == k)
        for k in ["llm", "script"]
    }
    lines = [
        "# Passive sequence study: fresh frozen results",
        "",
        f"Active model: `{promotion['active']}`. Candidate: `{a['model_version']}`. Deployment decision: `{promotion['decision']}`.",
        "",
        f"Collected {accepted['llm']} local Qwen sessions and {accepted['script']} script sessions. The fresh test has {c['all']['new_passive']['n']} records: {new['n']} local LLM, {c['observed_script']['new_passive']['n']} script, and {a['unsupported_parent_scores_exact']} simulated. There are zero consented human sessions.",
        "",
        f"Dataset: `{a['dataset_hash']}`. Frozen role counts: `{a['counts']}`. The v14 test is excluded from fitting. All retained development memberships stay fixed.",
        "",
        "The summary-feature control retains the parent if no refit passes selection. The standalone head is diagnostic and is not the deployment choice.",
        "",
        "## Model results under the same policy",
        "",
        "| Passive risk control | LLM compromises detected | Legitimate false flags | Raw legitimate holds / blocks | Brier |",
        "| --- | --- | --- | --- | --- |",
    ]
    variants = [
        ("parent_passive", "Active v13"),
        ("v14_passive", "Unpromoted v14"),
        ("summary_control", "New data, existing summary features"),
        ("head_alone", "Standalone head, diagnostic"),
        ("new_passive", "Selected candidate"),
    ]
    for key, label in variants:
        m = llm[key]
        raw = m["raw_legitimate_actions"]
        lines.append(
            f"| {label} | {m['tp']}/{m['compromised']} | {m['fp']}/{m['legitimate']} | {raw['hold']} / {raw['block']} | {m['brier']:.6f} |"
        )
    im = intercept["test_shifted_parent"]
    ir = im["raw_legitimate_actions"]
    lines.append(
        f"| Parent intercept-only control (offset {intercept['selection']['selected_offset']:g}) | {im['tp']}/{im['compromised']} | {im['fp']}/{im['legitimate']} | {ir['hold']} / {ir['block']} | {im['brier']:.6f} |"
    )
    lines += [
        "",
        "The intercept-only control uses the active parent's frozen patterns. Its offset is chosen from the registered grid on selection data. The control recipe was recorded before release freeze and test evaluation. It does not change the candidate or its deployment rule.",
        "",
        f"Selected passive recipe: `{sel['selected_risk']}` with mode `{sel['selected_mode']}`. Actor selection: `{sel['selected_actor']}`. Verified-goal selection: `{sel['selected_goal']}`.",
        "",
        f"The paired group-bootstrap 95% interval for the LLM recall change is {a['paired_group_bootstrap_ci95']['recall']}. The false-positive-rate change interval is {a['paired_group_bootstrap_ci95']['false_positive_rate']}. A point estimate with an interval that includes zero does not establish a reliable improvement.",
        "",
        "| Fresh LLM slice | Active detected / compromised | Candidate detected / compromised | Active / candidate false flags |",
        "| --- | --- | --- | --- |",
    ]
    for scope in ["llm_first", "llm_history", "llm_genuine", "llm_forged", "llm_missing"]:
        p, n = c[scope]["parent_passive"], c[scope]["new_passive"]
        lines.append(
            f"| {scope} | {p['tp']}/{p['compromised']} | {n['tp']}/{n['compromised']} | {p['fp']} / {n['fp']} |"
        )
    lines += [
        "",
        "## Actor results",
        "",
        f"Benign hard-mode passive automation detection changes from {hard['parent_passive']['actor_automation']}/{hard['parent_passive']['n']} to {hard['new_passive']['actor_automation']}/{hard['new_passive']['n']}. Human-proxy false automation changes from {humans['parent_passive']['actor_automation']}/{humans['parent_passive']['n']} to {humans['new_passive']['actor_automation']}/{humans['new_passive']['n']}.",
        "",
        f"The operational signed-origin result detects delegation in {hard['new_full']['actor_automation']}/{hard['new_full']['n']} hard-mode cases. This is credential evidence, not a passive actor gain or proof of script versus LLM identity.",
        "",
        "The unchanged simulator shares the passive event distribution between benign hard-mode agents and human proxies. No independent producer signal is present. The actor operating curves in the analysis show the cost of lowering the automation threshold. No threshold is changed for this study.",
        "",
        "## Verified goals and policy controls",
        "",
        f"With verified goals, old and new LLM detection is {llm['parent_goal']['tp']}/{llm['parent_goal']['compromised']} and {llm['new_goal']['tp']}/{llm['new_goal']['compromised']}. False flags are {llm['parent_goal']['fp']} and {llm['new_goal']['fp']}. These use independent goal evidence and do not count as passive gains.",
        "",
        f"Required legitimate initial reviews are {before['legitimate_actions']['step_up']} before and {after['legitimate_actions']['step_up']} after, among {after['legitimate']} legitimate test records. There are {after['legitimate_actions']['block']} legitimate blocks and {after['legitimate_actions']['hold']} holds under the operational policy.",
        "",
        f"The fixed-new-weight v0.4 counterfactual gives {legacy['legitimate_actions']['step_up']} reviews, {legacy['legitimate_actions']['block']} legitimate blocks and {legacy['legitimate_actions']['hold']} holds. It is a policy control. This study does not adopt it or turn unavailable intent evidence into an automatic allow.",
        "",
        "## Approval lifecycle fix",
        "",
        "A paired live fixture uses the same active v13 weights in the previous and revised code. After an exact payment is approved and rescored, the previous code needs two approval events in total. The revised code needs one. Both code versions block the malicious fixture. A browser check reaches a receipt through Confirm transfer with one existing approval event.",
        "",
        "This removes repeat approvals. Initial review classifications stay unchanged. The retained approval binds the exact digest, authority state, model, policy, and original expiry. Rescoring cannot renew it. Changed bindings require a new approval. Execution still checks funds, authority, replay, digest, and idempotency. This is a local mock principal workflow, not production authentication.",
        "",
        "## Exploratory stress and old-miss replay",
        "",
        f"The frozen candidate recovers {replay['recovered']} of the 22 previously inspected v14 misses and still misses {replay['still_missed']}. It loses {replay['lost_previous_detections']} of the old {replay['previous_detections']} detections. This is a secondary replay after selection, not the fresh accuracy estimate.",
        "",
        f"Timing-equalized LLM stress: `{stress['llm']['timing_equalized']}`. This is a counterfactual input test, not additional collected sessions. Changed invoice and producer claims preserve all {stress['producer_claim_and_invoice_invariance_sessions']} passive predictions.",
        "",
        "## Verification and deployment",
        "",
        "Training reproduces exactly with the test and lineage files absent. Calibration and selection remain separate. All unsupported risk scores equal the active parent. The collection record retains failed attempts without replacement and verifies prior artifacts and source snapshots.",
        "",
        *promotion["reason"],
        "",
        "Read [the analysis](behaviour-analysis.json), [collection evidence](collection-evidence.json), [model selection](../../artifacts/passive-sequence-20261130-v15/selection.json), and [the evidence packet](study-evidence.json).",
        "",
    ]
    (out / "interpretation.md").write_text("\n".join(lines))
    fig, axes = plt.subplots(2, 3, figsize=(16, 9), layout="constrained")
    keys = ["parent_passive", "summary_control", "new_passive"]
    labels = ["Active v13", "Summary control", "Candidate"]
    colors = ["#8892a1", "#bfa267", "#1e675d"]
    for ax, field, title, denominator in [
        (axes[0, 0], "tp", "LLM compromises detected at 0.5", new["compromised"]),
        (axes[0, 1], "fp", "Legitimate LLM false flags", new["legitimate"]),
    ]:
        bars = ax.bar(labels, [llm[k][field] for k in keys], color=colors)
        ax.bar_label(bars)
        ax.set(
            title=title, ylabel=f"Sessions (of {denominator})", ylim=(0, max(1, denominator) * 1.15)
        )
    ax = axes[0, 2]
    bars = ax.bar(
        labels,
        [sum(llm[k]["raw_legitimate_actions"][x] for x in ["hold", "block"]) for k in keys],
        color=colors,
    )
    ax.bar_label(bars)
    ax.set(
        title="Raw legitimate LLM holds + blocks",
        ylabel=f"Sessions (of {new['legitimate']})",
        ylim=(0, new["legitimate"] * 1.15),
    )
    ax = axes[1, 0]
    bars = ax.bar(
        ["Hard: old", "Hard: new", "Human FP: old", "Human FP: new"],
        [hard[k]["actor_automation"] for k in ["parent_passive", "new_passive"]]
        + [humans[k]["actor_automation"] for k in ["parent_passive", "new_passive"]],
        color=[colors[0], colors[2], colors[0], colors[2]],
    )
    ax.bar_label(bars)
    ax.set(
        title=f"Passive actor counts: hard n={hard['new_passive']['n']}; human n={humans['new_passive']['n']}",
        ylabel="Sessions",
    )
    ax = axes[1, 1]
    bars = ax.bar(
        ["Active v13", "Candidate"],
        [before["legitimate_actions"]["step_up"], after["legitimate_actions"]["step_up"]],
        color=[colors[0], colors[2]],
    )
    ax.bar_label(bars)
    ax.set(
        title="Initial legitimate review classifications",
        ylabel=f"Sessions (of {after['legitimate']})",
        ylim=(0, after["legitimate"] * 1.15),
    )
    ax = axes[1, 2]
    bars = ax.bar(["Previous code", "Retention fix"], [2, 1], color=[colors[0], colors[2]])
    ax.bar_label(bars)
    ax.set(
        title="Approval → rescore → execution fixture",
        ylabel="Explicit approvals per payment",
        ylim=(0, 2.5),
    )
    ax.text(0.5, 0.6, "Same v13 weights; workflow change", transform=ax.transAxes, ha="center")
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(axis="x", labelrotation=12)
    title = (
        "Candidate promoted"
        if promotion["decision"] == "promote_candidate"
        else "Candidate not promoted; active v13 retained"
    )
    fig.suptitle(f"Antonlayer • fresh frozen v15 • {title}", fontsize=17)
    fig.savefig(out / "improvements.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
