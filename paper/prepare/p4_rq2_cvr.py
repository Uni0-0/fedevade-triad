"""inputs/rq2_cvr_iid.csv: Table 5, constraint violation rate CVR = |P minus E| / |P| of the no-repair search (M1N~M3N).

Paper aggregation (same as Tables 3-4): per cell (model x fold x insider) rate = inv_c4 / passed, where passed = samples
that passed C1 and inv_c4 = those breaking an inter-feature rule; cells with passed = 0 are dropped -> mean over the
insiders of a fold -> mean ± sample SD over folds (n_folds = folds with a value). "Total" sums the eight attacks' counts
per cell before taking the rate. The passed / inv_c4 columns are raw totals over all cells (reference only).
Note: RESULTS/sup_rq2/rq2_c2_violation.csv pools insiders before the rate and is NOT the paper's number.
Reads: RESULTS/sup_rq2/summary_all.csv.
"""
import pandas as pd

from _common import out_dir
from paths import ATTACKS, RQ2

S = pd.read_csv(RQ2 / "summary_all.csv", usecols=["kind", "env", "fold", "client", "attack", "method", "passed", "inv_c4"])
S = S[(S.env == "iid") & S.attack.isin(ATTACKS)].drop(columns="env")
tot = S.groupby(["kind", "fold", "client", "method"], as_index=False)[["passed", "inv_c4"]].sum().assign(attack="Total")
S = pd.concat([S, tot], ignore_index=True)
c = S[S.passed > 0].assign(rate=lambda d: 100 * d.inv_c4 / d.passed)
fold = c.groupby(["kind", "method", "attack", "fold"]).rate.mean().reset_index()
out = fold.groupby(["kind", "method", "attack"]).rate.agg(CVR_mean="mean", CVR_sd="std", n_folds="size").reset_index()
out = S.groupby(["kind", "method", "attack"])[["passed", "inv_c4"]].sum().reset_index().merge(out, how="left")   # keep empty rows ('—')
out["n_folds"] = out.n_folds.fillna(0).astype(int)
out["CVR_sd"] = out.CVR_sd.fillna(0.0)                     # SD undefined for 0-1 folds; written as 0 (not shown in tables)
out = out[["kind", "method", "attack", "CVR_mean", "CVR_sd", "n_folds", "passed", "inv_c4"]]
out.to_csv(out_dir() / "rq2_cvr_iid.csv", index=False)
print(out[out.attack == "Total"].to_string(index=False))
