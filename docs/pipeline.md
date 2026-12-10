# The nine stages

Each stage is one file in `src/`. s1-s3 write their data under `work/data/`; s3-s9 write into `results/<stage>/` and
s4-s6 into `checkpoints/<stage>/` (under `work/` in a new run). Every stage also writes `results/<stage>_checks.json`.
`reproduce.py` runs them; `src/README.md` shows how to run single stages.

| Stage | Does | Writes | Paper |
|---|---|---|---|
| `s1_raw_data` | copies the six raw files; checks the sizes of all six and the SHA-256 of `dataset.zip` against `configs/reference_data.json`; records package versions and GPUs | `work/data/raw/` | 5.1.1 |
| `s2_cleaning` | merges the five days and drops rows with empty, infinite or negative feature values | `work/data/interim/cleaned.pkl` (2,097,099 flows; 76 features plus identifier and `Label` columns) | 5.1.1 |
| `s3_folds` | label 1 = attack, 0 = BENIGN or "Attempted"; chooses the 8 attacks to be attacked (≥ 500 valid connections, `MIN_VALID`; the other attacks stay in the data as label 1); 5 connection-level folds (70/10/20 % train/val/test); per-fold scalers (`log1p`, standardisation on train); spreads train over K = 5 institutions (IID, and Dirichlet α = 1.0, 0.5, 0.1) | `work/data/processed/` (`meta.pkl`, `scaler_f{k}.json`, `partitions/`), `data_composition.csv`, `fold_shares.csv`, `partition_stats.csv`, `partition_clients.csv`, `partition_manifest.json` | 5.1.1-5.1.2 |
| `s4_consistency_rules` | checks the C2 rules on the real validation and test flows and on deliberately broken flows (500 per fold, cross-checked with tabularbench); builds extra judges not used for the paper's metrics | `f{k}_invariants.json`, `coherence_reliable.json`, `coherence_calibration_f{k}.npz`, `random_forest_f{k}.joblib`, check tables (`f{k}_rule_validity.csv`, `f{k}_mutation.csv`, ...) | 4.2, Table 1 |
| `s5_model_selection` | 10 central candidates (6 MLP, 4 1D-CNN) per fold, plus 2 repeat runs (52 trainings); best mean validation F1 per family: `mlp_L2_W128`, `cnn_C3_F32` | `selected_models.json`, `candidates*.csv`, `test_scores.csv`, `test_scores_summary.csv`, `{mlp,cnn}_f{k}_{arch}.pt` | 5.1.2 |
| `s6_federated_training` | FedAvg, K = 5, 200 rounds, 1 local epoch, model of the round with the lowest validation loss; 40 models plus 2 repeat runs; tests every model | `{mlp,cnn}_f{k}_{cond}_K5_best.pt`, `main_model.json`, `test_scores.csv`, `fl_runs.csv`, `val_f1_by_condition.csv`, `*_done.json` | 5.1.2 |
| `s7_institution_count` | records K = 5; summarises the main model's runs by condition | `selected_K.json`, `validation_by_condition.csv`, `test_by_fold.csv`, `fl_runs.csv` | 5.1.2 |
| `s8_fedevade_triad` | 210 cells (2 models × 4 conditions × 5 folds × 5 insiders, plus 10 central); in each, for each attack: targets, target points M1-M3 and M1F-M3F (and M4, M5, not in the paper), line search with correction, C1-C3, counts | `summary.csv` (13,440 rows), `raw_full.csv`, `raw_fold_client.csv`, `tables/overview_*.md`, `tables/per_institution/`, `cells/` (about 20 GB) | 3, 4, 5.2, 5.4 |
| `s9_without_correction` | the 50 IID cells again with M1N-M3N (correction off, stop at C1) | `summary.csv` (1,200 rows), `rq2_c2_violation.csv`, `rq2_c2_violation_by_fold.csv`, `cells/` | 5.3 |

The paper reports the IID condition. `paper/tables.py` turns the two `summary.csv` files into Tables 3-5
(`results/tables.md`); the overview files and `rq2_c2_violation*.csv` that s8 and s9 also write pool insiders
differently and are **not** the paper's numbers.

Shipped in this repository: the s4-s7 files that `reproduce.py attack` needs (listed in `results/README.md` and
`checkpoints/README.md`), both `summary.csv` files, `tables.md` and `tables.csv`, `data_composition.csv`,
`partition_stats.csv` and a copy of the fold scalers (`checkpoints/s3_folds/`). s7 cannot be rerun from these alone: it
reads the `*_done.json` files of s6, which are not shipped.
