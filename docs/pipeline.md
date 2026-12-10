# Pipeline: from raw data to the paper's tables

The experiment is a chain of nine **stages**, `s1` to `s9`. Each stage is one file in `src/` whose name says what it
does (for example `s3_folds.py`). A stage reads what earlier stages wrote, writes its outputs into a folder of the same
name (`results/s3_folds/`, `checkpoints/s6_federated_training/`, ...), and records its checks in
`work/results/<stage>_checks.json`. `src/main.py` runs the stages listed in a small JSON file, for example
`{"stages": ["s2_cleaning", "s3_folds"]}`. You normally do not call it yourself: `reproduce.py attack` / `full` does.

| Stage | File in `src/` | What it does | Paper |
|---|---|---|---|
| s1 | `s1_raw_data.py` | copies the raw files and checks their hashes | 5.1.1 |
| s2 | `s2_cleaning.py` | merges the five days, removes broken rows, labels | 5.1.1 |
| s3 | `s3_folds.py` | chooses the 8 attacks, makes the 5 folds, scalers and institution partitions | 5.1.1-5.1.2 |
| s4 | `s4_consistency_rules.py` | checks the 49 consistency rules on real flows; builds the extra judges | 4.2, Table 1 |
| s5 | `s5_model_selection.py` | trains 10 central candidates, picks the MLP and the 1D-CNN | 5.1.2 |
| s6 | `s6_federated_training.py` | trains the global models with federated learning | 5.1.2 |
| s7 | `s7_institution_count.py` | records the number of institutions, K = 5 | 5.1.2 |
| s8 | `s8_fedevade_triad.py` | runs FedEvade and judges with TRIAD in every cell | 3, 4, 5.2, 5.4; Tables 3, 5; Figures 2-4 |
| s9 | `s9_without_correction.py` | the same search with correction turned off | 5.3; Table 4 |

```
data/raw/  (6 files of CIC-IDS2017)
   │
   s1  copy + SHA-256 check ─────────────► work/data/raw/
   s2  merge 5 days, clean, label ───────► work/data/interim/cleaned.pkl     (2,097,099 flows x 76 features)
   s3  8 attacks, 5 folds, scalers,
       institution partitions ───────────► work/data/processed/, results/s3_folds/
   │
   s4  consistency rules, extra judges ──► checkpoints/s4_consistency_rules/, results/s4_consistency_rules/   (shipped)
   s5  10 central candidates x 5 folds ──► checkpoints/s5_model_selection/, results/s5_model_selection/       (shipped)
   s6  federated MLP and 1D-CNN ─────────► checkpoints/s6_federated_training/, results/s6_federated_training/ (shipped)
   s7  number of institutions K = 5 ─────► results/s7_institution_count/                                    (shipped)
   │
   s8  FedEvade + TRIAD, 210 cells ──────► results/s8_fedevade_triad/summary_all.csv      (shipped) ──► Tables 3, 5, Figures 2-4
   s9  search without correction ────────► results/s9_without_correction/summary_all.csv  (shipped) ──► Table 4
```

`work/` is the experiment's own folder (set by `FEDEVADE_WORK`; `reproduce.py` uses `work/` in the repository).
**On this page, `results/...` and `checkpoints/...` under a stage mean `work/results/...` and
`work/checkpoints/...` of your run.** The repository's own `results/` and `checkpoints/` folders hold the same files
from the paper's run (those marked "shipped" above).

Which stages each level runs:

| Level | Stages | Reuses from the repository |
|---|---|---|
| `reproduce.py attack` | s1, s2, s3, s8, s9 | the folders of s4-s7 in `checkpoints/` and `results/` |
| `reproduce.py full` | s1-s9 | nothing |

---

## s1 · raw data (`src/s1_raw_data.py`) — paper 5.1.1

- **Reads:** `data/raw/` (or `$FEDEVADE_RAW`): `dataset.zip` and the five `*-WorkingHours.csv` files.
- **Does:** copies them to `work/data/raw/`, computes their SHA-256, checks the size of every file and the hash of
  `dataset.zip` against `configs/reference_data.json` (`data/README.md` lists the hashes of all six files, for checking
  by hand), records library versions and GPUs.
- **Writes:** `work/data/raw/`, `work/results/s1_raw_data_checks.json`.

## s2 · cleaning (`src/s2_cleaning.py`) — paper 5.1.1

- **Does:** merges Monday-Friday; drops rows with empty or infinite values and rows with negative features; label
  `y = 1` for attacks, `y = 0` for BENIGN and for "Attempted" records (attempts that never got through).
- **Writes:** `work/data/interim/cleaned.pkl` (the 76 numeric features plus identifiers). Checks: row and label
  counts against `configs/reference_data.json`.
- **Time:** about 20 s.

## s3 · folds (`src/s3_folds.py`) — paper 5.1.1-5.1.2

