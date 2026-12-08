"""Stage s7: attack pilot. Checks that one attack cell runs correctly and measures the time before s8.
One subprocess per cell (python -m src.lib.attack), one cell per GPU."""
import json
import os

import pandas as pd

from src.lib.attack import CONSTRAINED, F_ALL, FUNC_RULES, METHODS, SUMMARY_COLS, TARGET_COLS, cell_name, model_ckpt
from src.lib.common import RESULTS, Checker, write_json
from src.lib.data import CONDITIONS, FOLDS, GROUPS, MAIN8, cond_name
from src.lib.models import spec_name
from src.lib.runner import run_jobs

OUT = RESULTS / "s7"
SLOTS = [0, 1]
TIMEOUT = 6 * 3600
PILOT_FL = {"env": 0.5, "fold": 0, "client": 0}
PILOT_CENTRAL = {"env": "central", "fold": 0, "client": 0}
GPUS_S8 = 4
CONS = [m for m in METHODS if CONSTRAINED[m]]


def load_cell(name):
    tg = pd.read_csv(OUT / f"{name}_targets.csv", keep_default_na=True, low_memory=False)
    sm = pd.read_csv(OUT / f"{name}_summary.csv")
    cell = json.loads((OUT / f"{name}_cell.json").read_text(encoding="utf-8"))
    return tg, sm, cell


