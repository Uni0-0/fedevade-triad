"""Regenerate the paper's result figures (Figures 2-4) and one extra figure that is not in the paper.

    python make_all.py              # figures only, from the snapshots in inputs/ (no raw results needed)
    python make_all.py --prepare    # first rebuild inputs/ from the raw experiment results (needs a new run in work/, or FEDEVADE_WORK)
    python make_all.py --check      # rebuild inputs/ into outputs/_check and compare with the snapshots (no overwrite)

Figure 1 is a hand-drawn diagram and has no code. Tables 3-5: python tables.py
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
PREPARE = ["p1_m1_m1f_pairs", "p2_bot_feature_change", "p3_bot_10targets", "p5_result_tables"]
FIGURES = ["fig2_as_res", "fig3_bot_scatter", "fig4_bot_10targets", "extra_m1_m1f"]


def run(folder, name, *args):
    print(f"--- {folder}/{name}.py", flush=True)
    env = {**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg",
           "PYTHONPATH": str(HERE)}
    subprocess.run([sys.executable, f"{name}.py", *args], cwd=HERE / folder, env=env, check=True)


def check():
    import filecmp

    import pandas as pd
    out = HERE / "outputs" / "_check"
    for p in PREPARE:
        run("prepare", p, "--out", str(out))
    bad = 0
    for f in sorted((HERE / "inputs").iterdir()):
        g = out / f.name
        if f.suffix == ".md":
            ok = filecmp.cmp(f, g, shallow=False)
        else:
            a, b = pd.read_csv(f), pd.read_csv(g)
            text = [c for c in a.columns if not pd.api.types.is_numeric_dtype(a[c])]
            key = text + [c for c in ("fold", "client", "tid", "sample") if c in a.columns and c not in text]
            a, b = a.sort_values(key).reset_index(drop=True), b.sort_values(key).reset_index(drop=True)
            num = a.select_dtypes("number").columns
            ok = a.shape == b.shape and a.drop(columns=num).equals(b.drop(columns=num)) and \
                float((a[num] - b[num]).abs().max().max()) < 1e-9
        bad += not ok
        print(f"{'MATCH' if ok else 'DIFF '}  {f.name}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    if "--prepare" in sys.argv:
        for p in PREPARE:
            run("prepare", p)
    for f in FIGURES:
        run("figures", f)
    print("figures written to", HERE / "outputs")
