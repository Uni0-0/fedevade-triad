# results/: results of the paper's run

What the experiment wrote in the paper's run, one folder per stage (`docs/pipeline.md`). `reproduce.py tables` and
`paper/` start from here, and `reproduce.py attack` copies the folders of s4-s7 into `work/results/` so that it does not
need to retrain.

| File | Written by | Used for |
|---|---|---|
| `s8_fedevade_triad/summary_all.csv` | stage s8 | **Tables 3 and 5** (via `paper/tables.py`). One row per cell × attack × method; columns in `docs/code_map.md` |
| `tables_iid.md`, `tables_iid.csv` | `paper/tables.py` | **Tables 3-5** as printed in the paper, plus the per-attack values of every target point (M1-M3, M1F-M3F) and the per-fold C1-C3 values of M1 and M1F. Figure 2 reads the CSV |
| `s9_without_correction/summary_all.csv` | stage s9 | **Table 4** (via `paper/tables.py`) |
| `s3_folds/data_composition.csv` | stage s3 | rows and valid connections per label; the 8 attacks with at least 500 valid connections (Section 5.1.1; PortScan: 147) |
| `s3_folds/partition_stats.csv` | stage s3 | institution sizes and label skew per fold and condition; read by s7 and s8 |
| `s4_consistency_rules/f{k}_invariants.json`, `s4_consistency_rules/coherence_reliable.json` | stage s4 | extra judges loaded by every attack cell |
| `s5_model_selection/selected.json` | stage s5 | the chosen architectures: `mlp_L2_W128`, `cnn_C3_F32` |
| `s6_federated_training/main_model.json` | stage s6 | the default model of an attack cell |
| `s6_federated_training/test_scores_by_fold.csv` | stage s6 | test scores of the federated models per fold and condition . The IID rows give Section 5.1.2: F1 98.27 ± 0.03 % (MLP) and 98.07 ± 0.09 % (1D-CNN), false positive rate 0.90 % and 1.00 % |
| `s7_institution_count/selected_K.json` | stage s7 | K = 5 |

A new run also writes Markdown overview tables to `s8_fedevade_triad/tables/`; they are not shipped and are not the
paper's numbers (see `docs/pipeline.md`, s8).
