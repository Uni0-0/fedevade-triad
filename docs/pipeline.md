# Pipeline: from raw data to the paper's tables

The experiment is a chain of **stages**. Each stage is one file in `src/` (`s0_prepare.py` ... `s8_tables.py`,
`sup_rq2.py`), reads what earlier stages wrote, writes its own outputs, and records its checks in
`work/results/<stage>_checks.json`. `src/main.py` runs the stages listed in a small JSON file, for example
`{"stages": ["s1", "s2"]}`. You normally do not call it yourself: `reproduce.py attack` / `full` does.

```
data/raw/  (6 files of CIC-IDS2017)
   │
   s0  copy + SHA-256 check ─────────────► work/data/raw/
   s1  merge 5 days, clean, label ───────► work/data/interim/cleaned.pkl          (2,097,099 flows x 76 features)
   s2  choose 8 attacks, 5 folds,
       scalers, client partitions ───────► work/data/processed/{meta.pkl, scaler_f*.json, partitions/*.npy}
   │
   s3  judges for the attack ────────────► checkpoints/s3, results/s3             (shipped)
   s4  10 central candidates x 5 folds ──► checkpoints/s4, results/s4/selected.json (shipped: the 2 chosen)
   s5  federated MLP and 1D-CNN ─────────► checkpoints/s5, results/s5             (shipped)
   s6  number of clients K = 5 ──────────► results/s6/selected_K.json             (shipped)
   s7  attack pilot (timing only) ───────► results/s7                             (not needed for the paper)
   │
   s8  FedEvade + TRIAD, 210 cells ──────► results/s8/summary_all.csv             (shipped)  ──► Tables 3, 5, Figs 2-4
   sup_rq2  search without correction ───► results/sup_rq2/summary_all.csv        (shipped)  ──► Table 4
```

`work/` is the experiment's own folder (set by `V6_ROOT`; `reproduce.py` uses `work/` in the repository).
**On this page, `results/...` and `checkpoints/...` under a stage mean `work/results/...` and
`work/checkpoints/...` of your run.** The repository's own `results/` and `checkpoints/` folders hold the same files
from the paper's run (those marked "shipped" above).

Which stages each level runs:

| Level | Stages | Reuses from the repository |
|---|---|---|
| `reproduce.py attack` | s0, s1, s2, s8, sup_rq2 | `checkpoints/s3-s5`, `results/s3-s6`, `results/s2_partition_stats.csv` |
| `reproduce.py full` | s0, s1, s2, s3, s4, s5, s6, s8, sup_rq2 | nothing |

---

## s0 · prepare (`src/s0_prepare.py`)

- **Reads:** `data/raw/` (or `$V6_RAW`): `dataset.zip` and the five `*-WorkingHours.csv` files.
- **Does:** copies them to `work/data/raw/`, computes their SHA-256, checks the size of every file and the hash of
  `dataset.zip` against `configs/reference_v4.json` (`data/README.md` lists the hashes of all six files, for checking
  by hand), records library versions and GPUs.
- **Writes:** `work/data/raw/`, `work/results/s0_checks.json`.

## s1 · clean (`src/s1_clean.py`) — paper 5.1.1

- **Does:** merges Monday-Friday; drops rows with empty or infinite values and rows with negative features; label
  `y = 1` for attacks, `y = 0` for BENIGN and for "Attempted" records (attempts that never got through).
- **Writes:** `work/data/interim/cleaned.pkl` (the 76 numeric features plus identifiers). Checks: row and label
  counts against `configs/reference_v4.json`.
- **Time:** about 20 s.

## s2 · split (`src/s2_split.py`) — paper 5.1.1-5.1.2

- **Chooses the attacks:** attack types with at least 500 valid (established) connections: Bot, FTP-Patator,
  SSH-Patator, DoS slowloris, DoS Slowhttptest, DoS Hulk, DoS GoldenEye, DDoS.
- **5 folds:** stratified and **connection-level** (all records of one connection go to the same part) so that near
  copies cannot leak from training into test: 70 % train, 10 % validation, 20 % test.
- **Scalers:** per fold, `log1p` then standardisation, fitted on the training part only.
- **Client partitions:** for each fold, the training data is spread over K = 5 clients: IID, and Dirichlet α = 1.0,
  0.5, 0.1 (label skew). The paper reports IID.
