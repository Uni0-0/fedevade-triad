# paper/: tables and figures

| Paper | Script | Reads | Writes |
|---|---|---|---|
| Tables 3-5 | `tables.py` | `s8_fedevade_triad/` and `s9_without_correction/summary_all.csv` | `tables.md`, `.csv` (shipped copy in `../results/`) |
| Figure 2 | `fig2.py` | `../results/tables.csv` | `outputs/fig2.png` |
| Figure 3 | `fig3.py` | `inputs/fig3_distances.csv` | `outputs/fig3.png` |
| Figure 4 | `fig4.py` | `inputs/fig4_*.csv` | `outputs/fig4.png` |

The figure scripts also print the numbers quoted in Section 5.4.

```
python tables.py           # Tables 3-5 -> outputs/
python figures.py          # Figures 2-4 -> outputs/
```

`inputs/` holds small extracts of the per-cell files of s8 (about 20 GB, not shipped), made by `prepare/*.py`.
After a new run: `python figures.py --check` rebuilds them into `outputs/_check` and compares,
`python figures.py --prepare` replaces them. Results are read from `../work/results` (or `$FEDEVADE_WORK/results`)
if a new run exists there, otherwise from `../results` (`paths.py`).
