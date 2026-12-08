"""Figure 5: ten MLP Bot targets, twelve sender-side features in raw units: original x (α), M1 result (β), M1F result (γ).

Targets: 5th, 15th, ..., 95th percentile of d(M1F, x) - d(M1, x) among the MLP Bot targets of Figure 4(a)
(selection and values made by prepare/p3_bot_10targets.py). Panels whose values span more than two orders of
magnitude use a log y-axis. Also prints the Section 5.4 numbers on Fwd IAT Min from inputs/bot_feature_abs_change.csv.
Input: inputs/bot_10targets_mlp_values.csv, inputs/bot_feature_abs_change.csv.
Output: outputs/fig5_bot_10targets_mlp.{png,pdf,svg}.
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from paths import FEATS, INPUTS, OUTPUTS, UNIT
from figstyle import PALETTE, save, use_style

STYLE = {"α original x": dict(marker="D", color="black", ms=2.8, lw=0.8, ls="-"),
         "β M1": dict(marker="o", color="#8C8C8C", ms=2.8, lw=0.8, ls="--"),
         "γ M1F": dict(marker="s", color=PALETTE["blue"], ms=2.6, lw=0.8, ls="-")}

use_style()
V = pd.read_csv(INPUTS / "bot_10targets_mlp_values.csv")
fig, axes = plt.subplots(3, 4, figsize=(7.0, 0.92 * 3 + 0.32), sharex=True)
x = np.arange(1, 11)
for ax, n in zip(axes.flat, FEATS):
    for lab, st in STYLE.items():
        v = V[V.series == lab].sort_values("sample")[n].to_numpy()
        ax.plot(x, v, **st, label=lab, zorder=3 if lab.startswith("γ") else 2)
    allv = V[n].to_numpy()
    pos = allv[allv > 0]
    if len(pos) and allv.min() > 0 and allv.max() / pos.min() > 100:
        ax.set_yscale("log")
    ax.set_title(f"{n} ({UNIT.get(n, 'count')})", fontsize=6.5, pad=2)
    ax.tick_params(labelsize=5.5, length=2)
    ax.set_xticks(x)
    ax.grid(axis="y", lw=0.3, alpha=0.5)
for ax in axes[-1]:
    ax.set_xlabel("Bot target (1–10)", fontsize=6)
for ax in axes[:, 0]:
    ax.set_ylabel("value", fontsize=6)
handles = [Line2D([], [], **st, label=lab) for lab, st in STYLE.items()]
fig.legend(handles=handles, loc="upper center", ncol=3, fontsize=6.5, frameon=False, bbox_to_anchor=(0.5, 1.0))
fig.subplots_adjust(left=0.07, right=0.99, top=0.89, bottom=0.12, wspace=0.38, hspace=0.62)
save(fig, str(OUTPUTS / "fig5_bot_10targets_mlp"), formats=("png", "pdf", "svg"))

C = pd.read_csv(INPUTS / "bot_feature_abs_change.csv").set_index("feature")
r = C.loc["Fwd IAT Min"]
print(f"Fwd IAT Min |x' - x| (MLP, insider-median, fold mean): M1 {r['MLP M1 mean']:.1f} μs, M1F {r['MLP M1F mean']:.1f} μs")
