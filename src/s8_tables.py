"""Stage s8: main FedEvade search and TRIAD judgments over all cells, and the summary tables (results/s8)."""
import json

import numpy as np
import pandas as pd

from src.lib.attack import CONSTRAINED, cell_name, model_ckpt
from src.lib.common import REPO, RESULTS, Checker, _write_csv
from src.lib.data import CONDITIONS, FOLDS, MAIN8, cond_name, load_meta, load_partition
from src.lib.models import spec_name
from src.lib.partition import TEST, connection_table
from src.lib.runner import run_jobs

class Conn:

    def __init__(self, ck):

        meta = load_meta()

        self.lab = meta["Label"].to_numpy()
        self.valid = meta["valid"].to_numpy().astype(bool)
        self.y = meta["y"].to_numpy()

        self.rs = {k: meta[f"split_f{k}"].to_numpy() for k in range(FOLDS)}

        conn = connection_table(meta[["Flow ID", "Label"]])
        self.row_conn = conn.index.get_indexer(meta["Flow ID"])
        self.conn_label = conn["rep_label"].to_numpy()
        self.n_conn = len(conn)

        del meta

        ck.true("every row mapped to a connection", bool((self.row_conn >= 0).all()))

        self.conn_split = {}
        bad = []
        for k in range(FOLDS):
            s = np.full(self.n_conn, -1, dtype=np.int8)
            s[self.row_conn] = self.rs[k]
            if not (s[self.row_conn] == self.rs[k]).all() or (s < 0).any():
                bad.append(k)
            self.conn_split[k] = s
        ck.eq("split is connection-level in every fold (S2 rule)", [], bad)


def load_inputs(ck):
    sel = json.loads((RESULTS / "s4" / "selected.json").read_text(encoding="utf-8"))
    specs = sel["specs"]                                # {"mlp": {...}, "cnn": {...}}
    K = int(json.loads((RESULTS / "s6" / "selected_K.json").read_text(encoding="utf-8"))["K"])
    ck.note("both models and K (inputs)", {k: spec_name(v) for k, v in specs.items()} | {"K": K})
    return specs, K


STAGE = "s8"
OUT = RESULTS / STAGE
CELLS = OUT / "cells"
SLOTS = [0, 0, 1, 1]
CELL_TIMEOUT = 12 * 3600
MAIN_METHODS = ["M1", "M2", "M3", "M1F", "M2F", "M3F"]
RUN_METHODS = MAIN_METHODS + ["M4", "M5"]
CONS = [m for m in RUN_METHODS if CONSTRAINED[m]]
TABLE_DIR = OUT / "tables"
V4_SUMMARY = REPO / "configs" / "v4_s8_summary_all.csv"
ENV_NAMES = [cond_name(c) for c in CONDITIONS]           # ["iid","a1.0","a0.5","a0.1"]


def plan_cells_s10(specs, K):
    cells = []
    for kind, spec in specs.items():
        for c in CONDITIONS:
            for k in range(FOLDS):
                for cl in range(K):
                    name = cell_name(kind, k, c, K, cl)
                    cfg = {"env": c, "fold": k, "K": K, "client": cl, "ckpt": str(model_ckpt(kind, spec, k, c, K)),
                           "out_dir": str(CELLS), "name": name, "methods": RUN_METHODS, "part_dir": "partitions",
                           "shared_targets": True}
                    cells.append({"name": name, "cfg": cfg, "kind": kind, "fold": k, "cond": c, "client": cl})
        for k in range(FOLDS):
            name = cell_name(kind, k, "central", K, 0)
            cfg = {"env": "central", "fold": k, "K": 1, "client": 0, "ckpt": str(model_ckpt(kind, spec, k, "central", K)),
                   "out_dir": str(CELLS), "name": name, "methods": RUN_METHODS, "part_dir": "partitions",
                   "shared_targets": True}
            cells.append({"name": name, "cfg": cfg, "kind": kind, "fold": k, "cond": "central", "client": 0})
    return cells


def run_cells(ck, cells, conn, K):
    miss = [c["cfg"]["ckpt"] for c in cells if not __import__("os").path.exists(c["cfg"]["ckpt"])]
    if not ck.eq("all cell checkpoints present (S4 central + S5 K=5 x 4 conditions)", [], miss):
        return ["missing checkpoints"]
    base_all = np.isin(conn.lab, MAIN8) & conn.valid
    exp = {}
    for c in cells:
        if c["cond"] == "central":
            exp[c["name"]] = 1 << 30
            continue
        exp[c["name"]] = int((base_all & (conn.rs[c["fold"]] == TEST)).sum())
    order = sorted(cells, key=lambda c: (-exp[c["name"]], c["name"]))
    jobs = [{"name": c["name"], "done": CELLS / f"{c['name']}_done.json", "log": CELLS / "logs" / f"{c['name']}.log",
             "args": ["-m", "src.lib.attack", json.dumps(c["cfg"])]} for c in order]
    ck.note("attack cells: total / FL target candidates / FL insiders with 0 candidates",
            {"cells": len(jobs), "fl_target_candidates": int(sum(v for v in exp.values() if v < (1 << 30))),
             "fl_zero_candidate_cells": int(sum(v == 0 for v in exp.values()))})
    failed = run_jobs(jobs, SLOTS, CELL_TIMEOUT, retries=1, threads=8, poll_s=20)
    ck.eq(f"all {len(jobs)} cells completed (done file)", [], failed)
    return failed


