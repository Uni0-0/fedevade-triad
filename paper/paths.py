"""Common paths for the paper's figure and table code.

WORK     : work folder of a new experiment run (work/, i.e. V6_ROOT). Override with FEDEVADE_WORK.
SHIPPED  : results of the paper's run, shipped with this repository (results/).
RESULTS  : WORK/results when a new run exists there, otherwise SHIPPED.
CELLS    : per-cell attack files (WORK only; about 20 GB, not shipped). Read by prepare/p1-p3.
INPUTS   : small CSV/MD snapshots that the figure scripts read (shipped).
OUTPUTS  : where the figure scripts write PNG/PDF/SVG.
"""
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
WORK = pathlib.Path(os.environ.get("FEDEVADE_WORK", REPO / "work"))
SHIPPED = REPO / "results"
RESULTS = WORK / "results" if (WORK / "results" / "s8" / "summary_all.csv").exists() else SHIPPED
CELLS = WORK / "results" / "s8" / "cells"              # main search (M1~M3, M1F~M3F), one file set per cell
RQ2 = RESULTS / "sup_rq2"                              # search without correction (M1N~M3N)
RESULT_MD = SHIPPED / "seed_report_iid.md"   # Tables 3-4: written by seed_report.py from RESULTS/s8
INPUTS = HERE / "inputs"
OUTPUTS = HERE / "outputs"
OUTPUTS.mkdir(exist_ok=True)
sys.path.insert(0, str(HERE))

ATTACKS = ["Bot", "SSH-Patator", "DoS slowloris", "DoS Slowhttptest", "FTP-Patator", "DoS GoldenEye", "DoS Hulk", "DDoS"]
FEATS = ["Flow Duration", "Total Fwd Packet", "Total Length of Fwd Packet", "Fwd Packet Length Max",
         "Fwd Packet Length Min", "Fwd IAT Total", "Fwd IAT Max", "Fwd IAT Min", "Fwd PSH Flags",
         "Fwd Header Length", "FWD Init Win Bytes", "Fwd Act Data Pkts"]      # the 12 sender-side features
UNIT = {"Flow Duration": "μs", "Fwd IAT Total": "μs", "Fwd IAT Max": "μs", "Fwd IAT Min": "μs",
        "Total Length of Fwd Packet": "bytes", "Fwd Packet Length Max": "bytes", "Fwd Packet Length Min": "bytes",
        "Fwd Header Length": "bytes", "FWD Init Win Bytes": "bytes"}
MODELS = [("mlp", "MLP"), ("cnn", "1D-CNN")]
FOLDS, INSIDERS = range(5), range(5)


def cell(kind, fold, client):
    """File stem of one cell (model x fold x insider) under IID with K = 5."""
    return f"{kind}_f{fold}_iid_K5_c{client}"
