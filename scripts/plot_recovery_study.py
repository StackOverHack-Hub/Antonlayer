"""Plot passive model changes separately from origin and explicit confirmation actions."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-recovery-20261130-v14"


def main(filename="improvements.png", rejected=False):
    out = ROOT / "reports" / RUN
    assert not (out / filename).exists()
    v = json.loads((out / "behaviour-analysis.json").read_text())
    llm = v["comparison"]["observed_llm"]
    keys = ["v13_refit", "parent_passive", "old_head_floor", "passive_refit", "new_passive"]
    labels = ["Old refit", "Old served", "Old head + floor", "New head alone", "Guarded candidate"]
    colors = ["#a5aab4", "#747f91", "#aaa079", "#a9c8c2", "#195c53"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for ax, field, title, total in [
        (
            axes[0, 0],
            "tp",
            "Local LLM compromises detected at 0.5",
            llm["new_passive"]["compromised"],
        ),
        (
            axes[0, 1],
            "fp",
            "Local LLM legitimate false risk flags",
            llm["new_passive"]["legitimate"],
        ),
    ]:
        bars = ax.bar(labels, [llm[k][field] for k in keys], color=colors)
        ax.bar_label(bars)
        ax.set(title=title, ylabel=f"Sessions (of {total})", ylim=(0, max(total, 1) * 1.18))
        ax.tick_params(axis="x", labelrotation=18)
    c = v["comparison"]["hard_benign"]
    bars = axes[1, 0].bar(
        ["Old passive", "New passive", "Old signed origin", "New signed origin"],
        [
            c[k]["actor_automation"]
            for k in ["parent_passive", "new_passive", "parent_full", "new_full"]
        ],
        color=["#747f91", "#195c53", "#d5bf92", "#bd9b5b"],
    )
    axes[1, 0].bar_label(bars)
    axes[1, 0].set(
        title="Benign hard-mode automation estimates",
        ylabel=f"Sessions (of {c['new_passive']['n']})",
        ylim=(0, max(c["new_passive"]["n"], 1) * 1.18),
    )
    axes[1, 0].tick_params(axis="x", labelrotation=18)
    bars = axes[1, 1].bar(
        ["Previous step-up UI", "Combined explicit confirmation"],
        [2, 1],
        color=["#a5aab4", "#195c53"],
    )
    axes[1, 1].bar_label(bars)
    axes[1, 1].set(
        title="Explicit actions after reviewing one step-up payment",
        ylabel="Principal actions",
        ylim=(0, 2.4),
    )
    axes[1, 1].text(
        0.5,
        0.5,
        "Required reviews and authority checks remain",
        transform=axes[1, 1].transAxes,
        ha="center",
        fontsize=10,
    )
    fig.suptitle("Antonlayer: fresh frozen test • passive scores, actor limits and confirmation UX")
    fig.supxlabel(
        "Parent-floor ensembling is a model change. Signed origin and confirmation actions are separate. No consented humans.",
        fontsize=10,
    )
    if rejected:
        fig.suptitle("Antonlayer: evaluated candidate not promoted • active model retained")
    fig.savefig(out / filename, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
