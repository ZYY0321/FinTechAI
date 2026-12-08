"""Slide figures for the v2 deck: one palette, plain-English labels, sized for their slots."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figs")
os.makedirs(OUT, exist_ok=True)

NAVY = "#1F3A5F"
PALE = "#B7C7D9"
RED = "#A23B2C"
INK = "#222222"
MUTED = "#6B6B6B"

plt.rcParams.update({
    "font.family": "Calibri",
    "font.size": 15,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.9,
    "savefig.dpi": 250,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.08,
})


def fig_main():
    # writers ordered by answer accuracy, high to low
    names = ["gpt-6-astra", "gpt-6-sol", "claude-opus-5-5"]
    acc = [0.495, 0.455, 0.345]
    raw = [0.111, 0.033, 0.203]
    raw_ci = [(0.051, 0.172), (0.000, 0.077), (0.116, 0.304)]
    conf = [0.030, 0.022, 0.116]
    conf_ci = [(0.000, 0.071), (0.000, 0.055), (0.043, 0.203)]

    fig, ax = plt.subplots(figsize=(6.6, 4.6))
    w = 0.36
    xs = range(len(names))
    for i in xs:
        for off, val, ci, col, lab in [(-w / 2, raw[i], raw_ci[i], PALE, "Before adjudication"),
                                       (w / 2, conf[i], conf_ci[i], NAVY, "Confirmed errors only")]:
            ax.bar(i + off, val, w, color=col, label=lab if i == 0 else None, zorder=2)
            ax.errorbar(i + off, val, yerr=[[val - ci[0]], [ci[1] - val]], fmt="none",
                        ecolor=INK, elinewidth=1.1, capsize=4, zorder=3)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([f"{n}\nanswer acc. {a:.3f}" for n, a in zip(names, acc)], fontsize=13.5)
    ax.set_ylabel("Share of answer-correct paragraphs\nwith a wrong number", fontsize=14)
    ax.set_ylim(0, 0.33)
    ax.set_yticks([0, 0.1, 0.2, 0.3])
    ax.set_yticklabels(["0%", "10%", "20%", "30%"])
    ax.yaxis.grid(True, color="#E3E3E3", linewidth=0.8, zorder=0)
    ax.legend(frameon=False, loc="upper left", fontsize=13.5)
    fig.savefig(os.path.join(OUT, "main_result.png"))
    plt.close(fig)


def fig_inject():
    types = ["Arithmetic", "Scale or unit", "Period", "Line item", "Unsupported"]
    vtool = [91.7, 91.7, 100, 80.0, 100]
    rules = [0, 0, 0, 0, 0]
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    w = 0.36
    for i, (r, v) in enumerate(zip(rules, vtool)):
        ax.bar(i - w / 2, max(r, 0.6), w, color=RED, zorder=2, label="Deterministic rules" if i == 0 else None)
        ax.bar(i + w / 2, v, w, color=NAVY, zorder=2, label="Enforced recomputation" if i == 0 else None)
        ax.text(i - w / 2, 2.5, "0", ha="center", va="bottom", fontsize=13, color=RED)
        ax.text(i + w / 2, v + 2, f"{v:g}", ha="center", va="bottom", fontsize=13, color=INK)
    ax.set_xticks(range(len(types)))
    ax.set_xticklabels(types, fontsize=13.5)
    ax.set_ylabel("Injected errors detected (%)", fontsize=14)
    ax.set_ylim(0, 115)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.yaxis.grid(True, color="#E3E3E3", linewidth=0.8, zorder=0)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.13), ncol=2, fontsize=13.5)
    fig.savefig(os.path.join(OUT, "inject_recall.png"))
    plt.close(fig)


def fig_census():
    labels = ["Arithmetic", "Unsupported", "Period", "Scale or unit", "Line item"]
    right = [9, 11, 12, 3, 1]
    n = [62, 13, 13, 3, 1]
    acc = [r / k * 100 for r, k in zip(right, n)]
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    cols = [RED] + [NAVY] * 4
    ax.bar(range(5), acc, 0.58, color=cols, zorder=2)
    for i, (a, r, k) in enumerate(zip(acc, right, n)):
        ax.text(i, a + 2, f"{r} / {k}", ha="center", va="bottom", fontsize=13.5, color=INK)
    ax.set_xticks(range(5))
    ax.set_xticklabels(labels, fontsize=13.5)
    ax.set_ylabel("Flags confirmed as real errors (%)", fontsize=14)
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.yaxis.grid(True, color="#E3E3E3", linewidth=0.8, zorder=0)
    fig.savefig(os.path.join(OUT, "census_by_label.png"))
    plt.close(fig)


def fig_arith():
    cats = ["Different convention\n(base year, ratio vs. %, rounding)",
            "Computation arguable,\nnot the point of the sentence",
            "Approximation\n(“roughly”, “nearly doubled”)",
            "No change asserted\n(“remained unchanged at …”)",
            "Aggregation statement"]
    vals = [23, 14, 8, 4, 4]
    no_comp = [False, False, True, True, True]
    fig, ax = plt.subplots(figsize=(6.8, 4.4))
    ys = list(range(len(cats)))[::-1]
    for y, v, nc in zip(ys, vals, no_comp):
        ax.barh(y, v, 0.6, color=RED if nc else PALE, zorder=2)
        ax.text(v + 0.5, y, str(v), va="center", fontsize=14, color=INK)
    ax.set_yticks(ys)
    ax.set_yticklabels(cats, fontsize=13)
    ax.set_xlim(0, 27)
    ax.set_xlabel("Incorrect arithmetic flags (n = 53)", fontsize=14)
    ax.xaxis.grid(True, color="#E3E3E3", linewidth=0.8, zorder=0)
    fig.savefig(os.path.join(OUT, "arith_false_flags.png"))
    plt.close(fig)


if __name__ == "__main__":
    fig_main()
    fig_inject()
    fig_census()
    fig_arith()
    print("figures written to", OUT)
