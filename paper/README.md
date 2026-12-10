# paper/: tables and figures

| Paper | Script | Reads | Writes |
|---|---|---|---|
| Tables 3-5 | `tables.py` | `s8_fedevade_triad/` and `s9_without_correction/summary_all.csv` | `tables_iid.md`, `.csv` (shipped copy in `../results/`) |
| Figure 2 | `figures/fig2_as_res.py` | `../results/tables_iid.csv` | `outputs/fig2_as_res.png` |
| Figure 3 | `figures/fig3_bot_scatter.py` | `inputs/m1_m1f_v_pairs_l2.csv` | `outputs/fig3_bot_scatter.png` |
| Figure 4 | `figures/fig4_bot_10targets.py` | `inputs/bot_*.csv` | `outputs/fig4_bot_10targets_mlp.png` |

The figure scripts also print the numbers quoted in Section 5.4.

```
python tables.py           # Tables 3-5 -> outputs/
python make_all.py         # Figures 2-4 -> outputs/
```

`inputs/` holds small extracts of the per-cell files of s8 (about 20 GB, not shipped), made by `prepare/p1`-`p3`.
After a new run: `python make_all.py --check` rebuilds them into `outputs/_check` and compares,
`python make_all.py --prepare` replaces them. Results are read from `../work/results` (or `$FEDEVADE_WORK/results`)
if a new run exists there, otherwise from `../results` (`paths.py`).
