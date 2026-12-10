"""inputs/result_tables_iid.md: AS and RES per attack and target point (IID, MLP and 1D-CNN), the input of Figure 2.

../seed_report.py writes these (from the stage s8 output) as the seed 0-4 summary tables at the end of
results/seed_report_iid.md (per cell value -> mean over insiders of a fold -> mean ± SD over folds).
This script only copies that file; Figure 2 and the extra M1/M1F figure read it verbatim.
The paper's Tables 3-5 are written by ../tables.py (same AS and RES values)."""
import shutil

from _common import out_dir
from paths import RESULT_MD

shutil.copyfile(RESULT_MD, out_dir() / "result_tables_iid.md")
print("copied", RESULT_MD)
