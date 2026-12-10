"""Connection-level stratified split (5-fold cross-validation and validation part) and the federated
client partitions (IID and Dirichlet)."""
import hashlib

import numpy as np
import pandas as pd

from src.lib.common import RESULTS, load_reference, write_json
from src.lib.data import cond_name

TRAIN, VAL, TEST = 0, 1, 2


def connection_table(df):
    freq = df["Label"].value_counts()
    order = np.argsort(df["Label"].map(freq).to_numpy(), kind="stable")
    rep = pd.DataFrame({"Flow ID": df["Flow ID"].to_numpy()[order],
                        "rep_label": df["Label"].to_numpy()[order]}).drop_duplicates("Flow ID").set_index("Flow ID")
    rep["n"] = df["Flow ID"].value_counts().reindex(rep.index).to_numpy()
    return rep


def stratified_buckets(labels, n, edges, rng):
    labels = np.asarray(labels)
    out = np.full(len(labels), -1, dtype=np.int8)
    edges = np.asarray(edges, dtype=float)
    for lab in sorted(np.unique(labels)):
        idx = rng.permutation(np.flatnonzero(labels == lab))
        w = n[idx].astype(float)
        start = (np.cumsum(w) - w) / w.sum()
        out[idx] = np.searchsorted(edges, start, side="right") - 1
    assert (out >= 0).all()
    return out


def partition(conn_label, conn_split, alpha, K, seed):
    rng = np.random.default_rng(seed)
    return _assign(conn_label, conn_split, alpha, K, rng)


def _assign(conn_label, conn_split, alpha, K, rng):
    client = np.full(len(conn_label), -1, dtype=np.int16)
    for label in sorted(np.unique(conn_label)):
        p = np.full(K, 1.0 / K) if alpha == "iid" else rng.dirichlet([alpha] * K)
        for r in (TRAIN, VAL, TEST):
            ids = np.flatnonzero((conn_label == label) & (conn_split == r))
            if len(ids) == 0:
                continue
            ids = rng.permutation(ids)
            cuts = np.round(np.cumsum(p) * len(ids)).astype(int)[:-1]
            for k, part in enumerate(np.split(ids, cuts)):
                client[part] = k
    assert (client >= 0).all()
    return client


def _hash(flow_ids, mask):
    sel = np.unique(flow_ids[mask])
    return hashlib.sha256("\n".join(map(str, sel.tolist())).encode()).hexdigest()[:16]


def _key(label):
    return str(label).replace(" ", "_").replace("-", "_")


def client_rows(flow_ids, lab, rs, client, K, k, cond):
    labels = sorted(np.unique(lab))
    rows = []
    for c in range(K):
        m = client == c
        tr = m & (rs == TRAIN)
        tr_n = int(tr.sum())
        row = {"cond": cond_name(cond), "fold": k, "K": K, "client": c,
               "train_rows": tr_n, "val_rows": int((m & (rs == VAL)).sum()),
               "test_rows": int((m & (rs == TEST)).sum()),
               "train_assign_hash": _hash(flow_ids, tr)}
        for a in labels:
            n = int((tr & (lab == a)).sum())
            row[f"train_n_{_key(a)}"] = n
            row[f"train_ratio_{_key(a)}"] = (n / tr_n) if tr_n else 0.0
        rows.append(row)
    return rows


def write_partition_record(rows, stage, extra=None):
    out = RESULTS / stage
    out.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_csv(out / "partition_clients.csv", index=False)
    raw_ref = load_reference()["s1_raw_data"]
    manifest = {
        "stage": stage,
        "dataset": "CIC-IDS2017 (Engelen et al. 2021 relabelled version), Attempted labels included",
        "raw_dir": raw_ref["raw_dir"],
        "zip_sha256": raw_ref["zip_sha256"], "zip_bytes": raw_ref["zip_bytes"], "csv_bytes": raw_ref["csv_bytes"],
        "seed_rule": "seed = fold number k (0-4)", "fold_seed": 42,
        "partition_method": "NIID-Bench per-label Dir(alpha); IID = 1/K per label",
        "conditions": sorted(df["cond"].unique().tolist()), "K": sorted(int(x) for x in df["K"].unique()),
        "n_client_rows": len(df),
        "assign_hash_by_cond_fold_client": {
            f'{r["cond"]}_f{r["fold"]}_K{r["K"]}_c{r["client"]}': r["train_assign_hash"]
            for r in df.to_dict("records")},
    }
    if extra:
        manifest.update(extra)
    write_json(out / "partition_manifest.json", manifest)
    return df
