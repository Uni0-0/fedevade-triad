"""Stage s6_federated_training: federated MLP vs 1D-CNN (K = 5) and the choice of the main model."""
import json

import numpy as np
import pandas as pd
import torch

from src.lib.common import CKPT, RESULTS, Checker, write_json
from src.lib.data import CONDITIONS, FOLDS, MAIN8, cond_name
from src.lib.models import make_model, spec_name
from src.lib.partition import TEST
from src.lib.runner import run_jobs
from src.lib.train import THR, fold_data, metrics_from_pred, scores

K, ROUNDS = 5, 200
STAGE = "s6_federated_training"
OUT, CK = RESULTS / STAGE, CKPT / STAGE
SLOTS = [0, 1]
TIMEOUT = 4 * 3600
LATE = int(0.9 * ROUNDS)


def tag(kind, k, cond, rep=False):
    return f"{kind}_f{k}_{cond_name(cond)}_K{K}" + ("_rep" if rep else "")


def run():
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    sel = json.loads((RESULTS / "s5_model_selection" / "selected_models.json").read_text(encoding="utf-8"))
    specs = sel["specs"]
    ck.note("s5_model_selection selected (input)", {k: spec_name(v) for k, v in specs.items()})
    items = [(kind, k, c, False) for kind in ("mlp", "cnn") for k in range(FOLDS) for c in CONDITIONS]
    items += [("mlp", 0, 0.5, True), ("cnn", 0, 0.5, True)]
    jobs = []
    for kind, k, c, rep in items:
        t = tag(kind, k, c, rep)
        cfg = {"spec": specs[kind], "fold": k, "cond": c, "K": K, "rounds": ROUNDS, "tag": t, "out": STAGE}
        jobs.append({"name": t, "done": OUT / f"{t}_done.json", "log": OUT / "logs" / f"{t}.log",
                     "args": ["-m", "src.lib.federated_worker", json.dumps(cfg)]})
    failed = run_jobs(jobs, SLOTS, TIMEOUT, retries=1, threads=8, poll_s=20)
    ck.eq(f"all {len(items)} federated trainings completed (200 rounds + done file)", [], failed)
    if failed:
        return ck.finish()

    for kind in ("mlp", "cnn"):
        a = torch.load(CK / f"{tag(kind, 0, 0.5)}_best.pt", map_location="cpu")
        b = torch.load(CK / f"{tag(kind, 0, 0.5, True)}_best.pt", map_location="cpu")
        same = a["round"] == b["round"] and all(torch.equal(a["state_dict"][n], b["state_dict"][n]) for n in a["state_dict"])
        diff = max(float((a["state_dict"][n] - b["state_dict"][n]).abs().max()) for n in a["state_dict"])
        ha, hb = pd.read_csv(OUT / f"{tag(kind, 0, 0.5)}_history.csv"), pd.read_csv(OUT / f"{tag(kind, 0, 0.5, True)}_history.csv")
        hist_same = ha.equals(hb)
        f1d = float((ha["val_f1"] - hb["val_f1"]).abs().max())
        detail = {"best_round": [a["round"], b["round"]], "weights_identical": same, "max_abs_weight_diff": diff,
                  "history_identical": hist_same, "max_val_f1_diff_over_rounds": f1d}
        if kind == "mlp":
            ck.true("MLP federated run twice (f0, a0.5) -> identical weights and history", same and hist_same, str(detail))
        else:
            ck.note("1D-CNN federated reproducibility (f0, a0.5) (record only)", detail)

    res = pd.DataFrame([json.loads((OUT / f"{tag(kind, k, c)}_done.json").read_text(encoding="utf-8")) | {"kind": kind}
                        for kind, k, c, rep in items if not rep])
    res["cond"] = res["cond"].map(cond_name)
    res.to_csv(OUT / "fl_runs.csv", index=False)
    by = res.pivot_table(index="kind", columns="cond", values="val_f1", aggfunc="mean")
    by["all_mean"] = res.groupby("kind")["val_f1"].mean()
    by.to_csv(OUT / "val_f1_by_condition.csv")
    print("val F1 at best round (mean over folds):\n" + by.round(5).to_string(), flush=True)
    main_kind = by["all_mean"].idxmax()
    ck.note(f"main model (highest mean val F1 over {len(CONDITIONS)} conditions x {FOLDS} folds)",
            {"kind": main_kind, "model": spec_name(specs[main_kind]), "val_f1_mean": by["all_mean"].to_dict()})
    write_json(OUT / "main_model.json", {"kind": main_kind, "spec": specs[main_kind], "val_f1_mean": by["all_mean"].to_dict()})

    rows = []
    dev = torch.device("cuda:0")
    for k in range(FOLDS):
        Z, meta, feat, rs = fold_data(k)
        te = rs == TEST
        y, lab = meta["y"].to_numpy()[te], meta["Label"].to_numpy()[te]
        Zt = Z[te]
        del Z
        for kind in ("mlp", "cnn"):
            for c in CONDITIONS:
                cpt = torch.load(CK / f"{tag(kind, k, c)}_best.pt", map_location=dev)
                model = make_model(cpt["spec"], len(feat)).to(dev)
                model.load_state_dict(cpt["state_dict"])
                pred = (scores(model, Zt, dev) > THR).astype(int)
                m = metrics_from_pred(pred, y)
                for a in sorted(set(lab[y == 1])):
                    m[f"detect_{a}"] = float(pred[lab == a].mean())
                rows.append({"fold": k, "kind": kind, "cond": cond_name(c), "best_round": cpt["round"],
                             "late_best_round": cpt["round"] > LATE, **{"test_" + a: b for a, b in m.items()}})
        print(f"fold {k} test metrics done", flush=True)
    t3 = pd.DataFrame(rows)
    t3.to_csv(OUT / "test_scores.csv", index=False)
    cols = ["best_round", "test_f1", "test_precision", "test_recall", "test_fpr", "test_mcc"] + [f"test_detect_{a}" for a in MAIN8]
    print("table 3 federated (test, mean over 5 folds):\n" + t3.groupby(["kind", "cond"])[cols].mean().T.round(4).to_string(),
          flush=True)
    late = t3[t3["late_best_round"]][["fold", "kind", "cond", "best_round"]]
    ck.note("runs with best round in 181-200 (possibly under-trained)", late.to_dict("records") or "none")
    return ck.finish()
