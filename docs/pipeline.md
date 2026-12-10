# The nine stages

Each stage is one file in `src/`. It reads what earlier stages wrote and writes into `results/` and `checkpoints/`
folders of the same name (under `work/` in a new run), plus `<stage>_checks.json`. `reproduce.py` runs them;
`src/README.md` shows how to run single stages.

| Stage | Does | Writes | Paper |
|---|---|---|---|
| `s1_raw_data` | copies the six raw files, checks sizes and SHA-256 against `configs/reference_data.json` | `work/data/raw/` | 5.1.1 |
| `s2_cleaning` | merges the five days, drops rows with empty, infinite or negative values; label 1 = attack, 0 = BENIGN or "Attempted" | `work/data/interim/cleaned.pkl` (2,097,099 flows × 76 features) | 5.1.1 |
| `s3_folds` | keeps the 8 attacks with ≥ 500 valid connections; 5 connection-level folds (70/10/20 % train/val/test); per-fold scalers (`log1p`, standardisation on train); spreads train over K = 5 institutions (IID, and Dirichlet α = 1.0, 0.5, 0.1) | `work/data/processed/`, `data_composition.csv`, `partition_stats.csv` | 5.1.1-5.1.2 |
| `s4_consistency_rules` | checks the C2 rules on every real flow and with broken flows; builds extra judges not used for the paper's metrics | `f{k}_invariants.json`, coherence calibration, random forests (`random_forest_f{k}.joblib`) | 4.2, Table 1 |
| `s5_model_selection` | 10 central candidates (6 MLP, 4 1D-CNN) per fold; best mean validation F1 per family: `mlp_L2_W128`, `cnn_C3_F32` | `selected_models.json`, `{mlp,cnn}_f{k}_{arch}.pt` | 5.1.2 |
| `s6_federated_training` | FedAvg, K = 5, 200 rounds, 1 local epoch, model of the round with the lowest validation loss; tests every model | `{mlp,cnn}_f{k}_{cond}_K5_best.pt` (40), `main_model.json`, `test_scores.csv` | 5.1.2 |
| `s7_institution_count` | records K = 5 | `selected_K.json` | 5.1.2 |
| `s8_fedevade_triad` | 210 cells (2 models × 4 conditions × 5 folds × 5 insiders, plus 10 central); in each, for each attack: targets, target points M1-M3 and M1F-M3F, line search with correction, C1-C3, counts | `summary.csv` (shipped), `cells/` (about 20 GB, not shipped) | 3, 4, 5.2, 5.4 |
| `s9_without_correction` | the IID cells again with M1N-M3N (correction off, stop at C1) | `summary.csv` | 5.3 |

The paper reports the IID condition. `paper/tables.py` turns the two `summary.csv` files into Tables 3-5
(`results/tables.md`); the Markdown overview tables and `rq2_c2_violation*.csv` that s8 and s9 also write pool
insiders differently and are **not** the paper's numbers.

Shipped in this repository: the outputs of s4-s7 (needed by `reproduce.py attack`), both `summary.csv` files,
`data_composition.csv` and `partition_stats.csv`.
