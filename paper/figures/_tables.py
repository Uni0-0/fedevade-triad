"""Read the AS and RES values of Figure 2 (IID) from results/tables_iid.csv, written by tables.py.
Values are rounded as printed (one decimal; two or three below 0.1), so the figure shows the numbers of Tables 3 and 5."""
import csv
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from paths import SHIPPED  # noqa: E402


def shown(v):
    """the value as printed: 0.0, one decimal, or two/three decimals below 0.1"""
    if v == 0:
        return 0.0
    if abs(v) >= 0.1:
        return float(f"{v:.1f}")
    return float(f"{v:.2f}") if round(v, 2) > 0 else float(f"{v:.3f}")


def load_tables():
    """{(kind, metric, attack, method): (mean, sd, n_folds) or None}; kind in mlp/cnn, metric in AS/RES."""
    out = {}
    with open(SHIPPED / "tables_iid.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if (r["table"], r["metric"]) not in (("3", "AS"), ("S", "AS"), ("5", "RES")):
                continue
            n = int(r["nfold"] or 0)
            out[(r["model"], r["metric"], r["attack"], r["method"])] = (
                None if n == 0 else (shown(float(r["mean"])), shown(float(r["sd"])) if n > 1 else 0.0, n))
    return out
