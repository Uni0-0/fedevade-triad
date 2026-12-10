"""Data constants and readers for the stage s3_folds outputs, kept in one place so that s4_consistency_rules and later stages use the
same definitions."""
import json

import numpy as np
import pandas as pd

from src.lib.common import INTERIM, PROCESSED

NON_FEATURES = ["Flow ID", "Src IP", "Src Port", "Dst IP", "Dst Port", "Protocol", "Timestamp", "Label", "Day"]
SENDER12 = ["Flow Duration", "Total Fwd Packet", "Total Length of Fwd Packet", "Fwd Packet Length Max",
            "Fwd Packet Length Min", "Fwd IAT Total", "Fwd IAT Max", "Fwd IAT Min", "Fwd PSH Flags",
            "Fwd Header Length", "FWD Init Win Bytes", "Fwd Act Data Pkts"]
MAIN8 = ["FTP-Patator", "SSH-Patator", "DoS slowloris", "DoS Slowhttptest", "Bot",
         "DoS Hulk", "DDoS", "DoS GoldenEye"]
GROUPS = {"brute-force": ["FTP-Patator", "SSH-Patator"],
          "slow-DoS": ["DoS slowloris", "DoS Slowhttptest"],
          "botnet": ["Bot"],
          "volumetric-DoS": ["DoS Hulk", "DoS GoldenEye", "DDoS"]}
NONFUNCTIONAL = ["DoS Hulk"]
FOLDS = 5
CONDITIONS = ["iid", 1.0, 0.5, 0.1]
KS = [5]


def cond_name(c):
    return c if isinstance(c, str) else f"a{c}"


def load_features():
    df = pd.read_pickle(INTERIM / "cleaned.pkl")
    feat = [c for c in df.columns if c not in NON_FEATURES]
    return df, feat


def load_meta():
    return pd.read_pickle(PROCESSED / "meta.pkl")


def load_scaler(fold):
    return json.loads((PROCESSED / f"scaler_f{fold}.json").read_text(encoding="utf-8"))


def load_partition(fold, cond, K, part_dir="partitions"):
    return np.load(PROCESSED / part_dir / f"f{fold}_{cond_name(cond)}_K{K}.npy")
