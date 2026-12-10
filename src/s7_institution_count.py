"""Stage s7_institution_count: records the number of institutions, K = 5 (selected_K.json), and summarises the main
model's K = 5 runs by condition (validation_by_condition.csv, test_by_fold.csv)."""
import json

import pandas as pd
import torch

from src.lib.common import CKPT, RESULTS, Checker, write_json
from src.lib.data import CONDITIONS, FOLDS, MAIN8, cond_name
from src.lib.models import make_model, spec_name
from src.lib.partition import TEST
from src.lib.train import THR, fold_data, metrics_from_pred, scores

K, ROUNDS = 5, 200
LATE = int(0.9 * ROUNDS)
STAGE = "s7_institution_count"
OUT = RESULTS / STAGE
S6_OUT, S6_CK = RESULTS / "s6_federated_training", CKPT / "s6_federated_training"


def tag(kind, k, cond):
    return f"{kind}_f{k}_{cond_name(cond)}_K{K}"


def run():
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    main = json.loads((S6_OUT / "main_model.json").read_text(encoding="utf-8"))
    kind, spec = main["kind"], main["spec"]
    ck.note("s6_federated_training main model (input)", {"kind": kind, "model": spec_name(spec)})

    need = [S6_OUT / f"{tag(kind, k, c)}_done.json" for k in range(FOLDS) for c in CONDITIONS]
    ck.eq(f"s6_federated_training K=5 runs of main model present ({FOLDS * len(CONDITIONS)})", [], [p.name for p in need if not p.exists()])
    if not all(p.exists() for p in need):
        return ck.finish()

    sel = {"K": K, "kind": kind, "reason": "K = 5 institutions, fixed before the main run."}
    write_json(OUT / "selected_K.json", sel)
    ck.note("selected K (fixed)", sel)

    rows = [json.loads((S6_OUT / f"{tag(kind, k, c)}_done.json").read_text(encoding="utf-8")) | {"kind": kind}
            for k in range(FOLDS) for c in CONDITIONS]
    res = pd.DataFrame(rows)
    res["cond"] = res["cond"].map(cond_name)
    res.to_csv(OUT / "fl_runs.csv", index=False)
    g = res.groupby(["K", "cond"])
    t4 = pd.DataFrame({"val_f1_mean": g["val_f1"].mean(), "val_f1_sd": g["val_f1"].std(),
                       "best_round_mean": g["best_round"].mean(), "best_round_max": g["best_round"].max(),
                       "late_best_round_n": g["best_round"].apply(lambda s: int((s > LATE).sum()))})
    st = pd.read_csv(RESULTS / "s3_folds" / "partition_stats.csv")
    st = st[(st["K"] == K) & st["cond"].isin([cond_name(c) for c in CONDITIONS])]
    s3cols = (["hellinger", "client_rows_min", "clients_benign_lt_1000", "targets_mean_all8"]
              + [f"targets_mean_{a}" for a in MAIN8] + [f"targets_zero_{a}" for a in MAIN8])
    ck.eq("s3_folds stats rows for (K=5, cond, fold)", len(CONDITIONS) * FOLDS, len(st))
    t4 = t4.join(st.groupby(["K", "cond"])[s3cols].mean()).reset_index()
    t4.to_csv(OUT / "validation_by_condition.csv", index=False)
    print("validation by condition, K=5 (mean over 5 folds):\n" + t4.set_index(["K", "cond"]).T.round(4).to_string(), flush=True)
    late = res[res["best_round"] > LATE][["fold", "cond", "K", "best_round"]]
    ck.note("runs with best round in 181-200 (possibly under-trained)", late.to_dict("records") or "none")

    rows = []
    dev = torch.device("cuda:0")
    for k in range(FOLDS):
        Z, meta, feat, rs = fold_data(k)
        te = rs == TEST
        y, lab = meta["y"].to_numpy()[te], meta["Label"].to_numpy()[te]
        Zt = Z[te]
        del Z
        for c in CONDITIONS:
            cpt = torch.load(S6_CK / f"{tag(kind, k, c)}_best.pt", map_location=dev)
            model = make_model(cpt["spec"], len(feat)).to(dev)
            model.load_state_dict(cpt["state_dict"])
            pred = (scores(model, Zt, dev) > THR).astype(int)
            m = metrics_from_pred(pred, y)
            for a in sorted(set(lab[y == 1])):
                m[f"detect_{a}"] = float(pred[lab == a].mean())
            rows.append({"fold": k, "kind": kind, "K": K, "cond": cond_name(c), "best_round": cpt["round"],
                         **{"test_" + a: b for a, b in m.items()}})
        print(f"fold {k} test metrics done", flush=True)
    tt = pd.DataFrame(rows)
    tt.to_csv(OUT / "test_by_fold.csv", index=False)
    cols = ["best_round", "test_f1", "test_precision", "test_recall", "test_fpr", "test_mcc"] + [f"test_detect_{a}" for a in MAIN8]
    print("main model test at K=5 (mean over 5 folds, report only):\n"
          + tt.groupby(["K", "cond"])[cols].mean().T.round(4).to_string(), flush=True)
    return ck.finish()
