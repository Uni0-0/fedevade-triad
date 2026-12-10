# src/: the experiment

Stages `s1_raw_data.py` ... `s9_without_correction.py`, one file each; what each does: `../docs/pipeline.md`.
`main.py` runs the stages listed in a JSON file.

| `lib/` | Holds |
|---|---|
| `attack.py` | one attack cell: targets, target points, line search, C1-C3, counts |
| `flow_rules.py` | C2: the 49 consistency rules, correction, value ranges |
| `data.py` | the 8 attacks, the 12 sender-side features, attack groups |
| `partition.py` | connection-level split, institution partitions |
| `models.py`, `train.py`, `federated_worker.py` | MLP, 1D-CNN, central and federated training |
| `runner.py` | runs many jobs (trainings and attack cells) as subprocesses on the GPUs |
| `coherence.py` | an extra judge, not used for the paper's metrics |
| `common.py` | folders (`FEDEVADE_WORK`, default `../work`) and stage checks |
| `external/` | parts of FedArtML, tabularbench, A2PM (MIT) |

## Running stages by hand

From the repository folder, in the experiment environment (`requirements.txt`), PowerShell:

```powershell
$env:PYTHONPATH = "$PWD"; $env:FEDEVADE_WORK = "$PWD\work"; $env:FEDEVADE_RAW = "$PWD\data\raw"; $env:PYTHONHASHSEED = "0"
New-Item -ItemType Directory -Force work | Out-Null
'{"stages": ["s1_raw_data", "s2_cleaning", "s3_folds"]}' | Set-Content work\stages.json
python -u -m src.main work\stages.json
```

bash:

```bash
export PYTHONPATH=$PWD FEDEVADE_WORK=$PWD/work FEDEVADE_RAW=$PWD/data/raw PYTHONHASHSEED=0
mkdir -p work
echo '{"stages": ["s1_raw_data", "s2_cleaning", "s3_folds"]}' > work/stages.json
python -u -m src.main work/stages.json
```

After s1-s3 (above), to attack the shipped models instead of training s4-s7, copy their files into `work/` (as
`reproduce.py attack` does) and run s8 and s9 (2 GPUs by default):

```powershell
New-Item -ItemType Directory -Force work\checkpoints, work\results | Out-Null
Copy-Item -Recurse -Force checkpoints\s4_consistency_rules, checkpoints\s5_model_selection, checkpoints\s6_federated_training work\checkpoints\
Copy-Item -Recurse -Force results\s4_consistency_rules, results\s5_model_selection, results\s6_federated_training, results\s7_institution_count work\results\
Copy-Item -Force results\s3_folds\partition_stats.csv work\results\s3_folds\
python -u -m src.main configs\s8_fedevade_triad.json
python -u -m src.main configs\s9_without_correction.json
```

`main.py` exits with code 1 if any check failed; after `s3_folds` the checks "f2 zero-std features in train" and "f4
zero-std features in train" always fail and are expected. Details are in `work/results/<stage>_checks.json`.
