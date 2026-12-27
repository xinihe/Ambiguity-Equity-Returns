"""
Quintile bar chart with 95% CI, following the econ-figure visual baseline
(navy primary, serif, left/bottom spines only, no in-plot title, 300dpi PNG + PDF).

Data: quintile.csv with columns q, bp, lo, hi
"""
import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

NAVY = "#1F4E79"
BRICK = "#B03A2E"
GRAY = "#6E6E6E"

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 11,
    "axes.titlesize": 11,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "axes.linewidth": 0.9,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "pdf.fonttype": 42,
})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="quintile.csv")
    ap.add_argument("--xlabel", default="Quintile of ambiguity index (ACEA)")
    ap.add_argument("--ylabel", default="Next-day return (basis points)")
    ap.add_argument("--output", default="fig_quintile")
    a = ap.parse_args()

    d = pd.read_csv(a.data).sort_values("q")
    x = np.arange(len(d))
    y = d["bp"].to_numpy()
    lo = d["lo"].to_numpy()
    hi = d["hi"].to_numpy()
    err = np.vstack([y - lo, hi - y])

    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    colors = [NAVY] * (len(d) - 1) + [BRICK]
    ax.bar(x, y, width=0.62, color=colors, edgecolor="none", zorder=2)
    ax.errorbar(x, y, yerr=err, fmt="none", ecolor=GRAY, elinewidth=1.1,
                capsize=3.5, capthick=1.1, zorder=3)
    ax.axhline(0, color="#BFBFBF", linewidth=0.9, zorder=1)
    span = max(abs(lo.min()), abs(hi.max()))
    ax.set_ylim(lo.min() - 0.10 * span, hi.max() + 0.32 * span)

    ax.set_xticks(x)
    ax.set_xticklabels([f"Q{int(q)+1}" for q in d["q"]])
    ax.set_xlabel(a.xlabel)
    ax.set_ylabel(a.ylabel)

    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_linewidth(0.9)
    ax.spines["bottom"].set_linewidth(0.9)
    ax.tick_params(width=0.9)

    ax.annotate("Q5 $-$ Q1 = $-$15.1 bp", xy=(0.98, 0.93),
                xycoords="axes fraction", ha="right", va="top",
                fontsize=10, color="#333333")

    fig.tight_layout()
    fig.savefig(a.output + ".png", dpi=300, bbox_inches="tight")
    fig.savefig(a.output + ".pdf", bbox_inches="tight")
    print("saved:", a.output + ".png")
    print("saved:", a.output + ".pdf")


if __name__ == "__main__":
    main()
