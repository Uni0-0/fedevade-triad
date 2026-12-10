# paper/: the paper's tables and figures

This folder turns experiment results into the paper's Tables 3-5 and Figures 2-4. The easiest way to run it is from
the repository folder: `python reproduce.py tables` and `python reproduce.py figures`.

## Tables 3-5

```
python tables.py                 # -> outputs/tables_iid.md and .csv (shipped copy: ../results/tables_iid.md and .csv)
```

`tables.py` reads `s8_fedevade_triad/summary_all.csv` and `s9_without_correction/summary_all.csv` (`--results DIR` to use another folder,
`--out DIR` to write elsewhere). Besides Tables 3-5 it writes the per-attack values of every target point and the
per-fold C1-C3 values of M1 and M1F.

## Figures 2-4: two steps

```
experiment results ──(1) prepare/──► inputs/ (small snapshots, shipped) ──(2) figures/──► outputs/ (PNG)
```

| Step | Scripts | Reads | Writes |
|---|---|---|---|
| 1. prepare | `prepare/p1`-`p3` | `s8_fedevade_triad/cells` of a new run in `../work/results` (about 20 GB, not shipped) | `inputs/*.csv` |
| 2. figures | `figures/fig2`-`fig4` | `inputs/`, and `../results/tables_iid.csv` for Figure 2 | `outputs/*.png` |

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
`results/s8_fedevade_triad/summary_all.csv` exists, results are read from that `results/` folder; otherwise from the shipped
`../results/`.

## Which file makes what

| Paper item | Script | Input | Output |
|---|---|---|---|
| Tables 3-5 (AS; CVR of M1N-M3N; RES and C1-C3 passed) | `tables.py` | `s8_fedevade_triad/summary_all.csv`, `s9_without_correction/summary_all.csv` | `tables_iid.md`, `tables_iid.csv` |
| Figure 2: AS and RES of M1 per attack | `figures/fig2_as_res.py` | `../results/tables_iid.csv` | `fig2_as_res.png` |
| Figure 3: Bot distance scatter; §5.4 n, 84 %/82 %, p, r | `figures/fig3_bot_scatter.py` | `m1_m1f_v_pairs_l2.csv` | `fig3_bot_scatter.png` |
| Figure 4: ten Bot targets; §5.4 Fwd IAT Min 509.9/13.3 μs | `figures/fig4_bot_10targets.py` | `bot_10targets_mlp_values.csv`, `bot_feature_abs_change.csv` | `fig4_bot_10targets_mlp.png` |
| Pairs for Figures 3-4 | `prepare/p1_m1_m1f_pairs.py` | `s8_fedevade_triad/cells/*_targets.csv` | `m1_m1f_v_pairs_l2.csv` |
| Bot per-feature change | `prepare/p2_bot_feature_change.py` | `s8_fedevade_triad/cells/*_targets.csv`, `*_samples.npz` | `bot_feature_abs_change.csv` |
| Ten Bot targets | `prepare/p3_bot_10targets.py` | `m1_m1f_v_pairs_l2.csv`, `*_samples.npz` | `bot_10targets_mlp_{selection,values}.csv` |

## How the numbers are averaged

Each value is computed per cell (one model × fold × insider; 2 × 5 × 5 cells under IID with K = 5). The insider
values of each fold are averaged, and the paper reports the mean ± sample SD of the 5 fold averages. Cells with a
zero denominator are left out, and † n=k is shown when fewer than 5 folds have a value. "Total (8 attacks)" adds the
counts of the 8 attacks in each cell before dividing. Counts in parentheses are means over the 25 runs of a model.

## Other files

- `paths.py`: where the results are (see above), the attack list, the 12 sender-side features, cell names.
- `figures/_fig2_values.py`: reads the AS and RES values of Figure 2 from `../results/tables_iid.csv`.
- `figstyle.py`: the matplotlib style of all figures. The style audit warnings it prints are informational.
- `make_all.py`: runs the steps (`--check`, `--prepare`).