def check_cell(ck, tag, tg, sm, cell):
    ck.eq(f"{tag} targets.csv columns", [], [c for c in TARGET_COLS if c not in tg.columns])
    ck.eq(f"{tag} summary.csv columns", [], [c for c in SUMMARY_COLS if c not in sm.columns])
    nm = len(cell["methods"])
    ck.eq(f"{tag} summary rows = 8 attacks x {nm} methods", len(MAIN8) * nm, len(sm))
    caught = sm[sm["method"] == "M1"].set_index("attack")["caught"]
    ck.eq(f"{tag} target rows = caught x methods", int(caught.sum()) * nm, len(tg))
    ck.true(f"{tag} has targets", int(caught.sum()) > 0, str(caught.to_dict()))

    c = sm[sm["method"].isin(CONS)]
    ck.eq(f"{tag} invalid (passed & ~rules) for constrained methods, main", 0, int(c["invalid"].sum()))
    ck.eq(f"{tag} invalid for constrained methods, strict (with data relations)", 0, int(c["invalid_strict"].sum()))
    tc = tg[tg["method"].isin(CONS)]
    ck.eq(f"{tag} target-level passed == success for constrained methods (main, strict)", 0,
          int((tc["passed"] != tc["success"]).sum() + (tc["passed_strict"] != tc["success_strict"]).sum()))

    ck.eq(f"{tag} tabularbench agrees on all main-passed points (M1/M2/M3/M5)", int(c["tb_n"].sum()), int(c["tb_agree"].sum()))
    ck.eq(f"{tag} tabularbench points = main-passed points (M1/M2/M3/M5)", int(c["passed"].sum()), int(c["tb_n"].sum()))
    m4 = sm[sm["method"] == "M4"]
    ck.note(f"{tag} tabularbench M4 (record only) agree/points", [int(m4["tb_agree"].sum()), int(m4["tb_n"].sum())])
    ck.note(f"{tag} tabularbench strict agree/points (all methods)",
            [int(sm["tb_strict_agree"].sum()), int(sm["tb_strict_n"].sum())])

    p, s, ps, ss = (tg[col].astype(bool) for col in ("passed", "success", "passed_strict", "success_strict"))
    bad = {"t|passed": int(tg.loc[p, "t"].isna().sum()), "l2|passed": int(tg.loc[p, "l2"].isna().sum()),
           "l0|passed": int(tg.loc[p, "l0"].isna().sum()), "prob_after|passed": int(tg.loc[p, "prob_after"].isna().sum()),
           "p76|success": int(tg.loc[s, "p76"].isna().sum()), "p12|success": int(tg.loc[s, "p12"].isna().sum()),
           "rf_pred|success": int((tg.loc[s, "rf_pred"].fillna("") == "").sum()),
           "t_strict|passed_strict": int(tg.loc[ps, "t_strict"].isna().sum()),
           "p76_strict|success_strict": int(tg.loc[ss, "p76_strict"].isna().sum()),
           "p_before|all": int(tg["p_before"].isna().sum()), "dst_port|all": int(tg["dst_port"].isna().sum()),
           "m1_fallback|all": int(tg["m1_fallback"].isna().sum()),
           "t|not passed (must be NaN)": int(tg.loc[~p, "t"].notna().sum())}
    ck.eq(f"{tag} NaN where a value is required (and t only when passed)", {}, {k: v for k, v in bad.items() if v})
    ck.true(f"{tag} prob_after < 0.5 at every main stop", bool((tg.loc[p, "prob_after"] < 0.5).all()))
    ck.true(f"{tag} prob before >= 0.5 for every target", bool((tg["p_before"] >= 0.5).all()))

    ts, tss = tg["true_success"].astype(bool), tg["true_success_strict"].astype(bool)
    ck.eq(f"{tag} true success implies evasion success (main, strict)", 0, int((ts & ~s).sum() + (tss & ~ss).sum()))
    bad_fn = 0
    for a, g in tg[s].groupby("attack"):
        req = FUNC_RULES[next(k for k, v in GROUPS.items() if a in v)]
        F = g[[f"fn_{r}" for r in F_ALL]]
        bad_fn += int(F[[f"fn_{r}" for r in req]].isna().any(axis=1).sum())
        bad_fn += int(F[[f"fn_{r}" for r in F_ALL if r not in req]].notna().any(axis=1).sum())
        bad_fn += int(((F[[f"fn_{r}" for r in req]] == 1).all(axis=1) != g["fn_ok"].astype(bool)).sum())
    ck.eq(f"{tag} functional rules: required flags present, others empty, fn_ok = all required", 0, bad_fn)
    ck.note(f"{tag} functional rule failures among evasion successes (F1..F6)",
            {r: int(sm[f"fn_fail_{r}"].sum()) for r in F_ALL})

    m1 = tg[tg["method"] == "M1"]
    ck.eq(f"{tag} every in-scope M1 target has a goal (applicable)", 0, int((m1["in_scope"] & ~m1["applicable"]).sum()))
    ck.eq(f"{tag} M1 goal_fallback == m1_fallback", 0, int((m1["goal_fallback"] != m1["m1_fallback"]).sum()))
    ck.note(f"{tag} M1 fallback targets by attack", cell.get("m1_fallback_n"))
    ck.note(f"{tag} M5 fallback targets by attack", cell.get("m5_fallback_n"))

    if "M2F" in cell["methods"]:
        ap = tg.groupby(["attack", "method"])["applicable"].first().unstack()
        ck.eq(f"{tag} M2F applicable == M2 applicable (per attack)", 0, int((ap["M2F"] != ap["M2"]).sum()))
        mf = tg[tg["method"] == "M2F"]
        ck.eq(f"{tag} M2F targets without a functional anchor never pass", 0,
              int((mf["goal_fallback"].astype(bool) & mf["passed"].astype(bool)).sum()))
        ck.note(f"{tag} M2F targets without a functional anchor by attack", cell.get("m2f_no_anchor_n"))

    ck.eq(f"{tag} strict success implies main success (per target)", 0, int((ss & ~s).sum()))
    both = ps & p
    ck.eq(f"{tag} strict stop t >= main stop t (per target)", 0,
          int((tg.loc[both, "t_strict"] < tg.loc[both, "t"] - 1e-15).sum()))
    ck.eq(f"{tag} strict passed implies main passed", 0, int((ps & ~p).sum()))

    agg = tg.groupby(["attack", "method"])[["passed", "success", "true_success", "success_strict"]].sum()
    chk = sm.set_index(["attack", "method"]).loc[agg.index, ["passed", "success", "true_success", "success_strict"]]
    ck.eq(f"{tag} summary counts == targets.csv counts", 0, int((agg.to_numpy() != chk.to_numpy()).sum()))

    main = sm[sm["method"].isin(["M1", "M2", "M2F", "M3"])]
    ck.note(f"{tag} evasion / true / strict success by method (all attacks)",
            {m: [int(g["success"].sum()), int(g["true_success"].sum()), int(g["success_strict"].sum()), int(g["caught"].sum())]
             for m, g in main.groupby("method")})
    ck.note(f"{tag} not applicable (attack, method, reason)",
            sm.loc[~sm["applicable"].astype(bool), ["attack", "method", "reason"]].values.tolist() or "none")
    blocks = cell.get("relation_blocks", {})
    tot = {}
    for a in blocks.values():
        for m, d in a.items():
            if CONSTRAINED.get(m):
                for r, v in d.items():
                    tot[r] = tot.get(r, 0) + v
    ck.note(f"{tag} data relations blocking main-success points (top 10, M1/M2/M3/M5)",
            dict(sorted(tot.items(), key=lambda kv: -kv[1])[:10]) or "none")
    ck.note(f"{tag} seconds (setup, total)", [cell.get("seconds_setup"), cell.get("seconds_total")])


