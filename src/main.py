import importlib
import json
import platform
import sys
import time

from src.lib.common import REPO, ROOT

sys.path.insert(0, str(REPO / "src" / "lib" / "external"))

STAGES = {
    "s0": "src.s0_prepare",
    "s1": "src.s1_clean",
    "s2": "src.s2_split",
    "s3": "src.s3_rulers",
    "s4": "src.s4_central",
    "s5": "src.s5_fl_model",
    "s6": "src.s6_fl_k",
    "s7": "src.s7_attack_pilot",
    "s8": "src.s8_tables",
    "sup_rq2": "src.sup_rq2",
}


def main(cfg_path):

    cfg = json.loads(open(cfg_path, encoding="utf-8-sig").read())

    print("config:", json.dumps(cfg, ensure_ascii=False))
    print(f"python={platform.python_version()} V6_ROOT={ROOT}")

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