def merge_cells_s10(ck, cells, out_dir):
    names = [c["name"] for c in cells]
    kind_of = {c["name"]: c["kind"] for c in cells}
    cj = {n: json.loads((CELLS / f"{n}_cell.json").read_text(encoding="utf-8")) for n in names}
    sms = []
    for n in names:
        s = pd.read_csv(CELLS / f"{n}_summary.csv", dtype={"env": str})
        s.insert(0, "cell", n)
        s.insert(1, "kind", kind_of[n])
        sms.append(s)
    sm = pd.concat(sms, ignore_index=True)
    _write_csv(sm, out_dir / "summary_all.csv")

    nrows = sm.groupby("cell").size()
    bad_rows = [n for n in names if int(nrows.get(n, 0)) != len(MAIN8) * len(cj[n]["methods"])]
    ck.eq("summary rows per cell = 8 attacks x methods", [], bad_rows)
    c = sm[sm["method"].isin(CONS)]
    ck.eq("invalid (passed & ~rules), main / strict", [0, 0],
          [int(c["invalid"].sum()), int(c["invalid_strict"].sum())])
    ck.eq("tabularbench agree == main-passed points (constrained)",
          int(c["passed"].sum()), int(c["tb_agree"].sum()))
    ck.eq("true_success <= success, main / strict", [0, 0],
          [int((sm["true_success"] > sm["success"]).sum()), int((sm["true_success_strict"] > sm["success_strict"]).sum())])
    return sm


def regression_check(ck, sm):
    ck.note("regression vs v4 disabled (v6 shared-target design differs from v4/v5 by design)", "disabled")
    return
    if not V4_SUMMARY.exists():
        ck.note("regression vs v4 skipped (no configs/v4_s8_summary_all.csv)", str(V4_SUMMARY))
        return
    keys = ["env", "fold", "client", "attack", "method"]
    vals = ["caught", "success", "true_success"]
    conds, methods = ["iid", "a0.5", "a0.1"], ["M1", "M2", "M2F", "M3"]
    v4 = pd.read_csv(V4_SUMMARY, dtype={"env": str})
    pick = lambda d: d[d["env"].isin(conds) & d["method"].isin(methods)][keys + vals].sort_values(keys).reset_index(drop=True)
    a, b = pick(sm), pick(v4)
    ck.eq("regression: same (env,fold,client,attack,method) rows vs v4", len(b), len(a))
    if len(a) == len(b):
        same = a.merge(b, on=keys, suffixes=("", "_v4"))
        diff = same[(same[vals].values != same[[f"{v}_v4" for v in vals]].values).any(axis=1)]
        ck.eq("regression: caught/success/true_success identical to v4 (reused 3 conds, old 4 methods)",
              0, len(diff))


def _per_attack(sm):
    d = sm[sm["env"].isin(ENV_NAMES) & sm["method"].isin(MAIN_METHODS)].copy()
    g = d.rename(columns={"caught": "T", "success": "E", "true_success": "V"})
    g = g[["kind", "env", "method", "fold", "client", "attack", "T", "E", "V"]].copy()
    g["AS"] = np.where(g["T"] > 0, g["E"] / g["T"] * 100, 0.0)
    g["RES"] = np.where(g["E"] > 0, g["V"] / g["E"] * 100, 0.0)
    return g


def _cell_TEV(sm):
    d = sm[sm["env"].isin(ENV_NAMES) & sm["method"].isin(MAIN_METHODS)]
    g = d.groupby(["kind", "env", "method", "fold", "client"], as_index=False)[["caught", "success", "true_success"]].sum()
    g = g.rename(columns={"caught": "T", "success": "E", "true_success": "V"})
    g["AS"] = np.where(g["T"] > 0, g["E"] / g["T"] * 100, 0.0)
    g["RES"] = np.where(g["E"] > 0, g["V"] / g["E"] * 100, 0.0)
    return g


def _final(g, kind, value):
    d = g[g["kind"] == kind]
    per_fold = d.groupby(["env", "method", "fold"], as_index=False)[value].mean()
    cell = per_fold.groupby(["env", "method"], as_index=False)[value].mean()
    t = cell.pivot(index="method", columns="env", values=value).reindex(index=MAIN_METHODS, columns=ENV_NAMES)
    return t


KIND_NAME = {"mlp": "MLP", "cnn": "1D-CNN"}


