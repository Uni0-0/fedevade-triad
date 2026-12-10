"""inputs/m1_m1f_v_pairs_l2.csv: targets that are indicator-retaining evasions (C1, C2, C3) under BOTH M1 and M1F.

One row per (model, fold, insider, attack, target): distance to the original x of the M1 stop point (column M1) and
of the M1F stop point (column M1F). Distance = the `l2` column the search code records (Euclidean, model-input scale
= log1p + fold standardization, 12 sender-side features). Used by Figure 3 and for choosing the targets of Figure 4.
Reads: WORK/results/s8_fedevade_triad/cells/<cell>_targets.csv (IID, both models, 5 folds x 5 insiders).
"""
import pandas as pd

from _common import out_dir
from paths import CELLS, FOLDS, INSIDERS, MODELS, cell

rows = []
for kind, _ in MODELS:
    for f in FOLDS:
        for c in INSIDERS:
            t = pd.read_csv(CELLS / f"{cell(kind, f, c)}_targets.csv", usecols=["attack", "method", "tid", "true_success", "l2"])
            t = t[t.method.isin(["M1", "M1F"]) & t.true_success.astype(bool)]
            p = t.pivot_table(index=["attack", "tid"], columns="method", values="l2").dropna().reset_index()
            if p.empty:
                continue
            p["kind"], p["fold"], p["client"] = kind, f, c
            rows.append(p)
P = pd.concat(rows, ignore_index=True)
P["diff"] = P["M1F"] - P["M1"]
P.to_csv(out_dir() / "m1_m1f_v_pairs_l2.csv", index=False)
print("pairs:", len(P))
