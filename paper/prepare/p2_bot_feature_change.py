"""inputs/bot_feature_abs_change.csv: per-feature change |x' - x| (raw units) of Bot, M1 vs M1F.

Same target set as p1 (Bot targets that are indicator-retaining evasions under both M1 and M1F).
Aggregation: per cell, median |x' - x| per feature -> mean over insiders of a fold -> mean ± SD over folds.
Gives the numbers in Section 5.4 ("Fwd IAT Min: M1 509.9 μs, M1F 13.3 μs", MLP).
Reads: WORK/results/s8_fedevade_triad/cells/<cell>_targets.csv and <cell>_samples.npz.
"""
import numpy as np
import pandas as pd

from _common import out_dir
from paths import CELLS, FEATS, FOLDS, INSIDERS, MODELS, UNIT, cell

feat = []
for kind, _ in MODELS:
    for f in FOLDS:
        for c in INSIDERS:
            stem = cell(kind, f, c)
            t = pd.read_csv(CELLS / f"{stem}_targets.csv", usecols=["attack", "method", "tid", "true_success", "l2"])
            t = t[t.method.isin(["M1", "M1F"]) & t.true_success.astype(bool)]
            p = t.pivot_table(index=["attack", "tid"], columns="method", values="l2").dropna().reset_index()
            bot = p.loc[p.attack == "Bot", "tid"].to_numpy() if not p.empty else []
            if len(bot) == 0:
                continue
            z = np.load(CELLS / f"{stem}_samples.npz", allow_pickle=True)
            names = list(z["feat"])
            ix = [names.index(n) for n in FEATS]
            for meth in ("M1", "M1F"):
                sel = (z["attack"] == "Bot") & (z["method"] == meth) & np.isin(z["tid"], bot)
                d = np.abs(z["XA"][sel][:, ix] - z["X0"][sel][:, ix])
                row = {"kind": kind, "fold": f, "client": c, "method": meth, "n": int(sel.sum())}
                row.update({n: float(np.median(d[:, k])) for k, n in enumerate(FEATS)})
                feat.append(row)
F = pd.DataFrame(feat)
rows = []
for n in FEATS:
    r = {"feature": n, "unit": UNIT.get(n, "count")}
    for kind, label in MODELS:
        for meth in ("M1", "M1F"):
            fold = F[(F.kind == kind) & (F.method == meth)].groupby("fold")[n].mean()
            r[f"{label} {meth} mean"], r[f"{label} {meth} sd"], r[f"{label} n_folds"] = fold.mean(), fold.std(ddof=1), len(fold)
    rows.append(r)
T = pd.DataFrame(rows)
T.to_csv(out_dir() / "bot_feature_abs_change.csv", index=False)
print(T[["feature", "MLP M1 mean", "MLP M1F mean"]].to_string(index=False))
