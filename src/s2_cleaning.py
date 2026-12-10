"""Stage s2_cleaning: merge the five days, clean and label (-> data/interim/cleaned.pkl)."""
import os
from pathlib import Path

import numpy as np
import pandas as pd

from src.lib.common import INTERIM, RAW, Checker, load_reference

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
IDS = ["Flow ID", "Src IP", "Src Port", "Dst IP", "Dst Port", "Protocol", "Timestamp", "Label", "Day"]


def merge():
    frames = []
    columns = None
    for day in DAYS:
        df = pd.read_csv(RAW / f"{day}-WorkingHours.csv", encoding="latin-1", low_memory=False)
        if columns is None:
            columns = list(df.columns)
        elif list(df.columns) != columns:
            raise ValueError(f"{day}: columns differ from {DAYS[0]}")
        print(f"{day:<10} rows={len(df):>9,} cols={df.shape[1]}")
        df["Day"] = day
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def clean(df, ck):
    feat = [c for c in df.columns if c not in IDS]
    ck.eq("feature count", 76, len(feat))
    n0 = len(df)
    X = df[feat]

    bad_nan_inf = X.isna().any(axis=1) | np.isinf(X).any(axis=1)
    df = df[~bad_nan_inf]
    n1 = len(df)

    bad_neg = (df[feat] < 0).any(axis=1)
    df = df[~bad_neg]
    n2 = len(df)

    df = df.assign(Timestamp=pd.to_datetime(df["Timestamp"], format="%d/%m/%Y %I:%M:%S %p"))
    df = df.reset_index(drop=True)
    return df, feat, (n0 - n1, n1 - n2)


def run():
    ref = load_reference()["s2_cleaning"]
    ck = Checker("s2_cleaning")

    merged = merge()
    ck.eq("merged rows", ref["merged_rows"], len(merged))
    ck.eq("merged cols", ref["merged_cols"], merged.shape[1])

    df, feat, (r1, r2) = clean(merged, ck)
    del merged
    ck.eq("R1 removed (NaN/Inf)", ref["r1_removed"], r1)
    ck.eq("R2 removed (negative)", ref["r2_removed"], r2)
    ck.eq("cleaned rows", ref["cleaned_rows"], len(df))

    INTERIM.mkdir(parents=True, exist_ok=True)
    out = INTERIM / "cleaned.pkl"
    tmp = out.with_suffix(".pkl.tmp")
    df.to_pickle(tmp)
    tmp.replace(out)
    print(f"saved {out}")

    ref_path = Path(os.environ.get("FEDEVADE_CLEANED_REFERENCE", ref["cleaned_reference"]))
    if ref_path.exists():
        old = pd.read_pickle(ref_path)
        ck.eq("same shape as the reference cleaned.pkl", list(old.shape), list(df.shape))
        ck.eq("same columns as the reference", list(old.columns), list(df.columns))
        ck.eq("same dtypes as the reference", [str(t) for t in old.dtypes], [str(t) for t in df.dtypes])
        ck.true("identical values to the reference cleaned.pkl", old.reset_index(drop=True).equals(df))
        del old
    else:
        ck.note("reference cleaned.pkl comparison skipped (file not on this machine)", str(ref_path))

    counts = df["Label"].value_counts()
    print("label counts:\n" + counts.to_string())
    for lab, n in ref["label_counts"].items():
        ck.eq(f"label {lab}", n, int(counts.get(lab, 0)))
    att = counts[counts.index.str.endswith(" - Attempted")]
    print("Attempted labels:", att.to_dict())

    act0 = df["Fwd Act Data Pkts"] == 0
    len0 = df["Total Length of Fwd Packet"] == 0
    tab = pd.DataFrame({"act0": act0.groupby(df["Label"]).sum(),
                        "len0": len0.groupby(df["Label"]).sum(),
                        "n": df["Label"].value_counts()}).fillna(0).astype(int)
    print("empty-shell table (act0 = Fwd Act Data Pkts==0, len0 = Total Length of Fwd Packet==0):\n" + tab.to_string())
    for lab, (a, l) in ref["empty_shell"].items():
        ck.eq(f"empty-shell {lab} act0", a, int(tab.loc[lab, "act0"]) if lab in tab.index else 0)
        ck.eq(f"empty-shell {lab} len0", l, int(tab.loc[lab, "len0"]) if lab in tab.index else 0)
    att_tab = tab[tab.index.str.endswith(" - Attempted")]
    ck.true("all Attempted rows have zero forward bytes", bool((att_tab["len0"] == att_tab["n"]).all()),
            f"{int(att_tab['len0'].sum())}/{int(att_tab['n'].sum())}")

    is_att = ~((df["Label"] == "BENIGN") | df["Label"].str.endswith(" - Attempted"))
    proto = pd.crosstab(df["Label"].where(is_att, "benign-like"), df["Protocol"])
    print("protocol by label (6 = TCP, 17 = UDP, 0 = other):\n" + proto.to_string())
    proto_memo = {}
    for lab, row in proto.iterrows():
        proto_memo[lab] = {int(p): int(v) for p, v in row.items() if v}
    ck.note("protocol_by_label", proto_memo)
    return ck.finish()
