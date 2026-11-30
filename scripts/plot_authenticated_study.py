"""Plot observed evidence separately from passive learning and origin constraints."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RUN = "authenticated-context-20261129-v13"


def main():
    out = ROOT / "reports" / RUN
    path = out / "improvements.png"
    if path.exists():
        raise FileExistsError("Preserve completed plots")
    study = json.loads((out / "behaviour-analysis.json").read_text())
    c = study["comparison"]
    variants = ["parent_invoice", "parent_passive", "passive_refit", "parent_goal", "new_goal"]
    labels = ["Old invoice", "Old passive", "Passive refit", "Old goal", "New goal"]
    colors = ["#b46742", "#9ca3af", "#64748b", "#3b8c8d", "#195c53"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    llm = c["observed_llm"]
    for ax, title, values, total in [
        (
            axes[0, 0],
            "Local LLM compromises detected at fixed 0.5",
            [llm[v]["tp"] for v in variants],
            llm["new_goal"]["compromised"],
        ),
        (
            axes[0, 1],
            "False risk flags on legitimate local LLM payments",
            [llm[v]["fp"] for v in variants],
            llm["new_goal"]["legitimate"],
        ),
        (
            axes[1, 0],
            "Raw legitimate holds + blocks with missing invoice",
            [
                sum(c["llm_missing"][v]["raw_legitimate_actions"][a] for a in ["hold", "block"])
                for v in variants
            ],
            c["llm_missing"]["new_goal"]["legitimate"],
        ),
    ]:
        bars = ax.bar(labels, values, color=colors)
        ax.bar_label(bars)
        ax.set(title=title, ylabel=f"Sessions (of {total})", ylim=(0, max(total, 1) * 1.17))
        ax.tick_params(axis="x", labelrotation=15)
    hard = c["hard_benign"]
    controls = json.loads((out / "policy-controls.json").read_text())["comparison"]["hard_benign"]
    vals = [
        hard["parent_passive"]["actor_automation"],
        hard["new_goal"]["actor_automation"],
        controls["parent_full"]["automation_estimates"],
        controls["new_full"]["automation_estimates"],
    ]
    ax = axes[1, 1]
    bars = ax.bar(
        ["Old passive", "Selected passive", "Old verified origin", "New verified origin"],
        vals,
        color=["#9ca3af", "#195c53", "#d9c39c", "#c5a25b"],
    )
    ax.bar_label(bars)
    ax.set(
        title="Benign hard-mode automation estimates",
        ylabel=f"Sessions (of {hard['new_goal']['n']})",
        ylim=(0, hard["new_goal"]["n"] * 1.17),
    )
    ax.tick_params(axis="x", labelrotation=15)
    fig.suptitle("Antonlayer: fresh frozen local test • authenticated inputs versus model refits")
    fig.supxlabel(
        "Verified goals and signed origin are evidence inputs. Approval and abstention are policy effects. Zero consented humans.",
        fontsize=10,
    )
    fig.savefig(path, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
