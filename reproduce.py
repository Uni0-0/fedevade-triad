"""One entry point for reproducing the paper's results.

    python reproduce.py figures   Figures 2-5 from the shipped snapshots; checks the PNGs against the paper's (CPU, ~1 min)
    python reproduce.py tables    Tables 3-5 from the shipped s8 / sup_rq2 summaries; checks them (CPU, seconds)
    python reproduce.py attack    rebuild the data split (s0-s2) from data/raw, then rerun the attack (s8, sup_rq2) with
                                  the shipped models, then verify (GPU, many hours)
    python reproduce.py full      everything from data/raw (s0-s6, s8, sup_rq2), then verify (GPU, days)
    python reproduce.py verify    compare a finished run in the work folder with the shipped results

Options:
    --work DIR    work folder of the experiment (default: work/)
    --raw DIR     folder with the CIC-IDS2017 files (default: data/raw; see data/README.md)
    --no-rq2      attack / full: skip sup_rq2 (Table 5)
    --dry-run     attack / full: print what would run, run nothing

Every check prints MATCH or DIFF; the exit code is 0 only if all checks match.
attack and full were not run end to end with this script (no GPU where it was written); the stages they call are the
ones that produced the paper's results. src/s8_tables.py and src/sup_rq2.py spread the cells over 2 GPUs (SLOTS).
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
PAPER = REPO / "paper"                    # figure and table code
SHIPPED_CKPT = REPO / "checkpoints"       # models of the paper's run
SHIPPED_RESULTS = REPO / "results"        # results of the paper's run
CHECK_DIR = PAPER / "outputs" / "_check"  # where the checks write their files

# SHA-256 of the PNGs: Figures 2, 4, 5 are the images in the submitted paper; Figure 3 is not in it.
# They are reproduced pixel-identically with the versions in requirements-paper.txt.
EXPECTED_PNG = {
    "fig2_as_res.png": "9efaeb83dff825a45bd48406e14008d38eb60c01e3dc499d5aa0764136e8d2eb",
    "fig3_m1_m1f.png": "d0dd0eda83d7d530858c3322a86a248f20a7b3c3767217684a659797ff3985eb",
    "fig4_bot_scatter.png": "25e1c989b7eeaa5b1cc051e5f73e7696e59449df512cfb1130ce8f99d3c83b32",
    "fig5_bot_10targets_mlp.png": "1bb60f02e2e54d66c4bb394d97dd455d57ea10464cf3d3f850e30b400cb8d32c",
}
FIGURE_VERSIONS = {"numpy": "2.5.4", "pandas": "3.1.1", "matplotlib": "3.11.2"}

# Check failures that are expected in every run (features with zero variance in the training part of folds 2 and 4).
KNOWN_FAILURES = {("s2", "f2 zero-std features in train"), ("s2", "f4 zero-std features in train")}

# Outputs of the paper's run that the attack level reuses instead of retraining.
REUSE_CKPT = ["s3", "s4", "s5"]
REUSE_RESULTS = ["s3", "s4", "s5", "s6", "s2_partition_stats.csv"]

RESULTS_LOG = []


def report(name, ok, detail=""):
    RESULTS_LOG.append(ok)
    print(f"{'MATCH' if ok else 'DIFF ':5}  {name}" + (f"  ({detail})" if detail else ""), flush=True)


def run(cmd, cwd, env=None, check=True):
    print(f"$ {' '.join(map(str, cmd))}    [in {cwd}]", flush=True)
    e = dict(os.environ, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
    e.update(env or {})
    return subprocess.run([str(c) for c in cmd], cwd=cwd, env=e, check=check).returncode


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def same_csv(a, b, tol=1e-9):
    """Same rows and values regardless of row order; numbers equal within tol. Returns (ok, detail)."""
    import numpy as np
    import pandas as pd
    x, y = pd.read_csv(a), pd.read_csv(b)
    if list(x.columns) != list(y.columns):
        return False, f"columns differ: {sorted(set(x.columns) ^ set(y.columns))}"
    if len(x) != len(y):
        return False, f"{len(x)} vs {len(y)} rows"
    num = [c for c in x.columns if pd.api.types.is_numeric_dtype(x[c]) and pd.api.types.is_numeric_dtype(y[c])]
    keys = [c for c in x.columns if c not in num]
    x = x.sort_values(keys + num).reset_index(drop=True)
    y = y.sort_values(keys + num).reset_index(drop=True)
    if not x[keys].fillna("").astype(str).equals(y[keys].fillna("").astype(str)):
        return False, "text columns differ"
    d = (x[num].astype(float) - y[num].astype(float)).abs()
    both_nan = x[num].isna() & y[num].isna()
    worst = float(np.nanmax(d.where(~both_nan).fillna(0).to_numpy())) if num else 0.0
    one_nan = int((x[num].isna() ^ y[num].isna()).to_numpy().sum())
    return worst <= tol and one_nan == 0, f"{len(x)} rows, max |diff| {worst:.3g}" + (f", {one_nan} NaN mismatches" if one_nan else "")


def shipped_report():
    docs = sorted(p for p in SHIPPED_RESULTS.glob("*.md") if p.name != "README.md")
    assert len(docs) == 1, docs
    return docs[0]


# ---------------------------------------------------------------- levels

def figures():
    import importlib.metadata as md
    for pkg, want in FIGURE_VERSIONS.items():
        try:
            have = md.version(pkg)
        except md.PackageNotFoundError:
            have = "missing"
        if have != want:
            print(f"note: {pkg} {have} (paper: {want}); the PNGs may differ in pixels but not in values", flush=True)
    run([sys.executable, "make_all.py"], PAPER)
    for name, want in EXPECTED_PNG.items():
        p = PAPER / "outputs" / name
        ok = p.exists() and sha256(p) == want
        where = "the submitted paper's image" if name != "fig3_m1_m1f.png" else "the expected PNG (not in the submitted paper)"
        report(f"figure {name}", ok, f"byte-identical to {where}" if ok else "")


def tables(results_dir, work_root):
    """Tables 3-4 (seed report) and Table 5 (CVR) from results_dir; work_root is what paper/paths.py reads."""
    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    out = CHECK_DIR / "seed_report_iid.md"
    run([sys.executable, PAPER / "seed_report.py", out, "iid"], results_dir)
    report("Tables 3-4: seed report (IID)", out.read_bytes() == shipped_report().read_bytes(),
           f"vs results/{shipped_report().name}")
    run([sys.executable, "p4_rq2_cvr.py", "--out", CHECK_DIR], PAPER / "prepare", {"FEDEVADE_WORK": str(work_root)})
    ok, detail = same_csv(CHECK_DIR / "rq2_cvr_iid.csv", PAPER / "inputs" / "rq2_cvr_iid.csv")
    report("Table 5: rq2_cvr_iid.csv", ok, detail)


def verify(work):
    res = work / "results"
    for rel in ["s8/summary_all.csv", "sup_rq2/summary_all.csv"]:
        if (res / rel).exists():
            ok, detail = same_csv(res / rel, SHIPPED_RESULTS / rel)
            report(f"{rel} vs shipped", ok, detail)
        else:
            print(f"skip   {rel} (not in {res})")
    if (res / "s8" / "summary_all.csv").exists():
        tables(res, work)
    if (res / "s8" / "cells").exists():
        rc = run([sys.executable, "make_all.py", "--check"], PAPER, {"FEDEVADE_WORK": str(work)}, check=False)
        report("figure inputs rebuilt from s8/cells (make_all.py --check)", rc == 0)


def stage_failures(work, stages):
    bad = []
    for st in stages:
        f = work / "results" / f"{st}_checks.json"
        if not f.exists():
            continue
        for c in json.loads(f.read_text(encoding="utf-8")).get("checks", []):
            if c.get("ok") is False and (st, c["check"]) not in KNOWN_FAILURES:
                bad.append(f"{st}: {c['check']}")
    return bad


def experiment(level, work, raw, rq2, dry):
    ref = json.loads((REPO / "configs" / "reference_v4.json").read_text(encoding="utf-8"))["s0"]
    need = ["dataset.zip"] + sorted(ref["csv_bytes"])
    missing = [n for n in need if not (raw / n).exists()]
    if missing and not dry:
        sys.exit(f"missing in {raw}: {missing} (see data/README.md)")
    if level == "attack":
        stages = ["s0", "s1", "s2", "s8"]
    else:
        stages = ["s0", "s1", "s2", "s3", "s4", "s5", "s6", "s8"]
    if rq2:
        stages.append("sup_rq2")
    print(f"level {level}: stages {stages}\n  work = {work}\n  raw  = {raw}", flush=True)
    if level == "attack":
        print(f"  reuse the shipped checkpoints/ {REUSE_CKPT} and results/ {REUSE_RESULTS}")
    if dry:
        return
    work.mkdir(parents=True, exist_ok=True)
    if level == "attack":
        for d in REUSE_CKPT:
            shutil.copytree(SHIPPED_CKPT / d, work / "checkpoints" / d, dirs_exist_ok=True)
        for d in REUSE_RESULTS:
            src, dst = SHIPPED_RESULTS / d, work / "results" / d
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src, dst, dirs_exist_ok=True) if src.is_dir() else shutil.copy2(src, dst)
    cfg = work / f"reproduce_{level}.json"
    cfg.write_text(json.dumps({"stages": stages}), encoding="utf-8")
    env = {"V6_ROOT": str(work), "V6_RAW": str(raw), "PYTHONPATH": str(REPO), "PYTHONHASHSEED": "0"}
    run([sys.executable, "-u", "-m", "src.main", cfg], work, env, check=False)   # exit 1 is expected (known s2 checks)
    bad = stage_failures(work, stages)
    report("stage checks (apart from the 2 known s2 checks)", not bad, "; ".join(bad[:5]))
    if level == "full":
        print("note: retraining is not bit-exact across GPUs and library versions; small DIFFs are expected below")
    verify(work)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("level", choices=["figures", "tables", "attack", "full", "verify"])
    ap.add_argument("--work", type=Path, default=REPO / "work")
    ap.add_argument("--raw", type=Path, default=REPO / "data" / "raw")
    ap.add_argument("--no-rq2", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    work, raw = a.work.resolve(), a.raw.resolve()
    if a.level == "figures":
        figures()
    elif a.level == "tables":
        # paper/paths.py reads <FEDEVADE_WORK>/results when it holds s8/summary_all.csv: point it at the repository
        tables(SHIPPED_RESULTS, REPO)
    elif a.level == "verify":
        verify(work)
    else:
        experiment(a.level, work, raw, not a.no_rq2, a.dry_run)
    if a.dry_run:
        return
    n_ok = sum(RESULTS_LOG)
    print(f"\n{n_ok}/{len(RESULTS_LOG)} checks match")
    sys.exit(0 if RESULTS_LOG and all(RESULTS_LOG) else 1)


if __name__ == "__main__":
    main()
