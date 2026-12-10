"""Stage s3_folds: attack selection, connection-level 5-fold split, scalers and federated client partitions."""
import numpy as np
import pandas as pd

from src.lib.common import PROCESSED, RESULTS, Checker, write_json
from src.lib.data import CONDITIONS, FOLDS, GROUPS, KS, MAIN8, NONFUNCTIONAL, SENDER12, cond_name, load_features
from src.lib.partition import (TEST, TRAIN, VAL, client_rows, connection_table, partition,
                               stratified_buckets, write_partition_record)
from src.lib.external.fedartml_hd import hellinger_distance

FOLD_SEED = 42
STAGE = "s3_folds"
OUT = RESULTS / STAGE
MIN_VALID = 10 * FOLDS * 10
SHARE_TOL = 0.02


def label_flags(df, feat):
    benign_like = (df["Label"] == "BENIGN") | df["Label"].str.endswith(" - Attempted")
    y = (~benign_like).astype("int8").to_numpy()
    shell = (y == 1) & (df["Total Length of Fwd Packet"] == 0).to_numpy()
    contra = (df.groupby(feat, sort=False)["Label"].transform("nunique") > 1).to_numpy()
    return y, shell, contra


def pick_main_attacks(df, ck):
    rows = []
    for lab, g in df.groupby("Label"):
        if lab == "BENIGN" or lab.endswith(" - Attempted"):
            continue
        n_valid = int(g["valid"].sum())
        rows.append({"label": lab, "rows": len(g), "shell": int(g["shell"].sum()), "contra": int(g["contra"].sum()),
                     "valid": n_valid, "valid_per_insider_K10_iid": n_valid / FOLDS / 10,
                     "included": n_valid >= MIN_VALID,
                     "group": next((k for k, v in GROUPS.items() if lab in v), ""),
                     "nonfunctional": lab in NONFUNCTIONAL,
                     "tcp_rows": int((g["Protocol"] == 6).sum())})
    t = pd.DataFrame(rows).sort_values("rows", ascending=False)
    print("table 1 (data composition):\n" + t.to_string(index=False))
    t.to_csv(OUT / "data_composition.csv", index=False)
    ck.eq("attacks passing valid >= 500 == design 8", sorted(MAIN8), sorted(t.loc[t["included"], "label"]))
    m = t.set_index("label").loc[MAIN8]
    ck.true("all 8 main attacks are TCP-only", bool((m["tcp_rows"] == m["rows"]).all()))
    return t


def make_folds(df, ck):
    conn = connection_table(df)
    labels = conn["rep_label"].to_numpy()
    n = conn["n"].to_numpy()
    fold = stratified_buckets(labels, n, np.arange(FOLDS) / FOLDS, np.random.default_rng(FOLD_SEED))
    row_conn = conn.index.get_indexer(df["Flow ID"])
    ck.true("every row mapped to a connection", bool((row_conn >= 0).all()))
    ck.note("connections", len(conn))
    splits = {}
    for k in range(FOLDS):
        s = np.where(fold == k, TEST, TRAIN).astype(np.int8)
        rest = np.flatnonzero(fold != k)
        inner = stratified_buckets(labels[rest], n[rest], [0.0, 1 / 8], np.random.default_rng(k))
        s[rest[inner == 0]] = VAL
        splits[k] = s
    return conn, fold, row_conn, splits


def check_fold(df, rs, ck, k):
    fid = df["Flow ID"].to_numpy()
    ids = {p: set(fid[rs == p]) for p in (TRAIN, VAL, TEST)}
    ck.eq(f"f{k} connection overlap train&val, train&test, val&test", [0, 0, 0],
          [len(ids[TRAIN] & ids[VAL]), len(ids[TRAIN] & ids[TEST]), len(ids[VAL] & ids[TEST])])
    rows = []
    lab = df["Label"].to_numpy()
    for a in ["BENIGN"] + MAIN8:
        s = rs[lab == a]
        rows.append({"fold": k, "label": a, "rows": len(s),
                     "test_share": float((s == TEST).mean()),
                     "val_share_of_rest": float((s == VAL).sum() / max(1, (s != TEST).sum()))})
    t = pd.DataFrame(rows).set_index("label")
    ck.true(f"f{k} test share within 0.2 ± {SHARE_TOL} (benign + 8)",
            bool(((t["test_share"] - 0.2).abs() <= SHARE_TOL).all()), t["test_share"].round(3).to_dict())
    ck.true(f"f{k} val share within 0.125 ± {SHARE_TOL} (benign + 8)",
            bool(((t["val_share_of_rest"] - 0.125).abs() <= SHARE_TOL).all()), t["val_share_of_rest"].round(3).to_dict())
    return t.reset_index()


