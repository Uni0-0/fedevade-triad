"""Shared helpers for prepare/*.py: output directory (default inputs/, or --out DIR to compare with the snapshot)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from paths import INPUTS  # noqa: E402


def out_dir():
    if "--out" in sys.argv:
        d = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
        d.mkdir(parents=True, exist_ok=True)
        return d
    return INPUTS
