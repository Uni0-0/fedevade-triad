# results/: results of the paper's run

What the experiment wrote in the paper's run. `reproduce.py tables` and `paper/` start from here, and
`reproduce.py attack` copies the s2-s6 files into `work/results/` so that it does not need to retrain.

| File | Written by | Used for |
|---|---|---|
| `s8/summary_all.csv` | stage s8 | **Tables 3 and 5** (via `paper/tables.py`). One row per cell × attack × method; columns in `docs/code_map.md` |
| `s8/raw_seed_client.csv`, `s8/raw_full.csv` | stage s8 | the same counts regrouped (not needed for the paper) |
| `tables_iid.md`, `tables_iid.csv` | `paper/tables.py` | **Tables 3-5** as printed in the paper, plus the per-attack values of every target point (M1-M3, M1F-M3F) and the per-fold C1-C3 values of M1 and M1F |
| `seed_report_iid.md` | `paper/seed_report.py` | the per-fold / per-insider report; its last section ("시드 0~4 종합", seed 0-4 summary) is the AS/RES summary that Figure 2 reads |
| `sup_rq2/summary_all.csv` | stage sup_rq2 | **Table 4** (via `paper/tables.py`) |
| `sup_rq2/rq2_c2_violation*.csv` | stage sup_rq2 | pooled rates, **not** the paper's numbers (see `paper/README.md`) |
| `s2_partition_stats.csv` | stage s2 | client sizes and label skew per fold and condition; read by s6-s8 |
| `s3/f{k}_invariants.json`, `s3/coherence_reliable.json` | stage s3 | extra judges loaded by every attack cell |
| `s4/selected.json` | stage s4 | the chosen architectures: `mlp_L2_W128`, `cnn_C3_F32` |
| `s5/main_model.json` | stage s5 | the default model of an attack cell |
| `s6/selected_K.json` | stage s6 | K = 5 |

The report is in Korean (a "seed" (시드) there is a fold, a 기관 an insider); `paper/` reads its headings as written.
A new run also writes Markdown overview tables to `s8/tables/`; they are not shipped and are not the paper's numbers
(see `docs/pipeline.md`, s8).