def schedule(ck, K, fl, central):
    _, sm_fl, cell_fl = fl
    _, sm_c, cell_c = central
    def per_target(sm, cell):
        c = sm[sm["method"] == "M1"].set_index("attack")["caught"]
        return {a: cell["seconds_by_attack"][a] / c[a] for a in MAIN8 if c.get(a, 0) > 0}
    spt_fl, spt_c = per_target(sm_fl, cell_fl), per_target(sm_c, cell_c)
    known = list(spt_fl.values()) or list(spt_c.values()) or [0.0]
    spt = {a: spt_fl.get(a, spt_c.get(a, max(known))) for a in MAIN8}
    src = {a: "fl" if a in spt_fl else ("central" if a in spt_c else "max_known") for a in MAIN8}
    overhead_fl = cell_fl["seconds_total"] - sum(cell_fl["seconds_by_attack"].values())

    st = pd.read_csv(RESULTS / "s2_partition_stats.csv")
    st = st[st["K"] == K]
    rows, missing = [], []
    for c in CONDITIONS:
        for k in range(FOLDS):
            r = st[(st["cond"] == cond_name(c)) & (st["fold"] == k)]
            if r.empty:
                missing.append(f"f{k}_{cond_name(c)}_K{K}")
                continue
            r = r.iloc[0]
            tgt = {a: float(r[f"targets_mean_{a}"]) * K for a in MAIN8}
            sec = sum(tgt[a] * spt[a] for a in MAIN8) + K * overhead_fl
            rows.append({"cond": cond_name(c), "fold": k, "cells": K, "targets": sum(tgt.values()), "seconds": sec})
    est = pd.DataFrame(rows)
    fl_sec = float(est["seconds"].sum()) if len(est) else 0.0
    central_sec = FOLDS * float(cell_c["seconds_total"])
    total = fl_sec + central_sec
    out = {"K": K, "gpus": GPUS_S8, "seconds_per_target_by_attack": spt, "seconds_per_target_source": src,
           "fl_cell_overhead_seconds": overhead_fl, "fl_pilot_cell_seconds": cell_fl["seconds_total"],
           "central_pilot_cell_seconds": cell_c["seconds_total"],
           "fl_cells": int(est["cells"].sum()) if len(est) else 0, "fl_targets_est": float(est["targets"].sum()) if len(est) else 0.0,
           "fl_seconds": fl_sec, "central_cells": FOLDS, "central_seconds": central_sec, "total_seconds": total,
           "total_hours_serial": total / 3600, "hours_on_4_gpus": total / 3600 / GPUS_S8,
           "longest_cell_hours": float(cell_c["seconds_total"]) / 3600,
           "by_condition_hours": est.groupby("cond")["seconds"].sum().div(3600).round(2).to_dict() if len(est) else {},
           "missing_partitions": missing,
           "notes": ["targets_mean_* (S2) = valid test flows per insider, not only caught -> slight overestimate",
                     "per-target seconds include all 8 methods (M1F/M3F added, D26) -> estimate covers s10",
                     "two pilot cells ran at the same time on 2 GPUs (shared CPU) -> estimate may be long",
                     "hours_on_4_gpus assumes perfect packing; the central cells bound the tail"]}
    write_json(OUT / "schedule_estimate.json", out)
    print(f"S8 estimate: {out['fl_cells']} FL cells + {FOLDS} central, {total / 3600:.1f} h serial, "
          f"{out['hours_on_4_gpus']:.1f} h on {GPUS_S8} GPUs (longest cell {out['longest_cell_hours']:.2f} h)", flush=True)
    ck.note("S8 schedule estimate (hours on 4 GPUs, serial hours, longest cell hours)",
            [round(out["hours_on_4_gpus"], 2), round(out["total_hours_serial"], 2), round(out["longest_cell_hours"], 2)])
    ck.note("seconds per target by attack (pilot)", {a: round(v, 4) for a, v in spt.items()})
    if missing:
        ck.note("partitions missing for selected K (D9, not counted)", missing)


def run():
    ck = Checker("s7")
    OUT.mkdir(parents=True, exist_ok=True)
    main = json.loads((RESULTS / "s5" / "main_model.json").read_text(encoding="utf-8"))
    kind, spec = main["kind"], main["spec"]
    K = int(json.loads((RESULTS / "s6" / "selected_K.json").read_text(encoding="utf-8"))["K"])
    ck.note("main model and K (inputs)", {"kind": kind, "model": spec_name(spec), "K": K})

    cells = []
    for p, KK in ((PILOT_CENTRAL, 1), (PILOT_FL, K)):
        name = cell_name(kind, p["fold"], p["env"], KK, p["client"])
        ckpt = model_ckpt(kind, spec, p["fold"], p["env"], KK)
        cells.append((name, {"env": p["env"], "fold": p["fold"], "K": KK, "client": p["client"], "ckpt": str(ckpt),
                             "out_dir": str(OUT), "name": name}))
    if not ck.eq("pilot checkpoints present", [], [c["ckpt"] for _, c in cells if not os.path.exists(c["ckpt"])]):
        return ck.finish()
    jobs = [{"name": n, "done": OUT / f"{n}_done.json", "log": OUT / "logs" / f"{n}.log",
             "args": ["-m", "src.lib.attack", json.dumps(c)]} for n, c in cells]
    failed = run_jobs(jobs, SLOTS, TIMEOUT, retries=1, threads=8, poll_s=20)
    ck.eq("both pilot cells completed (done file)", [], failed)
    if failed:
        return ck.finish()

    loaded = {}
    for (name, c), tag in zip(cells, ("central", "fl")):
        loaded[tag] = load_cell(name)
        check_cell(ck, tag, *loaded[tag])
    schedule(ck, K, loaded["fl"], loaded["central"])
    return ck.finish()
