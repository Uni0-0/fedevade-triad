"""Figure 2: evasion success rate AS = |E|/|T| and indicator retention rate RES = |V|/|E| of target point M1,
per attack, IID, (a) MLP and (b) 1D-CNN. Values = Table 3 and Table 5 "C3 passed" (fold mean ± SD of the per-fold insider mean).
Input: ../results/tables_iid.csv (written by tables.py). Output: outputs/fig2_as_res.png.
"""
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from _fig2_values import load_tables
from paths import OUTPUTS
import figstyle as st

T = load_tables()
st.use_style()
KN = {"mlp": "MLP", "cnn": "1D-CNN"}
LAB = {"DoS slowloris": "slowloris", "DoS Slowhttptest": "Slowhttptest", "DoS GoldenEye": "GoldenEye", "DoS Hulk": "Hulk"}
OR, BL = st.PALETTE["orange"], st.PALETTE["blue"]
ORD = ["Bot", "DoS slowloris", "DoS Slowhttptest", "SSH-Patator", "FTP-Patator", "DoS GoldenEye", "DDoS", "DoS Hulk", "Total (8 attacks)"]


def fmt(v):
    return "—" if v is None else (f"{v[0]:.1f}" if v[0] >= 1 or v[0] == 0 else f"{v[0]:.2g}")


fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.5), sharey=True)
h = 0.36
for ax, k in zip(axes, ("mlp", "cnn")):
    ys = []
    for i, a in enumerate(ORD):
        y = len(ORD) - 1 - i - (0.5 if a.startswith("Total") else 0)
        ys.append(y)
        for off, met, col in ((h / 2, "AS", OR), (-h / 2, "RES", BL)):
            v = T[(k, met, a, "M1")]
            if v is None:
                ax.text(1.5, y + off, "— (no evasion)", va="center", fontsize=5.5, color="#555555")
                continue
            ax.barh(y + off, v[0], height=h, color=col, xerr=v[1] if v[2] > 1 else None,
                    error_kw=dict(lw=0.6, capsize=1.5, ecolor="#333333"))
        ax.text(103, y, f"{fmt(T[(k, 'AS', a, 'M1')])} / {fmt(T[(k, 'RES', a, 'M1')])}", va="center", fontsize=5.5)
    ax.set_yticks(ys)
    ax.set_yticklabels([LAB.get(a, a) for a in ORD], fontsize=6.5)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("%")
    ax.text(0, len(ORD) - 0.35, f"({'ab'[('mlp', 'cnn').index(k)]}) {KN[k]}", fontsize=7.5, weight="bold")
    ax.text(103, len(ORD) - 0.35, "AS / RES", fontsize=5.5)
axes[0].set_ylabel("Attack")
fig.legend(handles=[Patch(color=OR, label="evasion success rate AS = |E|/|T|"),
                    Patch(color=BL, label="function retention rate RES = |V|/|E|")],
           loc="lower center", ncol=2, fontsize=6.5, frameon=False, bbox_to_anchor=(0.5, 0.0))
fig.subplots_adjust(bottom=0.25, wspace=0.42, right=0.93, top=0.94)
st.save(fig, str(OUTPUTS / "fig2_as_res"), formats=("png",))
