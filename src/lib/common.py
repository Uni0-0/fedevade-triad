import hashlib
import json
import os
from datetime import datetime
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]

ROOT = Path(os.environ.get("FEDEVADE_WORK", str(REPO / "work")))

RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
PROCESSED = ROOT / "data" / "processed"
CKPT = ROOT / "checkpoints"
RESULTS = ROOT / "results"


def load_reference():
    text = (REPO / "configs" / "reference_data.json").read_text(encoding="utf-8")
    return json.loads(text)


def sha256(path, chunk=4 * 1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, path)


class Checker:

    def __init__(self, stage):
        self.stage = stage
        self.rows = []
        self.notes = {}

    def eq(self, name, expected, actual):
        ok = expected == actual
        self.rows.append({"check": name, "expected": expected, "actual": actual, "ok": ok})
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {self.stage} {name}: expected={expected!r} actual={actual!r}")
        return ok

    def true(self, name, cond, detail=""):
        ok = bool(cond)
        self.rows.append({"check": name, "expected": True, "actual": detail or ok, "ok": ok})
        status = "PASS" if ok else "FAIL"
        extra = ": " + str(detail) if detail else ""
        print(f"[{status}] {self.stage} {name}{extra}")
        return ok

    def note(self, key, value):
        self.notes[key] = value
        print(f"[NOTE] {self.stage} {key}: {value!r}")

    def finish(self):
        n_fail = 0
        for r in self.rows:
            if not r["ok"]:
                n_fail += 1

        out = RESULTS / f"{self.stage}_checks.json"

        env = {}
        for k, v in os.environ.items():
            if k.startswith("FEDEVADE_"):
                env[k] = v

        write_json(out, {"stage": self.stage,
                         "time": datetime.now().isoformat(timespec="seconds"),
                         "env": env, "notes": self.notes, "checks": self.rows})

        n_pass = len(self.rows) - n_fail
        print(f"VERIFY {self.stage}: {n_pass} PASS / {n_fail} FAIL -> {out}")
        return n_fail


def _write_csv(df, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(f"{path}.tmp{os.getpid()}")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)
