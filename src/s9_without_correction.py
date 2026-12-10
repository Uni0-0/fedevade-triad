"""Stage s9_without_correction (RQ2): are records that only evade detection (correction off, M1N-M3N) still consistent
flows? Counts violations of the C2 consistency rules (results/s9_without_correction)."""
import json
import os

import numpy as np
import pandas as pd

from src.lib.attack import cell_name, model_ckpt
from src.lib.common import RESULTS, Checker, _write_csv
from src.lib.data import FOLDS, MAIN8, cond_name
from src.lib.models import spec_name
from src.lib.partition import TEST
from src.lib.runner import run_jobs
from src.s8_fedevade_triad import Conn, load_inputs

STAGE = "s9_without_correction"
OUT = RESULTS / STAGE
CELLS = OUT / "cells"
METHODS_N = ["M1N", "M2N", "M3N"]
SLOTS = [0, 0, 1, 1]
CELL_TIMEOUT = 12 * 3600
IID = cond_name("iid")                               # "iid"


def plan_cells(specs, K):
    cells = []
    for kind, spec in specs.items():
        for k in range(FOLDS):
            for cl in range(K):
                name = cell_name(kind, k, "iid", K, cl)
                cfg = {"env": "iid", "fold": k, "K": K, "client": cl,
                       "ckpt": str(model_ckpt(kind, spec, k, "iid", K)),
                       "out_dir": str(CELLS), "name": name, "methods": METHODS_N,
                       "part_dir": "partitions", "shared_targets": True}
                cells.append({"name": name, "cfg": cfg, "kind": kind, "fold": k, "client": cl})
    return cells


def run_cells(ck, cells, conn):
    miss = [c["cfg"]["ckpt"] for c in cells if not os.path.exists(c["cfg"]["ckpt"])]
    if not ck.eq("all cell checkpoints present (s6 K=5)", [], miss):
        return ["missing checkpoints"]
    base_all = np.isin(conn.lab, MAIN8) & conn.valid
    exp = {c["name"]: int((base_all & (conn.rs[c["fold"]] == TEST)).sum()) for c in cells}
    order = sorted(cells, key=lambda c: (-exp[c["name"]], c["name"]))
    jobs = [{"name": c["name"], "done": CELLS / f"{c['name']}_done.json", "log": CELLS / "logs" / f"{c['name']}.log",
             "args": ["-m", "src.lib.attack", json.dumps(c["cfg"])]} for c in order]
    ck.note("rq2 cells (iid only)", {"cells": len(jobs)})
    failed = run_jobs(jobs, SLOTS, CELL_TIMEOUT, retries=1, threads=8, poll_s=20)
    ck.eq(f"all {len(jobs)} cells completed", [], failed)
    return failed


def merge_and_tabulate(ck, cells):
    kind_of = {c["name"]: c["kind"] for c in cells}
    sms = []
    for c in cells:
        s = pd.read_csv(CELLS / f"{c['name']}_summary.csv", dtype={"env": str})
        s.insert(0, "cell", c["name"])
        s.insert(1, "kind", kind_of[c["name"]])
        sms.append(s)
    sm = pd.concat(sms, ignore_index=True)
    _write_csv(sm, OUT / "summary_all.csv")

    sane = sm[sm["method"].isin(METHODS_N)]
    ck.eq("no-repair methods change only the 12 sender features (inv_c2 == 0)", 0, int(sane["inv_c2"].sum()))
    ck.eq("no-repair methods keep values in range (inv_range == 0)", 0, int(sane["inv_range"].sum()))
    ck.eq("no-repair methods keep integer format (inv_c3 == 0)", 0, int(sane["inv_c3"].sum()))

    by_fold = (sane.groupby(["kind", "method", "attack", "fold"], as_index=False)[["passed", "inv_c4", "success"]].sum())
    by_fold["c2_violation_rate"] = np.where(by_fold["passed"] > 0, 100.0 * by_fold["inv_c4"] / by_fold["passed"], np.nan)
    _write_csv(by_fold, OUT / "rq2_c2_violation_by_fold.csv")

    g = by_fold.groupby(["kind", "method", "attack"], as_index=False)
    tab = g.agg(passed=("passed", "sum"), inv_c4=("inv_c4", "sum"),
                rate_mean=("c2_violation_rate", "mean"), rate_std=("c2_violation_rate", "std"))
    tab["rate_std"] = tab["rate_std"].fillna(0.0)
    _write_csv(tab, OUT / "rq2_c2_violation.csv")

    for m in METHODS_N:
        mt = tab[tab["method"] == m]
        tot_p, tot_v = int(mt["passed"].sum()), int(mt["inv_c4"].sum())
        rate = 100.0 * tot_v / tot_p if tot_p else float("nan")
        print(f"[{m}] C1 통과 {tot_p:,} | 그중 C2(특징 간 관계) 위반 {tot_v:,} = {rate:.1f}%", flush=True)
    return tab


def run():
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    CELLS.mkdir(parents=True, exist_ok=True)
    specs, K = load_inputs(ck)
    conn = Conn(ck)
    cells = plan_cells(specs, K)
    if run_cells(ck, cells, conn):
        return ck.finish()
    merge_and_tabulate(ck, cells)
    return ck.finish()


if __name__ == "__main__":
    run()
