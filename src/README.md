# src/: the experiment

Each stage is one file. `main.py` runs the stages listed in a JSON file, in order. The step-by-step description is
in `../docs/pipeline.md`; where each part of the paper is in the code is in `../docs/code_map.md`.

| File | Stage | Paper |
|---|---|---|
| `main.py` | runs the stages in a config, e.g. `{"stages": ["s1", "s2"]}` | |
| `s0_prepare.py` | copy the raw data, check SHA-256, record versions | 5.1.1 |
| `s1_clean.py` | merge, clean, label → `cleaned.pkl` | 5.1.1 |
| `s2_split.py` | 8 attacks, connection-level 5 folds, scalers, client partitions | 5.1.1-5.1.2 |
| `s3_rulers.py` | check the C2 rules on real flows; extra judges | 4.2 |
| `s4_central.py` | 10 central candidate models, pick one MLP and one 1D-CNN | 5.1.2 |
| `s5_fl_model.py` | federated training (FedAvg, K = 5) | 5.1.2 |
| `s6_fl_k.py` | record K = 5 | |
| `s7_attack_pilot.py` | timing pilot for s8 (not needed for the paper) | |
| `s8_tables.py` | **the main attack**: 210 cells of FedEvade + TRIAD | 3, 4, 5.2, 5.4 |
| `sup_rq2.py` | search without correction (M1N-M3N) | 5.3 |

`lib/`, shared code:

| File | What it holds |
|---|---|
| `attack.py` | **one attack cell**: targets, target points M1-M3 / M1F-M3F / M1N-M3N, line search, C1-C3, counts |
| `rules2.py` | **C2**: the feature relations (`FlowRules`), correction (`project`), value ranges |
| `rules3.py` | conformal coherence test (recorded, not a paper metric) |
| `data.py` | attack list, the 12 sender-side features, attack groups, readers for the s2 outputs |
| `partition.py` | connection-level split and client partitions |
| `models.py` | MLP and 1D-CNN |
| `train.py`, `fl_worker.py` | central and federated training |
| `runner.py` | runs many cells on the GPUs with time limits and retries |
| `common.py` | folder paths (`V6_ROOT`, default `../work`), checks, small helpers |
| `external/` | the needed parts of FedArtML, tabularbench and A2PM (MIT), see its README |

## Running stages by hand

`reproduce.py attack` / `full` does all of this for you. To run the stages yourself, start in the repository folder
with the experiment environment (`requirements.txt`) active. `main.py` takes a JSON file with the list of stages.

Windows PowerShell:

```powershell
$env:PYTHONPATH = (Get-Location).Path          # so that "import src" works
$env:V6_ROOT    = "$PWD\work"                  # where data, models and results are written
$env:V6_RAW     = "$PWD\data\raw"              # where the six CIC-IDS2017 files are
$env:PYTHONHASHSEED = "0"
New-Item -ItemType Directory -Force work | Out-Null
'{"stages": ["s0", "s1", "s2"]}' | Set-Content work\stages.json
python -u -m src.main work\stages.json         # builds the data split (about 5 minutes)
```

Linux / macOS (bash):

```bash
export PYTHONPATH=$PWD V6_ROOT=$PWD/work V6_RAW=$PWD/data/raw PYTHONHASHSEED=0
mkdir -p work
echo '{"stages": ["s0", "s1", "s2"]}' > work/stages.json
python -u -m src.main work/stages.json
```

Each stage reads what the earlier stages wrote into `work/`, so a stage cannot run alone in an empty `work/`.
After s0-s2 you can either train everything yourself (`["s3", "s4", "s5", "s6", "s8", "sup_rq2"]`, days on 2 GPUs),
or copy the shipped models and results into `work/` and run only the attack (`configs/run.json` = `["s8"]`,
`configs/run_rq2.json` = `["sup_rq2"]`):

```powershell
Copy-Item -Recurse -Force checkpoints\s3, checkpoints\s4, checkpoints\s5 work\checkpoints\
Copy-Item -Recurse -Force results\s3, results\s4, results\s5, results\s6, results\s2_partition_stats.csv work\results\
```

(bash: `mkdir -p work/checkpoints work/results && cp -r checkpoints/s3 checkpoints/s4 checkpoints/s5 work/checkpoints/
&& cp -r results/s3 results/s4 results/s5 results/s6 results/s2_partition_stats.csv work/results/`.)

```powershell
python -u -m src.main configs\run.json         # s8
python -u -m src.main configs\run_rq2.json     # sup_rq2
```

`main.py` runs all listed stages even when a check fails, prints `SUMMARY ... total_fail=N` and exits with code 1 if
N > 0. After s2 this is expected: the two "zero-std features in train" checks of folds 2 and 4 always fail (see
`../docs/pipeline.md`); look at `work/results/<stage>_checks.json` for anything else.

`scripts/run.ps1 [config]` sets the same variables, activates the conda environment named in `CONDA_ENV` (default
`fedevade`) and runs `configs/run.json` by default. Without conda, use the commands above.
