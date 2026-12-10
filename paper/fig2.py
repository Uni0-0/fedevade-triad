"""Figure 2: evasion success rate AS = |E|/|T| and indicator retention rate RES = |V|/|E| of target point M1,
per attack, IID, (a) MLP and (b) 1D-CNN. Values = Table 3 and Table 5 "C3 passed" (fold mean ± SD of the per-fold insider mean).
Input: ../results/tables.csv (the shipped output of tables.py; always read from results/). Output: outputs/fig2.png.
"""
import csv

import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from paths import OUTPUTS, SHIPPED
import style as st


def shown(v):
    """the value as printed in the tables: 0.0, one decimal, or two/three decimals below 0.1"""
    if v == 0:
        return 0.0
    if abs(v) >= 0.1:
        return float(f"{v:.1f}")
    return float(f"{v:.2f}") if round(v, 2) > 0 else float(f"{v:.3f}")


def load_tables():
    """{(kind, metric, attack, method): (mean, sd, n_folds) or None}; kind in mlp/cnn, metric in AS/RES."""
    out = {}
    with open(SHIPPED / "tables.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if (r["table"], r["metric"]) not in (("3", "AS"), ("S", "AS"), ("5", "RES")):
                continue
            n = int(r["nfold"] or 0)
            out[(r["model"], r["metric"], r["attack"], r["method"])] = (
                None if n == 0 else (shown(float(r["mean"])), shown(float(r["sd"])) if n > 1 else 0.0, n))
    return out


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
st.save(fig, str(OUTPUTS / "fig2"), formats=("png",))
