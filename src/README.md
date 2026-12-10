# src/: the experiment

Each stage is one file, numbered s1-s9 in the order they run; its name says what it does, and it writes into
`results/` and `checkpoints/` folders of the same name. `main.py` runs the stages listed in a JSON file, in order. The step-by-step description is
in `../docs/pipeline.md`; where each part of the paper is in the code is in `../docs/code_map.md`.

| File | Stage | Paper |
|---|---|---|
| `main.py` | runs the stages in a config, e.g. `{"stages": ["s2_cleaning", "s3_folds"]}` | |
| `s1_raw_data.py` | copy the raw data, check SHA-256, record versions | 5.1.1 |
| `s2_cleaning.py` | merge, clean, label → `cleaned.pkl` | 5.1.1 |
| `s3_folds.py` | 8 attacks, connection-level 5 folds, scalers, institution partitions | 5.1.1-5.1.2 |
| `s4_consistency_rules.py` | check the 49 C2 rules on real flows; extra judges | 4.2, Table 1 |
| `s5_model_selection.py` | 10 central candidate models, pick one MLP and one 1D-CNN | 5.1.2 |
| `s6_federated_training.py` | federated training (FedAvg, K = 5), test scores | 5.1.2 |
| `s7_institution_count.py` | record K = 5 | 5.1.2 |
| `s8_fedevade_triad.py` | **the main attack**: 210 cells of FedEvade + TRIAD | 3, 4, 5.2, 5.4; Tables 3, 5 |
| `s9_without_correction.py` | search without correction (M1N-M3N) | 5.3; Table 4 |

`lib/`, shared code:

| File | What it holds |
|---|---|
| `attack.py` | **one attack cell**: targets, target points M1-M3 / M1F-M3F / M1N-M3N, line search, C1-C3, counts |
| `flow_rules.py` | **C2**: the 49 consistency rules (`FlowRules`), correction (`project`), value ranges |
| `coherence.py` | conformal coherence test (recorded, not a paper metric) |
| `data.py` | attack list, the 12 sender-side features, attack groups, readers for the s3_folds outputs |
| `partition.py` | connection-level split and institution partitions |
| `models.py` | MLP and 1D-CNN |
| `train.py`, `fl_worker.py` | central and federated training |
| `runner.py` | runs many cells on the GPUs with time limits and retries |
| `common.py` | folder paths (`FEDEVADE_WORK`, default `../work`), checks, small helpers |
| `external/` | the needed parts of FedArtML, tabularbench and A2PM (MIT), see its README |

## Running stages by hand

`reproduce.py attack` / `full` does all of this for you. To run the stages yourself, start in the repository folder
with the experiment environment (`requirements.txt`) active. `main.py` takes a JSON file with the list of stages.

Windows PowerShell:

```powershell
$env:PYTHONPATH    = (Get-Location).Path       # so that "import src" works
$env:FEDEVADE_WORK = "$PWD\work"               # where data, models and results are written
$env:FEDEVADE_RAW  = "$PWD\data\raw"           # where the six CIC-IDS2017 files are
$env:PYTHONHASHSEED = "0"
New-Item -ItemType Directory -Force work | Out-Null
'{"stages": ["s1_raw_data", "s2_cleaning", "s3_folds"]}' | Set-Content work\stages.json
python -u -m src.main work\stages.json         # builds the data split (about 5 minutes)
```

Linux / macOS (bash):

```bash
export PYTHONPATH=$PWD FEDEVADE_WORK=$PWD/work FEDEVADE_RAW=$PWD/data/raw PYTHONHASHSEED=0
mkdir -p work
echo '{"stages": ["s1_raw_data", "s2_cleaning", "s3_folds"]}' > work/stages.json
python -u -m src.main work/stages.json
```

Each stage reads what the earlier stages wrote into `work/`, so a stage cannot run alone in an empty `work/`.
After s1-s3 you can either train everything yourself (stages s4-s9, days on 2 GPUs), or copy the shipped models and
results of s4-s7 into `work/` and run only the attack (`configs/run_s8.json`, `configs/run_s9.json`):

```powershell
New-Item -ItemType Directory -Force work\checkpoints, work\results | Out-Null
Copy-Item -Recurse -Force checkpoints\s4_consistency_rules, checkpoints\s5_model_selection, checkpoints\s6_federated_training work\checkpoints\
Copy-Item -Recurse -Force results\s4_consistency_rules, results\s5_model_selection, results\s6_federated_training, results\s7_institution_count work\results\
```

bash:

```bash
mkdir -p work/checkpoints work/results
cp -r checkpoints/s4_consistency_rules checkpoints/s5_model_selection checkpoints/s6_federated_training work/checkpoints/
cp -r results/s4_consistency_rules results/s5_model_selection results/s6_federated_training results/s7_institution_count work/results/
```

Then:

```powershell
python -u -m src.main configs\run_s8.json      # s8_fedevade_triad
python -u -m src.main configs\run_s9.json      # s9_without_correction
```

`main.py` runs all listed stages even when a check fails, prints `SUMMARY ... total_fail=N` and exits with code 1 if
N > 0. After s3_folds this is expected: the two "zero-std features in train" checks of folds 2 and 4 always fail (see
`../docs/pipeline.md`); look at `work/results/<stage>_checks.json` for anything else.

