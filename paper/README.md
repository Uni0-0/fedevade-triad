# paper/: the paper's figures and tables

This folder turns experiment results into the paper's Figures 2-5 and the data behind Tables 3-5. The easiest way to
run it is from the repository folder: `python reproduce.py figures` and `python reproduce.py tables`.

## How it works: two steps

```
experiment results ──(1) prepare/──► inputs/ (small snapshots, shipped) ──(2) figures/──► outputs/ (PNG, PDF, SVG)
```

| Step | Scripts | Reads | Writes |
|---|---|---|---|
| 1. prepare | `prepare/p1`-`p5` | `s8/cells` of a new run in `../work/results` (about 20 GB, not shipped), `sup_rq2/summary_all.csv`, `../results/seed_report_iid.md` | `inputs/*.csv`, `inputs/result_tables_iid.md` |
| 2. figures | `figures/fig2`-`fig5` | `inputs/` only | `outputs/` |

The snapshots in `inputs/` are shipped, so step 2 runs without any experiment results:

```
pip install -r ../requirements-paper.txt
python make_all.py               # step 2 only: figures -> outputs/
```

After your own run (top-level README, level 3), rebuild the snapshots from it:

```
python make_all.py --check       # rebuild inputs/ into outputs/_check and compare with the shipped snapshots
python make_all.py --prepare     # rebuild inputs/ in place, then the figures
```

Where the results are read from (`paths.py`): the work folder is `FEDEVADE_WORK` if set, else `../work`. If its
`results/s8/summary_all.csv` exists, results are read from that `results/` folder; otherwise from the shipped
`../results/`. The seed report that `prepare/p5` copies is always the shipped `../results/seed_report_iid.md`; to
check a report of your own run against it, use `python reproduce.py verify` from the repository folder.

## Which file makes what

| Paper item | Script | Input | Output |
|---|---|---|---|
| Figure 2: AS and RES of M1 per attack | `figures/fig2_as_res.py` | `result_tables_iid.md` | `fig2_as_res` |
| Figure 3: M1 vs M1F per attack (Section 5.4; not placed as an image in the submitted version) | `figures/fig3_m1_m1f.py` | `result_tables_iid.md` | `fig3_m1_m1f` |
| Figure 4: Bot distance scatter; §5.4 n, 84 %/82 %, p, r | `figures/fig4_bot_scatter.py` | `m1_m1f_v_pairs_l2.csv` | `fig4_bot_scatter` |
| Figure 5: ten Bot targets; §5.4 Fwd IAT Min 509.9/13.3 μs | `figures/fig5_bot_10targets.py` | `bot_10targets_mlp_values.csv`, `bot_feature_abs_change.csv` | `fig5_bot_10targets_mlp` |
| Tables 3-4 (AS, RES) | `seed_report.py`, then `prepare/p5_result_tables.py` (copy) | `s8/summary_all.csv` | `result_tables_iid.md` |
| Table 5 (CVR, M1N-M3N) | `prepare/p4_rq2_cvr.py` | `sup_rq2/summary_all.csv` | `rq2_cvr_iid.csv` |
| Pairs for Figures 4-5 | `prepare/p1_m1_m1f_pairs.py` | `s8/cells/*_targets.csv` | `m1_m1f_v_pairs_l2.csv` |
| Bot per-feature change | `prepare/p2_bot_feature_change.py` | `s8/cells/*_targets.csv`, `*_samples.npz` | `bot_feature_abs_change.csv` |
| Ten Bot targets | `prepare/p3_bot_10targets.py` | `m1_m1f_v_pairs_l2.csv`, `*_samples.npz` | `bot_10targets_mlp_{selection,values}.csv` |

Table 6 copies values from Tables 3-5.

## How the numbers are averaged

Each value is computed per cell (one model × fold × insider; 2 × 5 × 5 cells under IID with K = 5). The insider
values of each fold are averaged, and the paper reports the mean ± sample SD of the 5 fold averages. For RES, cells
with E = 0 are left out, and `n` is shown when fewer than 5 folds have a value. "Total (8 attacks)" adds the
counts of the 8 attacks in each cell before dividing.

`../results/sup_rq2/rq2_c2_violation.csv`, written by the experiment, pools insiders before dividing. It is **not**
the paper's number; Table 5 is `inputs/rq2_cvr_iid.csv`.

## Other files

- `paths.py`: where the results are (see above), the attack list, the 12 sender-side features, cell names.
- `seed_report.py`: writes the per-fold / per-insider report whose last section is Tables 3-4. Run it from a folder
  that holds `s8/summary_all.csv`: `cd ../results && python ../paper/seed_report.py ../paper/outputs/seed_report_iid.md iid`.
- `figstyle.py`: the matplotlib style of all figures. The style audit warnings it prints are informational.
- `make_all.py`: runs the steps (`--check`, `--prepare`).