def make_scaler(X, is_train, ck, k):
    L = np.log1p(X)
    mean = L[is_train].mean(axis=0)
    std = L[is_train].std(axis=0, ddof=1)
    ck.eq(f"f{k} zero-std features in train", 0, int((std == 0).sum()))
    std = np.where(std == 0, 1.0, std)
    idx = np.random.default_rng(0).choice(len(X), 100_000, replace=False)
    Z = (L[idx] - mean) / std
    ck.true(f"f{k} no NaN/Inf after scaling (100k sample)", bool(np.isfinite(Z).all()))
    back = np.expm1(Z * std + mean)
    err = float((np.abs(back - X[idx]) / np.clip(np.abs(X[idx]), 1, None)).max())
    ck.true(f"f{k} inverse transform max relative error < 1e-9", err < 1e-9, f"{err:.1e}")
    return {"mean": mean.tolist(), "std": std.tolist()}


def client_label_table(client_sel, lab_sel, K, columns):
    return pd.crosstab(client_sel, lab_sel).reindex(index=range(K), columns=columns, fill_value=0)


def summarize_partition(lab, valid, rs, client, K, k, cond):
    tr = rs == TRAIN
    labels = sorted(np.unique(lab))
    tab = client_label_table(client[tr], lab[tr], K, labels)
    dist = tab.to_numpy(dtype=float)
    sizes = dist.sum(axis=1)
    hd = hellinger_distance(dist / np.clip(sizes[:, None], 1, None))
    share = dist / np.clip(dist.sum(axis=0, keepdims=True), 1, None)

    te = (rs == TEST) & valid
    tt = client_label_table(client[te], lab[te], K, MAIN8)

    att_cols = [c for c in labels if c != "BENIGN" and not c.endswith(" - Attempted")]
    att_ratio = tab[att_cols].sum(axis=1).to_numpy() / np.clip(sizes, 1, None)

    main8_cols = [labels.index(a) for a in MAIN8]
    main8_share = share[:, main8_cols]
    max_share_main8 = float(main8_share.max(axis=0).mean())

    row = {"fold": k, "cond": cond_name(cond), "K": K, "hellinger": hd,
           "max_client_share_main8": max_share_main8,
           "client_rows_cv": float(sizes.std() / sizes.mean()),
           "attack_ratio_min": float(att_ratio.min()), "attack_ratio_median": float(np.median(att_ratio)),
           "attack_ratio_max": float(att_ratio.max()),
           "client_rows_min": int(sizes.min()), "client_rows_median": float(np.median(sizes)),
           "client_benign_min": int(tab["BENIGN"].min()),
           "clients_benign_lt_1000": int((tab["BENIGN"] < 1000).sum()),
           "targets_mean_all8": float(tt.sum(axis=1).mean())}
    for a in MAIN8:
        row[f"no_train_{a}"] = int((tab[a] == 0).sum())
        row[f"targets_mean_{a}"] = float(tt[a].mean())
        row[f"targets_zero_{a}"] = int((tt[a] == 0).sum())
    return row


def build_labels_pick_attacks(df, feat, ck):
    y, shell, contra = label_flags(df, feat)
    df["y"], df["shell"], df["contra"] = y, shell, contra
    df["valid"] = ~shell & ~contra
    t1 = pick_main_attacks(df, ck)
    ck.note("valid flows by attack", t1.set_index("label")["valid"].to_dict())


def make_folds_and_scalers(df, feat, ck):
    conn, fold_conn, row_conn, splits = make_folds(df, ck)
    meta = df[["Flow ID", "Label", "y", "shell", "contra", "valid", "Protocol", "Dst Port"]].copy()
    meta["fold"] = fold_conn[row_conn]
    h = pd.util.hash_pandas_object(df[feat + ["y"]], index=False).to_numpy()
    X = df[feat].to_numpy(dtype="float64")
    ck.true("no negative values before log", bool((X >= 0).all()))
    fold_tabs = []
    for k in range(FOLDS):
        rs = splits[k][row_conn]
        meta[f"split_f{k}"] = rs
        fold_tabs.append(check_fold(df, rs, ck, k))
        scaler = make_scaler(X, rs == TRAIN, ck, k)
        write_json(PROCESSED / f"scaler_f{k}.json", {"fold": k, "features": feat, **scaler})
        train_hashes = np.unique(h[rs == TRAIN])
        dup = (rs == TEST) & np.isin(h, train_hashes)
        meta[f"dup_f{k}"] = dup
        ck.note(f"f{k} rows train/val/test", [int((rs == p).sum()) for p in (TRAIN, VAL, TEST)])
        ck.note(f"f{k} test rows identical to a train row", f"{int(dup.sum())}/{int((rs == TEST).sum())}")
    pd.concat(fold_tabs).to_csv(OUT / "fold_shares.csv", index=False)
    del X
    return meta, conn, row_conn, splits


