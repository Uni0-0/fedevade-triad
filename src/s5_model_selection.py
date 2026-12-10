"""Stage s5_model_selection: centralized candidate models (6 MLP, 4 1D-CNN) x 5 folds; one per family is chosen by mean
validation F1.

Worker: python -m src.s5_model_selection '<json: {"fold": k, "spec": {...}, "tag": "..."}>'"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import torch

from src.lib.common import CKPT, RESULTS, Checker, write_json
from src.lib.data import FOLDS, MAIN8
from src.lib.models import central_name, make_model, spec_name
from src.lib.partition import TEST, TRAIN, VAL
from src.lib.runner import run_jobs
from src.lib.train import EPOCHS, THR, fold_data, metrics_from_pred, scores, set_deterministic, train_central

MLP_SPECS = [{"kind": "mlp", "L": L, "W": W} for L in (2, 3) for W in (64, 128, 256)]
CNN_SPECS = [{"kind": "cnn", "C": C, "F": F} for C in (2, 3) for F in (32, 64)]
REPEAT = [{"kind": "mlp", "L": 2, "W": 64}, {"kind": "cnn", "C": 2, "F": 32}]
STAGE = "s5_model_selection"
OUT, CK = RESULTS / STAGE, CKPT / STAGE
SLOTS = [0, 1]
TIMEOUT = 3 * 3600
LATE = int(0.9 * EPOCHS)


def tag(spec, k, rep=False):
    return central_name(spec_name(spec), k) + ("_rep" if rep else "")


def worker(cfg):
    set_deterministic()
    k, spec, t = cfg["fold"], cfg["spec"], cfg["tag"]
    dev = torch.device("cuda")
    Z, meta, feat, rs = fold_data(k)
    y = meta["y"].to_numpy()
    torch.manual_seed(k)
    model = make_model(spec, len(feat)).to(dev)
    t0 = time.time()
    state, best_ep, hist = train_central(model, Z[rs == TRAIN], y[rs == TRAIN], Z[rs == VAL], y[rs == VAL], k, dev, t)
    model.load_state_dict(state)
    va = metrics_from_pred((scores(model, Z[rs == VAL], dev) > THR).astype(int), y[rs == VAL])
    CK.mkdir(parents=True, exist_ok=True)
    tmp = CK / f"{t}.pt.tmp{os.getpid()}"
    torch.save({"spec": spec, "features": feat, "fold": k, "epoch": best_ep, "state_dict": state}, tmp)
    os.replace(tmp, CK / f"{t}.pt")
    tmp = OUT / f"{t}_history.csv.tmp{os.getpid()}"
    pd.DataFrame(hist).to_csv(tmp, index=False)
    os.replace(tmp, OUT / f"{t}_history.csv")
    write_json(OUT / f"{t}_summary.json", {"tag": t, "fold": k, "model": spec_name(spec), "kind": spec["kind"], "spec": spec,
                                           "params": sum(p.numel() for p in model.parameters()), "best_epoch": best_ep,
                                           "seconds": round(time.time() - t0), **{"val_" + a: b for a, b in va.items()}})
    print(f"done {t}: best ep {best_ep} val F1 {va['f1']:.5f}", flush=True)


def test_metrics(pred, y, lab):
    m = metrics_from_pred(pred, y)
    for a in sorted(set(lab[y == 1])):
        m[f"detect_{a}"] = float(pred[lab == a].mean())
    return m


def run():
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for spec in MLP_SPECS + CNN_SPECS:
        for k in range(FOLDS):
            jobs.append((spec, k, False))
    jobs += [(sp, 0, True) for sp in REPEAT]
    js = [{"name": tag(sp, k, r), "done": OUT / f"{tag(sp, k, r)}_summary.json", "log": OUT / "logs" / f"{tag(sp, k, r)}.log",
           "args": ["-m", "src.s5_model_selection", json.dumps({"fold": k, "spec": sp, "tag": tag(sp, k, r)})]} for sp, k, r in jobs]
    failed = run_jobs(js, SLOTS, TIMEOUT, retries=1)
    ck.eq("all 52 central trainings completed", [], failed)
    if failed:
        return ck.finish()

    for sp in REPEAT:
        a = torch.load(CK / f"{tag(sp, 0)}.pt", map_location="cpu")["state_dict"]
        b = torch.load(CK / f"{tag(sp, 0, True)}.pt", map_location="cpu")["state_dict"]
        same = all(torch.equal(a[n], b[n]) for n in a)
        diff = max(float((a[n] - b[n]).abs().max()) for n in a)
        if sp["kind"] == "mlp":
            ck.true(f"reproducible: {spec_name(sp)} f0 run twice -> identical weights", same, f"max |diff| {diff:.2e}")
        else:
            ck.note(f"1D-CNN reproducibility {spec_name(sp)} f0 (record only, 5-3)", {"identical": same, "max_abs_diff": diff})

    res = pd.DataFrame([json.loads((OUT / f"{tag(sp, k)}_summary.json").read_text(encoding="utf-8"))
                        for sp in MLP_SPECS + CNN_SPECS for k in range(FOLDS)])
    res.to_csv(OUT / "candidates_by_fold.csv", index=False)
    agg = (res.groupby(["kind", "model"]).agg(val_f1_mean=("val_f1", "mean"), val_f1_sd=("val_f1", "std"),
                                              params=("params", "first"), best_epoch_mean=("best_epoch", "mean"),
                                              best_epoch_max=("best_epoch", "max"), seconds_mean=("seconds", "mean"))
           .reset_index().sort_values(["kind", "val_f1_mean"], ascending=[True, False]))
    agg.to_csv(OUT / "candidates.csv", index=False)
    print("candidates (5-fold mean):\n" + agg.round(5).to_string(index=False), flush=True)
    chosen = {}
    for kind in ("mlp", "cnn"):
        g = agg[agg["kind"] == kind]
        top = g["val_f1_mean"].max()
        chosen[kind] = g[g["val_f1_mean"] == top].sort_values("params").iloc[0]["model"]
    ck.note("selected (val F1 5-fold mean, family best)", chosen)
    write_json(OUT / "selected_models.json", {**chosen, "specs": {kind: next(s for s in MLP_SPECS + CNN_SPECS if spec_name(s) == m)
                                                            for kind, m in chosen.items()}})

    from sklearn.ensemble import RandomForestClassifier
    rows = []
    dev = torch.device("cuda:0")
    for k in range(FOLDS):
        Z, meta, feat, rs = fold_data(k)
        y, lab = meta["y"].to_numpy(), meta["Label"].to_numpy()
        te = rs == TEST
        for kind, m in chosen.items():
            c = torch.load(CK / f"{central_name(m, k)}.pt", map_location=dev)
            model = make_model(c["spec"], len(feat)).to(dev)
            model.load_state_dict(c["state_dict"])
            r = {"fold": k, "model": f"{kind}:{m}", "best_epoch": c["epoch"], "late_best_epoch": c["epoch"] > LATE}
            r.update({"val_" + a: b for a, b in metrics_from_pred((scores(model, Z[rs == VAL], dev) > THR).astype(int),
                                                                  y[rs == VAL]).items()})
            r.update({"test_" + a: b for a, b in test_metrics((scores(model, Z[te], dev) > THR).astype(int), y[te], lab[te]).items()})
            rows.append(r)
        rf = RandomForestClassifier(n_estimators=100, max_depth=20, class_weight="balanced", random_state=k, n_jobs=24)
        rf.fit(Z[rs == TRAIN], y[rs == TRAIN])
        r = {"fold": k, "model": "rf:n100_d20_balanced (reference)"}
        r.update({"val_" + a: b for a, b in metrics_from_pred(rf.predict(Z[rs == VAL]), y[rs == VAL]).items()})
        r.update({"test_" + a: b for a, b in test_metrics(rf.predict(Z[te]), y[te], lab[te]).items()})
        rows.append(r)
        print(f"fold {k} test metrics done", flush=True)
    t3 = pd.DataFrame(rows)
    t3.to_csv(OUT / "table3_by_fold.csv", index=False)
    cols = ["test_f1", "test_precision", "test_recall", "test_fpr", "test_mcc"] + [f"test_detect_{a}" for a in MAIN8]
    summ = t3.groupby("model")[cols].agg(["mean", "std"])
    summ.to_csv(OUT / "table3_summary.csv")
    print("table 3 (test, mean over 5 folds):\n" + t3.groupby("model")[cols].mean().T.round(5).to_string(), flush=True)
    late = t3[t3.get("late_best_epoch", False) == True][["fold", "model", "best_epoch"]]
    ck.note("selected models with best epoch in 181-200 (possibly under-trained)", late.to_dict("records") or "none")
    return ck.finish()


if __name__ == "__main__":
    worker(json.loads(sys.argv[1]))
