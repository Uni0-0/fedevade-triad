# paper/: tables and figures

| Paper | Script | Reads | Writes |
|---|---|---|---|
| Tables 3-5 | `tables.py` | `s8_fedevade_triad/summary.csv` and `s9_without_correction/summary.csv` (IID rows) | `tables.md`, `.csv` (shipped copy in `../results/`) |
| Figure 2 | `fig2.py` | `../results/tables.csv` | `outputs/fig2.png` |
| Figure 3 | `fig3.py` | `inputs/fig3_distances.csv` | `outputs/fig3.png` |
| Figure 4 | `fig4.py` | `inputs/fig4_values.csv`, `inputs/fig4_change.csv` | `outputs/fig4.png` |

`fig3.py` and `fig4.py` also print the numbers quoted in Section 5.4.

From `paper/`, in the figure environment (`../requirements-paper.txt`). From the repository folder,
`python reproduce.py tables` / `figures` do the same and also compare with the paper.

```
python tables.py           # Tables 3-5 -> outputs/
python figures.py          # Figures 2-4 -> outputs/
```

`inputs/` holds small extracts of the per-cell files of s8 (about 20 GB, not shipped), made by `prepare/*.py`.
After a new run: `python figures.py --check` rebuilds them into `outputs/_check` and compares,
`python figures.py --prepare` replaces them. `tables.py` reads `../work/results` (or `$FEDEVADE_WORK/results`) if a new
run exists there, otherwise `../results` (`paths.py`); `fig2.py` always reads the shipped `../results/tables.csv`.