def partition_into_clients(df, conn, splits, row_conn, meta, ck):
    conn_label = conn["rep_label"].to_numpy()
    lab, valid = df["Label"].to_numpy(), df["valid"].to_numpy()
    flow_ids = df["Flow ID"].to_numpy()
    stats, bad, client_record = [], [], []
    for k in range(FOLDS):
        rs = meta[f"split_f{k}"].to_numpy()
        for cond in CONDITIONS:
            for K in KS:
                client_conn = partition(conn_label, splits[k], cond, K, seed=k)
                client = client_conn[row_conn]
                if k == 0 and K == 5 and cond in (1.0, 0.5):
                    again = partition(conn_label, splits[k], cond, K, seed=k)[row_conn]
                    ck.true(f"partition reproducible with same seed (f0, {cond_name(cond)}, K5)", bool((again == client).all()))
                if not ((client >= 0).all() and (client < K).all()):
                    bad.append(f"f{k}_{cond_name(cond)}_K{K}")
                np.save(PROCESSED / "partitions" / f"f{k}_{cond_name(cond)}_K{K}.npy", client)
                n_conn = np.bincount(client_conn[splits[k] == TRAIN], minlength=K)
                stats.append({**summarize_partition(lab, valid, rs, client, K, k, cond),
                              "train_conn_min": int(n_conn.min())})
                client_record.extend(client_rows(flow_ids, lab, rs, client, K, k, cond))
        print(f"fold {k}: partitions saved")
    ck.eq("partitions with a row outside [0, K)", [], bad)
    st = pd.DataFrame(stats)
    ck.true("every client has train rows (saved partitions)", bool((st["client_rows_min"] > 0).all()),
            f"min={int(st['client_rows_min'].min())}")
    ck.true(f"all {len(CONDITIONS) * len(KS) * FOLDS} label-skew/IID partitions made, every client >= 10 train connections",
            bool(len(st) == len(CONDITIONS) * len(KS) * FOLDS and (st["train_conn_min"] >= 10).all()))
    st.to_csv(OUT / "partition_stats.csv", index=False)
    rec = write_partition_record(client_record, STAGE)
    ck.eq("client record rows == conds x K x folds x K-clients",
          len(CONDITIONS) * len(KS) * FOLDS * sum(KS), len(rec))
    tr_cols = [c for c in rec.columns if c.startswith("train_n_")]
    ck.true("per-client train label counts sum to train_rows",
            bool((rec[tr_cols].sum(axis=1).to_numpy() == rec["train_rows"].to_numpy()).all()))
    summ = st.groupby(["K", "cond"]).agg(hellinger=("hellinger", "mean"), hellinger_sd=("hellinger", "std"),
                                         max_share=("max_client_share_main8", "mean"),
                                         size_cv=("client_rows_cv", "mean"),
                                         att_ratio_min=("attack_ratio_min", "mean"),
                                         att_ratio_max=("attack_ratio_max", "mean"),
                                         rows_min=("client_rows_min", "min"),
                                         benign_lt_1000=("clients_benign_lt_1000", "mean"),
                                         targets_all8=("targets_mean_all8", "mean"),
                                         targets_bot=("targets_mean_Bot", "mean"),
                                         targets_slowhttp=("targets_mean_DoS Slowhttptest", "mean"))
    print("partition summary (mean over folds):\n" + summ.round(3).to_string())
    ck.note("hellinger mean by K, cond", {f"K{K}_{c}": round(v, 3) for (K, c), v in summ["hellinger"].items()})


def run():
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    (PROCESSED / "partitions").mkdir(parents=True, exist_ok=True)
    df, feat = load_features()
    ck.eq("feature count", 76, len(feat))
    ck.true("sender-side 12 features present", all(c in feat for c in SENDER12))

    build_labels_pick_attacks(df, feat, ck)
    meta, conn, row_conn, splits = make_folds_and_scalers(df, feat, ck)
    partition_into_clients(df, conn, splits, row_conn, meta, ck)

    tmp = PROCESSED / "meta.pkl.tmp"
    meta.to_pickle(tmp)
    tmp.replace(PROCESSED / "meta.pkl")
    print(f"saved {PROCESSED / 'meta.pkl'} {meta.shape}")
    return ck.finish()
