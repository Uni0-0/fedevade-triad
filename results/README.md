# results/: results of the paper's run

What the experiment wrote in the paper's run. `reproduce.py tables` and `paper/` start from here, and
`reproduce.py attack` copies the s2-s6 files into `work/results/` so that it does not need to retrain.

| File | Written by | Used for |
|---|---|---|
| `s8/summary_all.csv` | stage s8 | **Tables 3 and 5** (via `paper/tables.py`). One row per cell × attack × method; columns in `docs/code_map.md` |
| `tables_iid.md`, `tables_iid.csv` | `paper/tables.py` | **Tables 3-5** as printed in the paper, plus the per-attack values of every target point (M1-M3, M1F-M3F) and the per-fold C1-C3 values of M1 and M1F. Figure 2 reads the CSV |
| `sup_rq2/summary_all.csv` | stage sup_rq2 | **Table 4** (via `paper/tables.py`) |
| `s2_partition_stats.csv` | stage s2 | client sizes and label skew per fold and condition; read by s6-s8 |
| `s3/f{k}_invariants.json`, `s3/coherence_reliable.json` | stage s3 | extra judges loaded by every attack cell |
| `s4/selected.json` | stage s4 | the chosen architectures: `mlp_L2_W128`, `cnn_C3_F32` |
| `s5/main_model.json` | stage s5 | the default model of an attack cell |
| `s5/table3_fl_by_fold.csv` | stage s5 | test scores of the federated models per fold and condition (the name is the code's, not a paper table). The IID rows give Section 5.1.2: F1 98.27 ± 0.03 % (MLP) and 98.07 ± 0.09 % (1D-CNN), false positive rate 0.90 % and 1.00 % |
| `s6/selected_K.json` | stage s6 | K = 5 |

A new run also writes Markdown overview tables to `s8/tables/`; they are not shipped and are not the paper's numbers
(see `docs/pipeline.md`, s8).
