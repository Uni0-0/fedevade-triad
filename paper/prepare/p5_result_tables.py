"""inputs/result_tables_iid.md: Tables 3 and 4 (AS and RES per attack and target point, IID, MLP and 1D-CNN).

../seed_report.py writes these (from the stage s8 output) as the seed 0-4 summary tables at the end of
results/seed_report_iid.md (per cell value -> mean over insiders of a fold -> mean ± SD over folds).
This script only copies that file; Figures 2 and 3 and the paper's Tables 3, 4 and 6 read it verbatim."""
import shutil

from _common import out_dir
from paths import RESULT_MD

shutil.copyfile(RESULT_MD, out_dir() / "result_tables_iid.md")
print("copied", RESULT_MD)
