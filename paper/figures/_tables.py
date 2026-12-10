"""Read the AS and RES summary (IID) from inputs/result_tables_iid.md, the seed 0-4 summary tables written by seed_report.py. Figure 2 and the extra M1/M1F figure use these values verbatim; no other source and no other metric."""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from paths import INPUTS  # noqa: E402

METHODS = ["M1", "M2", "M3", "M1F", "M2F", "M3F"]


def parse_cell(s):
    """'89.7 ± 0.7' / '100.0 (n=1)' / '35.7 ± 27.7 (n=4)' / '—' -> (mean, sd, n) or None"""
    s = s.replace("**", "").strip()
    if s in ("—", "-", ""):
        return None
    n = int(re.search(r"n=(\d+)", s).group(1)) if "n=" in s else 5
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", re.sub(r"\(n=\d+\)", "", s))]
    return (nums[0], nums[1] if len(nums) > 1 else 0.0, n)


def load_tables():
    """{(kind, metric, attack, method): (mean, sd, n_folds) or None}; kind in mlp/cnn, metric in AS/RES."""
    txt = (INPUTS / "result_tables_iid.md").read_text(encoding="utf-8").split("## 시드 0~4 종합")[1]
    out = {}
    for blk in txt.split("**시드 종합 · ")[1:]:
        kind = "mlp" if blk.startswith("MLP") else "cnn"
        met = "AS" if "공격성공률" in blk.split("\n")[0] else "RES"
        for ln in blk.split("\n"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            if len(c) == 7 and c[0] not in ("공격",) and not c[0].startswith("-"):
                name = "Total (8 attacks)" if "합계" in c[0] else c[0]
                for m, cell in zip(METHODS, c[1:]):
                    out[(kind, met, name, m)] = parse_cell(cell)
    return out