- **Writes:** `work/data/processed/meta.pkl` (labels, split and partition columns per fold),
  `scaler_f{0-4}.json`, `partitions/f{k}_{cond}_K5.npy`, `results/s2_partition_stats.csv` and other tables.
- **Known result:** two checks fail (features with zero variance in folds 2 and 4); expected.
- **Time:** about 4 min.

## s3 · rulers (`src/s3_rulers.py`) — paper 4.2

- **Does:** checks the C2 rules of `src/lib/rules2.py` on real flows (every real flow must pass them) and with
  mutation tests (broken flows must fail). It also builds three extra judges that are recorded for every attack but
  are **not used for the paper's metrics**: mined feature invariants (the `*_strict` columns), a conformal coherence
  test (`src/lib/rules3.py`) and a random-forest attack classifier.
- **Writes:** `results/s3/f{k}_invariants.json`, `results/s3/coherence_reliable.json`, `checkpoints/s3/` (coherence
  calibration, random forests), validation tables.
- s8 loads these files, so they are shipped.

## s4 · central candidates (`src/s4_central.py`) — paper 5.1.2

- **Does:** trains 10 candidates (6 MLP: 2-3 hidden layers × width 64/128/256; 4 1D-CNN: 2-3 conv layers ×
  32/64 filters) centrally on each fold, and picks per family the one with the best mean validation F1:
  `mlp_L2_W128` and `cnn_C3_F32`.
- **Writes:** `checkpoints/s4/f{k}_{spec}.pt`, `results/s4/selected.json`.

## s5 · federated models (`src/s5_fl_model.py`) — paper 5.1.2

- **Does:** trains the two chosen architectures with FedAvg (Flower simulation): K = 5 clients, 200 rounds, 1 local
  epoch per round, keeping the round with the lowest validation loss. One run per fold and per partition condition.
- **Writes:** `checkpoints/s5/{mlp,cnn}_f{k}_{cond}_K5_best.pt` (40 models), `results/s5/main_model.json`.

## s6 · number of clients (`src/s6_fl_k.py`)

- **Does:** records K = 5 for the attack stages and the test metrics of the K = 5 models.
- **Writes:** `results/s6/selected_K.json`.

## s7 · attack pilot (`src/s7_attack_pilot.py`)

- Runs a few attack cells to check the attack code and estimate the time of s8. Not needed to reproduce the paper.

## s8 · main attack (`src/s8_tables.py`, attack code in `src/lib/attack.py`) — paper 3, 4, 5.2, 5.4

- **Cells:** 2 models × 4 conditions × 5 folds × 5 insiders = 200 FL cells, plus 2 × 5 central cells = 210. Each cell
  is a separate process (`python -m src.lib.attack '<json>'`); `src/lib/runner.py` runs them on the GPUs with a time
  limit and one retry.
- **In each cell**, for each of the 8 attacks: find the targets (test records of that attack that the model detects),
  build the target points M1-M3 and M1F-M3F (plus M4, M5, which the paper does not use), run the line search with
  correction, judge with C1-C3, and count.
- **Writes:** `results/s8/cells/` (per-cell files, about 20 GB, not shipped), `results/s8/summary_all.csv` (one row
  per cell × attack × method; shipped), `raw_*.csv`, and Markdown tables in `results/s8/tables/`. Those Markdown
  tables are a quick overview and **not** the paper's numbers (for example they count RES as 0 when E = 0, where the
  paper leaves such cells out).
- **Then:** `paper/tables.py` turns `summary_all.csv` into Tables 3 and 5 (`results/tables_iid.md`), and
  `paper/seed_report.py` into the AS/RES summary that Figure 2 reads.

## sup_rq2 · search without correction (`src/sup_rq2.py`) — paper 5.3

- **Does:** the same cells for IID with M1N-M3N (correction turned off, stop at C1).
- **Writes:** `results/sup_rq2/summary_all.csv` (shipped). `paper/tables.py` turns it into Table 4.
- Note: `results/sup_rq2/rq2_c2_violation.csv` pools insiders before dividing and is **not** the paper's number; the
  paper averages per insider and fold (`results/tables_iid.md`, Table 4).
