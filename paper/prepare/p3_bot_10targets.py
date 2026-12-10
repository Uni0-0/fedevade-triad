"""inputs/bot_10targets_mlp_selection.csv and bot_10targets_mlp_values.csv: the ten Bot targets of Figure 4.

Selection rule (fixed before plotting): MLP Bot targets in m1_m1f_v_pairs_l2.csv (one row per (fold, target),
distance averaged over insiders) sorted by d(M1F, x) - d(M1, x); the targets at the 5th, 15th, ..., 95th percentiles.
Values (12 sender-side features, raw units) come from the first insider (lowest index) of that fold holding the pair:
original x (α), M1 stop point (β), M1F stop point (γ).
Reads: inputs/m1_m1f_v_pairs_l2.csv (run p1 first) and WORK/results/s8_fedevade_triad/cells/<cell>_samples.npz.
"""
import numpy as np
import pandas as pd

from _common import out_dir
from paths import CELLS, FEATS, INPUTS, cell

KIND = "mlp"
P = pd.read_csv(INPUTS / "m1_m1f_v_pairs_l2.csv")
P = P[(P.kind == KIND) & (P.attack == "Bot")]
T = P.groupby(["fold", "tid"])[["M1", "M1F"]].mean().reset_index()
T["diff"] = T.M1F - T.M1
T = T.sort_values("diff").reset_index(drop=True)
idx = [int(round(q * (len(T) - 1))) for q in np.arange(0.05, 1.0, 0.10)]
S = T.iloc[idx].reset_index(drop=True)
first = P.sort_values("client").groupby(["fold", "tid"])["client"].first()
S["client"] = [int(first[(f, t)]) for f, t in zip(S.fold, S.tid)]

rows = []
for i, r in S.iterrows():
    z = np.load(CELLS / f"{cell(KIND, int(r.fold), int(r.client))}_samples.npz", allow_pickle=True)
    names = list(z["feat"])
    ix = [names.index(n) for n in FEATS]
    for meth, lab in (("M1", "β M1"), ("M1F", "γ M1F")):
        j = np.flatnonzero((z["attack"] == "Bot") & (z["method"] == meth) & (z["tid"] == r.tid))[0]
        if meth == "M1":
            rows.append({"sample": i + 1, "series": "α original x", **dict(zip(FEATS, z["X0"][j][ix]))})
        rows.append({"sample": i + 1, "series": lab, **dict(zip(FEATS, z["XA"][j][ix]))})
d = out_dir()
S.to_csv(d / f"bot_10targets_{KIND}_selection.csv", index=False)
pd.DataFrame(rows).to_csv(d / f"bot_10targets_{KIND}_values.csv", index=False)
print("targets in pool:", len(T))
print(S.to_string(index=False))