- **Chooses the attacks:** attack types with at least 500 valid (established) connections: Bot, FTP-Patator,
  SSH-Patator, DoS slowloris, DoS Slowhttptest, DoS Hulk, DoS GoldenEye, DDoS (`data_composition.csv`; PortScan has
  147 valid connections and is left out).
- **5 folds:** stratified and **connection-level** (all records of one connection go to the same part) so that near
  copies cannot leak from training into test: 70 % train, 10 % validation, 20 % test.
- **Scalers:** per fold, `log1p` then standardisation, fitted on the training part only.
- **Institution partitions:** for each fold, the training data is spread over K = 5 institutions: IID, and Dirichlet
  α = 1.0, 0.5, 0.1 (label skew). The paper reports IID.
- **Writes:** `work/data/processed/meta.pkl` (labels, split and partition columns per fold), `scaler_f{0-4}.json`,
  `partitions/f{k}_{cond}_K5.npy`; in `results/s3_folds/`: `data_composition.csv`, `partition_stats.csv`,
  `fold_shares.csv`, `partition_clients.csv`, `partition_manifest.json`.
- **Known result:** two checks fail (features with zero variance in folds 2 and 4); expected.
- **Time:** about 4 min.

## s4 · consistency rules (`src/s4_consistency_rules.py`) — paper 4.2, Table 1

- **Does:** checks the C2 rules of `src/lib/flow_rules.py` on real flows (every real flow must pass them) and with
  mutation tests (broken flows must fail). It also builds three extra judges that are recorded for every attack but
  are **not used for the paper's metrics**: mined feature invariants (the `*_strict` columns), a conformal coherence
  test (`src/lib/coherence.py`) and a random-forest attack classifier.
- **Writes:** `results/s4_consistency_rules/f{k}_invariants.json`, `coherence_reliable.json`, validation tables;
  `checkpoints/s4_consistency_rules/` (coherence calibration, random forests).
- s8 loads these files, so they are shipped.

## s5 · model selection (`src/s5_model_selection.py`) — paper 5.1.2

- **Does:** trains 10 candidates (6 MLP: 2-3 hidden layers × width 64/128/256; 4 1D-CNN: 2-3 conv layers ×
  32/64 filters) centrally on each fold, and picks per family the one with the best mean validation F1:
  `mlp_L2_W128` and `cnn_C3_F32`.
- **Writes:** `checkpoints/s5_model_selection/f{k}_{spec}.pt`, `results/s5_model_selection/selected.json`.

## s6 · federated training (`src/s6_federated_training.py`) — paper 5.1.2

- **Does:** trains the two chosen architectures with FedAvg (Flower simulation): K = 5 institutions, 200 rounds, 1
  local epoch per round, keeping the round with the lowest validation loss. One run per fold and per partition
  condition. Then tests every model.
- **Writes:** `checkpoints/s6_federated_training/{mlp,cnn}_f{k}_{cond}_K5_best.pt` (40 models);
  `results/s6_federated_training/main_model.json` and `test_scores_by_fold.csv` (test F1 and false positive rate of
  Section 5.1.2).

## s7 · institution count (`src/s7_institution_count.py`) — paper 5.1.2

- **Does:** records K = 5 for the attack stages.
- **Writes:** `results/s7_institution_count/selected_K.json`.

## s8 · FedEvade and TRIAD (`src/s8_fedevade_triad.py`, attack code in `src/lib/attack.py`) — paper 3, 4, 5.2, 5.4

- **Cells:** 2 models × 4 conditions × 5 folds × 5 insiders = 200 FL cells, plus 2 × 5 central cells = 210. Each cell
  is a separate process (`python -m src.lib.attack '<json>'`); `src/lib/runner.py` runs them on the GPUs with a time
  limit and one retry.
- **In each cell**, for each of the 8 attacks: find the targets (test records of that attack that the model detects),
  build the target points M1-M3 and M1F-M3F (plus M4, M5, which the paper does not use), run the line search with
  correction, judge with C1-C3, and count.
- **Writes:** in `results/s8_fedevade_triad/`: `cells/` (per-cell files, about 20 GB, not shipped), `summary_all.csv`
  (one row per cell × attack × method; shipped), `raw_*.csv` (not shipped), and Markdown tables in `tables/`. Those
  Markdown tables are a quick overview and **not** the paper's numbers (for example they count RES as 0 when E = 0,
  where the paper leaves such cells out).
- **Then:** `paper/tables.py` turns `summary_all.csv` into Tables 3 and 5 (`results/tables_iid.md` and `.csv`);
  Figure 2 reads the CSV.

## s9 · without correction (`src/s9_without_correction.py`) — paper 5.3

- **Does:** the same cells for IID with M1N-M3N (correction turned off, stop at C1).
- **Writes:** `results/s9_without_correction/summary_all.csv` (shipped). `paper/tables.py` turns it into Table 4.
- Note: the run also writes `rq2_c2_violation*.csv` (not shipped). They pool insiders before dividing and are **not**
  the paper's numbers; the paper averages per insider and fold (`results/tables_iid.md`, Table 4).
