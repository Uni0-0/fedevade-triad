"""Extra figure, not in the paper: AS (dashed, open circle) and RES (solid, square) of M1 vs M1F for Bot, slowloris, Slowhttptest and
SSH-Patator, IID, MLP (top) and 1D-CNN (bottom). Values = the AS and RES summary (same values as Tables 3 and 5).
Input: inputs/result_tables_iid.md. Output: outputs/extra_m1_m1f.{png,pdf,svg}.
"""
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from _tables import load_tables
from paths import OUTPUTS
import figstyle as st

T = load_tables()
st.use_style()
KN = {"mlp": "MLP", "cnn": "1D-CNN"}
LAB = {"DoS slowloris": "slowloris", "DoS Slowhttptest": "Slowhttptest"}
OR, BL = st.PALETTE["orange"], st.PALETTE["blue"]
cases = ["Bot", "DoS slowloris", "DoS Slowhttptest", "SSH-Patator"]

fig, axes = plt.subplots(2, 4, figsize=(7.0, 2.9), sharey=True)
for r, k in enumerate(("mlp", "cnn")):
    for c, a in enumerate(cases):
        ax = axes[r, c]
        for met, col, ls, mk in (("AS", OR, "--", "o"), ("RES", BL, "-", "s")):
            vals = [T[(k, met, a, m)] for m in ("M1", "M1F")]
            xs = [i for i, v in enumerate(vals) if v is not None]
            if not xs:
                continue
            ax.errorbar(xs, [vals[i][0] for i in xs], yerr=[vals[i][1] for i in xs], color=col, ls=ls, marker=mk,
                        mfc="white" if mk == "o" else col, capsize=2, lw=1.1, ms=3.5)
            for i in xs:
                other = T[(k, "RES" if met == "AS" else "AS", a, ["M1", "M1F"][i])]
                above = other is None or vals[i][0] >= other[0] or vals[i][0] < 15
                ax.annotate(f"{vals[i][0]:.1f}", (i, vals[i][0]), xytext=(-7 if i == 0 else 7, 5 if above else -6),
                            textcoords="offset points", ha="right" if i == 0 else "left",
                            va="bottom" if above else "top", fontsize=5.5, color=col)
        ax.set_xlim(-0.6, 1.6)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["M1", "M1F"], fontsize=6.5)
        ax.set_ylim(-6, 122)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.text(0.5, 1.02, f"{KN[k]} · {LAB.get(a, a)}", transform=ax.transAxes, ha="center", fontsize=6.5)
        if c == 0:
            ax.set_ylabel("%")
fig.legend(handles=[Line2D([], [], color=OR, ls="--", marker="o", mfc="white", label="evasion success rate AS"),
                    Line2D([], [], color=BL, ls="-", marker="s", label="function retention rate RES")],
           loc="lower center", ncol=2, fontsize=6.5, frameon=False)
fig.subplots_adjust(hspace=0.6, wspace=0.25, bottom=0.16, top=0.93)
st.save(fig, str(OUTPUTS / "extra_m1_m1f"), formats=("png", "pdf", "svg"))
