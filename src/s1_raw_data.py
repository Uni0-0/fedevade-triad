"""Stage s1_raw_data: copy the raw data, check its SHA-256 and record the environment."""
import os
import platform
import shutil
from importlib.metadata import version
from pathlib import Path

from src.lib.common import RAW, Checker, load_reference, sha256


def run():
    ref = load_reference()["s1_raw_data"]
    ck = Checker("s1_raw_data")

    src_dir = Path(os.environ.get("FEDEVADE_RAW", ref["raw_dir"]))

    csv_names = sorted(ref["csv_bytes"])
    names = ["dataset.zip"] + csv_names

    RAW.mkdir(parents=True, exist_ok=True)
    for name in names:
        src = src_dir / name
        dst = RAW / name
        if dst.exists() and dst.stat().st_size == src.stat().st_size:
            print(f"exists {dst} (not copied again; checked by SHA-256)")
        else:
            print(f"copy {src} -> {dst}")
            shutil.copy2(src, dst)

    hashes = {}
    for name in names:
        h_copy = sha256(RAW / name)
        h_src = sha256(src_dir / name)
        hashes[name] = h_copy
        ck.eq(f"{name} sha256 of the copy == source", h_src, h_copy)
    ck.note("sha256", hashes)

    ck.eq("zip bytes", ref["zip_bytes"], (RAW / "dataset.zip").stat().st_size)
    ck.eq("zip sha256", ref["zip_sha256"], hashes["dataset.zip"])
    for name, nbytes in ref["csv_bytes"].items():
        ck.eq(f"{name} bytes", nbytes, (RAW / name).stat().st_size)

    import torch
    pkgs = {"python": platform.python_version(), "torch": torch.__version__, "flwr": version("flwr"),
            "numpy": version("numpy"), "pandas": version("pandas"), "sklearn": version("scikit-learn"),
            "scipy": version("scipy")}
    ck.note("versions", pkgs)

    diff = {}
    for k, v_old in ref["versions"].items():
        if pkgs[k] != v_old:
            diff[k] = (v_old, pkgs[k])
    ck.note("versions differing from the paper's run (paper, now)", diff or "none")

    n_gpu = torch.cuda.device_count()
    ck.note("cuda available", torch.cuda.is_available())
    gpu_names = [torch.cuda.get_device_name(i) for i in range(n_gpu)]
    ck.note("gpu", gpu_names)
    if n_gpu != ref["gpu_count"]:
        ck.note("gpu count differs from the paper's run", (ref["gpu_count"], n_gpu))

    return ck.finish()
