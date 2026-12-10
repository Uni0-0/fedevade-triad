"""Figure 3: Bot, distance to the original x of the M1 stop point (x-axis) vs the M1F stop point (y-axis).

One point per (fold, target) that is a indicator-retaining evasion (C1, C2, C3) under BOTH M1 and M1F, IID; the five
insiders of a fold share targets, so distances are averaged over the insiders where the pair exists. Distance = l2 in
the model-input scale (log1p + fold standardization), 12 sender-side features. Below the diagonal = M1F closer.
Also prints the numbers quoted in Section 5.4 (n targets, share with M1F closer, Wilcoxon p, rank-biserial r).
Input: inputs/m1_m1f_v_pairs_l2.csv. Output: outputs/fig3_bot_scatter.{png,pdf,svg}
and outputs/fig3_bot_scatter_targets.csv (the plotted points).
"""
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from paths import INPUTS, MODELS, OUTPUTS
from figstyle import PALETTE, save, use_style


def wilcoxon_signed_rank(d):
    """Two-sided Wilcoxon signed-rank test, normal approximation with tie and continuity correction
    (zeros dropped). Returns n, p, matched-pairs rank-biserial r (negative = M1F closer). Use for n >= 20."""
    d = np.asarray(d, float)
    d = d[d != 0]
    n = len(d)
    r = pd.Series(np.abs(d)).rank().to_numpy()
    wp, wm = r[d > 0].sum(), r[d < 0].sum()
    _, cnt = np.unique(np.abs(d), return_counts=True)
    var = n * (n + 1) * (2 * n + 1) / 24 - (cnt ** 3 - cnt).sum() / 48
    z = (min(wp, wm) - n * (n + 1) / 4 + 0.5) / np.sqrt(var)
    return n, float(math.erfc(abs(z) / np.sqrt(2))), float((wp - wm) / (wp + wm))


use_style()
P = pd.read_csv(INPUTS / "m1_m1f_v_pairs_l2.csv")
P = P[P.attack == "Bot"]
T = P.groupby(["kind", "fold", "tid"])[["M1", "M1F"]].mean().reset_index()
T.to_csv(OUTPUTS / "fig3_bot_scatter_targets.csv", index=False)
lim = float(np.ceil(max(T.M1.max(), T.M1F.max()) * 2) / 2)
fig, axes = plt.subplots(1, 2, figsize=(3.33, 1.85), sharex=True, sharey=True)
for ax, (kind, label), letter in zip(axes, MODELS, "ab"):
    g = T[T.kind == kind]
    ax.plot([0, lim], [0, lim], color="#555555", lw=0.6, zorder=1)
    ax.scatter(g.M1, g.M1F, s=4, color=PALETTE["blue"], alpha=0.45, lw=0, zorder=2)
    below = 100 * np.mean(g.M1F < g.M1)
    n, p, rb = wilcoxon_signed_rank((g.M1F - g.M1).to_numpy())
    ptxt = "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
    ax.text(0.04, 0.96, f"{label}, n = {len(g)} targets\nM1F closer: {below:.0f}%\nWilcoxon {ptxt}, r = {rb:.2f}",
            transform=ax.transAxes, ha="left", va="top", fontsize=5.5, linespacing=1.15)
    ax.set_xlim(0, lim)
    ax.set_ylim(0, lim)
    ax.set_aspect("equal")
    ax.set_xlabel("d(M1, x)")
    ax.text(0.0, 1.04, f"({letter})", transform=ax.transAxes, ha="left", va="bottom", fontsize=7, fontweight="bold")
    print(f"{label}: n = {len(g)}, M1F closer {below:.1f}%, Wilcoxon p = {p:.2e}, r = {rb:.2f}")
axes[0].set_ylabel("d(M1F, x)")
fig.subplots_adjust(left=0.13, right=0.98, top=0.9, bottom=0.2, wspace=0.12)
save(fig, str(OUTPUTS / "fig3_bot_scatter"), formats=("png", "pdf", "svg"))