def _view_md(pa, kind, env, method, value):
    sub = pa[(pa["kind"] == kind) & (pa["env"] == env) & (pa["method"] == method)]
    avg = sub.groupby(["client", "attack"], as_index=False)[value].mean()
    piv = avg.pivot(index="client", columns="attack", values=value)
    head = f"# {KIND_NAME[kind]} · {env} · {method} · {value}(%) — 5겹 평균 (행 = 기관, 열 = 공격)"
    lines = [head, "", "| 기관 | " + " | ".join(MAIN8) + " |", "|---|" + "---|" * len(MAIN8)]
    for cl in range(5):
        vals = []
        for a in MAIN8:
            v = piv.loc[cl, a] if (cl in piv.index and a in piv.columns) else float("nan")
            vals.append("—" if pd.isna(v) else f"{v:.1f}")
        lines.append(f"| {cl} | " + " | ".join(vals) + " |")
    return "\n".join(lines) + "\n"


def build_tables(ck, sm, stats):
    pa = _per_attack(sm)
    _write_csv(pa, OUT / "raw_full.csv")
    ck.eq("raw_full rows = 2 kinds x 4 conds x 6 methods x 5 folds x 5 clients x 8 attacks",
          2 * len(CONDITIONS) * len(MAIN_METHODS) * FOLDS * 5 * len(MAIN8), len(pa))

    g = _cell_TEV(sm)
    _write_csv(g, OUT / "raw_seed_client.csv")
    ck.eq("raw_seed_client rows = 2 kinds x 4 conds x 6 methods x 5 folds x 5 clients",
          2 * len(CONDITIONS) * len(MAIN_METHODS) * FOLDS * 5, len(g))

    view_dir = TABLE_DIR / "기관별_공격별"
    view_dir.mkdir(parents=True, exist_ok=True)
    for kind in ("mlp", "cnn"):
        for env in ENV_NAMES:
            for m in MAIN_METHODS:
                for value in ("AS", "RES"):
                    (view_dir / f"표A_{kind}_{env}_{m}_{value}.md").write_text(
                        _view_md(pa, kind, env, m, value), encoding="utf-8")

    hel = stats[stats["cond"].isin(ENV_NAMES)].groupby("cond")["hellinger"].mean()
    cv = stats[stats["cond"].isin(ENV_NAMES)].groupby("cond")["client_rows_cv"].mean()

    def table_md(title, t):
        lines = [f"# {title}", "", "값 = 전체 seed·기관·공격 평균 (%). 행 = 방법, 열 = 조건.", "",
                 "| 방법 | " + " | ".join(ENV_NAMES) + " |", "|---|" + "---|" * len(ENV_NAMES)]
        for m in MAIN_METHODS:
            lines.append(f"| {m} | " + " | ".join(f"{t.loc[m, e]:.1f}" for e in ENV_NAMES) + " |")
        lines += ["", "조건별 쏠림 (참고):",
                  "| | " + " | ".join(ENV_NAMES) + " |", "|---|" + "---|" * len(ENV_NAMES),
                  "| Hellinger | " + " | ".join(f"{hel.get(e, float('nan')):.3f}" for e in ENV_NAMES) + " |",
                  "| 크기 변동계수 | " + " | ".join(f"{cv.get(e, float('nan')):.2f}" for e in ENV_NAMES) + " |"]
        return "\n".join(lines) + "\n"

    for kind in ("mlp", "cnn"):
        t1, t2 = _final(g, kind, "AS"), _final(g, kind, "RES")
        (TABLE_DIR / f"표1_AS_{kind}.md").write_text(table_md(f"표 1. {KIND_NAME[kind]} 평균 공격성공률 AS (%)", t1), encoding="utf-8")
        (TABLE_DIR / f"표2_RES_{kind}.md").write_text(table_md(f"표 2. {KIND_NAME[kind]} 평균 진짜 회피성공률 RES (%)", t2), encoding="utf-8")
        print(f"[{KIND_NAME[kind]}] 표 1 (AS):\n" + t1.round(1).to_string(), flush=True)
        print(f"[{KIND_NAME[kind]}] 표 2 (RES):\n" + t2.round(1).to_string(), flush=True)
        ck.note(f"table 1 AS ({kind})", {m: {e: round(float(t1.loc[m, e]), 1) for e in ENV_NAMES} for m in MAIN_METHODS})


def run():
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    CELLS.mkdir(parents=True, exist_ok=True)
    specs, K = load_inputs(ck)
    conn = Conn(ck)

    cells = plan_cells_s10(specs, K)
    if run_cells(ck, cells, conn, K):
        return ck.finish()
    sm = merge_cells_s10(ck, cells, OUT)

    regression_check(ck, sm)
    stats = pd.read_csv(RESULTS / "s2_partition_stats.csv", dtype={"cond": str})
    build_tables(ck, sm, stats)
    return ck.finish()
