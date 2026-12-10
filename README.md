# FedEvade / TRIAD

Code, trained models and results for the paper on **FedEvade**, an evasion attack by an insider of a
federated-learning intrusion detection system, and **TRIAD**, three checks of each modified record (C1 passing the
model, C2 flow-feature consistency, C3 behavior indicators). Anonymous submission.

## 1. Check the paper's numbers (CPU, about 2 minutes)

Download the repository (https://anonymous.4open.science/r/fedevade-triad/, download button) and unpack it, then in its
folder:

```
python -m venv .venv                  # Python 3.14 (Windows: py -3.14 -m venv .venv)
.venv\Scripts\activate                # Linux/macOS: source .venv/bin/activate
pip install -r requirements-paper.txt

python reproduce.py figures           # Figures 2-4 -> paper/outputs/, compared with the paper's images
python reproduce.py tables            # Tables 3-5 from the shipped results, compared with results/tables.md
```

Every check prints `MATCH` or `DIFF`; all should say `MATCH`. No dataset and no GPU are needed. With package versions
other than those in `requirements-paper.txt` the values stay the same, but the figure check may report pixel `DIFF`s.
`figures` overwrites the shipped PNGs in `paper/outputs/` (keep a copy if you want the originals).

## 2. Paper item → file

| Paper | Where |
|---|---|
| Table 1 (49 consistency rules, C2) | full list: `docs/rules.md`; code: `src/lib/flow_rules.py`; checked on real flows by stage `s4_consistency_rules` |
| Table 2 (indicator rules F1-F6, C3) | `docs/rules.md`; code: `FUNC_RULES`, `Cell.functional` in `src/lib/attack.py` |
| Tables 3-5 (AS, CVR, RES and C1-C3 passed) | `results/tables.md` (also `.csv`), made by `paper/tables.py` |
| per-attack values of every target point (M1-M3, M1F-M3F) | `results/tables.md`, section "Per-attack values for every target point" |
| Figures 2-4 | `paper/outputs/*.png`, made by `paper/` |
| Section 5.1.1 (8 attacks with ≥ 500 valid connections) | `results/s3_folds/data_composition.csv` |
| Section 5.1.2 (chosen models; test F1 and false positive rate) | `results/s5_model_selection/selected_models.json`; `results/s6_federated_training/test_scores.csv` (IID rows) |
| Figure 1 | hand-drawn, no code |

## 3. Folders

```
reproduce.py      one command per reproduction level (section 4)
docs/             rules.md (all rules), pipeline.md (the nine stages), code_map.md (paper -> code, output columns)
src/              the experiment: stages s1-s9, one file each, and lib/ (attack, rules, models)
configs/          stage lists and the expected dataset hashes and counts
data/             put CIC-IDS2017 here (not included), see data/README.md
checkpoints/      trained models of the paper's run (19 MB), one folder per stage
results/          results of the paper's run, one folder per stage, and tables.md
paper/            tables and figures from the results
```

## 4. Rerun the experiment (GPU)

| Command | What it does | Time |
|---|---|---|
| `python reproduce.py attack` | rebuilds the data split, reruns the attack (s8, s9) with the shipped models, compares | many hours, 2 GPUs |
| `python reproduce.py full` | everything from the raw data, including training (s1-s9), then compares | days, 2 GPUs |
| `python reproduce.py verify` | compares a finished run in `work/` with the shipped results | minutes, CPU |

1. Put the six dataset files into `data/raw/` (`data/README.md`).
2. Make a separate Python 3.11 environment: `pip install -r requirements.txt` (CUDA build of PyTorch, see the file).
3. `python reproduce.py attack --dry-run` lists the stages; without `--dry-run` it runs them into `work/`.

Notes: `attack` trains nothing; `full` retrains, so small `DIFF`s are expected (GPU training is not bit-exact). Both
levels call the stages that produced the paper's results, but have not been run end to end through `reproduce.py`.
Stage `s3_folds` always reports two known failed checks (zero-variance features in folds f2 and f4; folds are numbered
f0-f4), which `reproduce.py` accepts. The scripts assume 2 GPUs (`SLOTS` in
the files of s5, s6, s8 and s9). Single stages: `src/README.md`.

## 5. Notes

- Dataset: CIC-IDS2017 as corrected by Engelen et al. (2021), not redistributed. Not included either: the per-cell
  attack files of s8 (about 20 GB); the values Figures 3-4 need from them are in `paper/inputs/`.
- `src/lib/external/` holds the needed parts of FedArtML, tabularbench and A2PM (all MIT; sources and licenses in
  `src/lib/external/README.md`).
