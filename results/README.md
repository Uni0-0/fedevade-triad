# results/: results of the paper's run

One folder per stage (`../docs/pipeline.md`); `reproduce.py attack` reuses the folders of s4-s7 and
`s3_folds/partition_stats.csv`.

| File | Used for |
|---|---|
| `tables.md`, `tables.csv` | **Tables 3-5**, the per-attack values of every target point, per-fold C1-C3 of M1 and M1F (`tables.md` only); `tables.csv` is read by `paper/fig2.py` |
| `s8_fedevade_triad/summary.csv` | Tables 3 and 5 (one row per cell × attack × method; columns: `../docs/code_map.md`) |
| `s9_without_correction/summary.csv` | Table 4 |
| `s3_folds/data_composition.csv` | Section 5.1.1: rows and valid connections per attack label, and which were included (PortScan: 147) |
| `s3_folds/partition_stats.csv` | institution sizes and label skew; read by s7 and s8 |
| `s4_consistency_rules/` | extra judges loaded by every attack cell |
| `s5_model_selection/selected_models.json` | the chosen models `mlp_L2_W128`, `cnn_C3_F32` |
| `s6_federated_training/test_scores.csv` | Section 5.1.2: test F1 98.27 ± 0.03 % (MLP), 98.07 ± 0.09 % (1D-CNN), false positive rate 0.90 %, 1.00 % (IID rows) |
| `s7_institution_count/selected_K.json` | K = 5; read by s8 and s9 (with `selected_models.json`) |
| `s6_federated_training/main_model.json` | the main model (MLP); read by s7, and by `src.lib.attack` when run by hand without `ckpt` |
