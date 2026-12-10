import importlib
import json
import platform
import sys
import time

from src.lib.common import REPO, ROOT

sys.path.insert(0, str(REPO / "src" / "lib" / "external"))

STAGES = {
    "s1_raw_data": "src.s1_raw_data",
    "s2_cleaning": "src.s2_cleaning",
    "s3_folds": "src.s3_folds",
    "s4_consistency_rules": "src.s4_consistency_rules",
    "s5_model_selection": "src.s5_model_selection",
    "s6_federated_training": "src.s6_federated_training",
    "s7_institution_count": "src.s7_institution_count",
    "s8_fedevade_triad": "src.s8_fedevade_triad",
    "s9_without_correction": "src.s9_without_correction",
}


def main(cfg_path):

    cfg = json.loads(open(cfg_path, encoding="utf-8-sig").read())

    print("config:", json.dumps(cfg, ensure_ascii=False))
    print(f"python={platform.python_version()} FEDEVADE_WORK={ROOT}")

    total_fail = 0

    for name in cfg["stages"]:
        start_time = time.time()
        print(f"===== stage {name} =====")

        module_path = STAGES[name]
        stage = importlib.import_module(module_path)
        fail_count = stage.run()
        total_fail += fail_count

        seconds = time.time() - start_time
        print(f"===== stage {name} done in {seconds:.1f}s =====")

    if total_fail == 0:
        result = "ALL PASS"
    else:
        result = "CHECK FAILURES"
    print(f"SUMMARY stages={cfg['stages']} total_fail={total_fail} -> {result}")

    if total_fail == 0:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1])
