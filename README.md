# FedEvade / TRIAD

Code, trained models and results for the paper on **FedEvade**, an evasion attack by an insider of a
federated-learning intrusion detection system, and **TRIAD**, a three-check evaluation of such attacks
(anonymous submission).

This README is written so that someone new to the topic can (1) check the paper's numbers in a few minutes,
(2) understand what each part of the code does, and (3) re-implement the method.

---

## 1. The paper in five sentences

1. Several institutions train one network intrusion detection model together with **federated learning** (FL); at
   the end every institution runs the same **global model** on its own network.
2. A malicious **insider** at one of these institutions therefore holds an exact copy of the model the others use,
   and can test, in private, how to change its attack traffic so that the model calls it benign (**FedEvade**).
3. A modified record only matters if it could really appear on the network and still behaves as the attack, so the
   paper judges every modified record with three checks, **TRIAD**: C1 the model calls it benign, C2 the flow features
   are still consistent with each other, C3 the record keeps the behavior indicators of its attack type.
4. On CIC-IDS2017 (8 attack types; 5 institutions with evenly spread, "IID", data; two model types, MLP and 1D-CNN)
   the insider could evade while keeping C2, but how often depended strongly on the attack type (all 8 together:
   5.2 % MLP, 1.5 % 1D-CNN); evasion without correction broke consistency in over 90 % of cases (92.9 % MLP, 94.5 % 1D-CNN); and for Bot,
   only 20.6 % of the evasions kept their indicators when C3 was ignored (MLP), but when the direction of the change
   was chosen to follow the indicator rules, 91.5 % (MLP) and 81.9 % (1D-CNN) of the detected Bot records passed all
   three checks.
5. The numbers behind Tables 3-5 and Figures 2-4 all come from this repository.

New to the terms? Read [`docs/concepts.md`](docs/concepts.md) first (10 minutes, no code).

---

## 2. Quick start: check the paper's numbers (CPU, about 2 minutes)

First get the repository: `git clone` it, or download it as a ZIP (on an anonymized page, use its download button)
and unpack it. Then, in a terminal opened in the repository folder:

```
python -m venv .venv                  # Python 3.14 (Windows: py -3.14 -m venv .venv)
.venv\Scripts\activate                # Linux/macOS: source .venv/bin/activate
pip install -r requirements-paper.txt

python reproduce.py figures           # draws Figures 2-4 into paper/outputs/ and compares them with the paper
python reproduce.py tables            # recomputes Tables 3-5 from the shipped results and compares them
```

Every check prints `MATCH` or `DIFF`. Expected output:

```
MATCH  figure fig2_as_res.png  (byte-identical to the paper's image)
...
3/3 checks match
MATCH  Tables 3-5: tables_iid.md  (vs results/tables_iid.md)
1/1 checks match
```

These two steps need no dataset and no GPU: they start from the results of the paper's run, which are included.
`requirements-paper.txt` pins the versions (Python 3.14) that draw pixel-identical PNGs; with other versions the
values are the same but the figure check may say `DIFF` because of pixels.

---

## 3. What is in this repository

```
fedevade-triad/
├── README.md               this file
├── reproduce.py            one command per reproduction level (section 4)
├── requirements.txt        packages for the experiment (Python 3.11, PyTorch with CUDA, Flower)
├── requirements-paper.txt  packages for the figures and tables (Python 3.14, numpy, pandas, matplotlib)
│
├── docs/                   explanations, no code
│   ├── concepts.md         the ideas and terms of the paper in plain words
│   ├── rules.md            all 49 consistency rules (C2) and the indicator rules F1-F6 (C3)
│   ├── pipeline.md         the experiment step by step: what each stage reads, does and writes
│   ├── code_map.md         where each part of the paper is in the code, and what the output columns mean
│   └── reimplementation.md how to re-implement FedEvade and TRIAD, with pseudocode
│
├── src/                    the experiment: nine stages s1-s9, one file each, see src/README.md
├── configs/                which stages to run, and the expected sizes and hashes of the dataset
├── data/                   put the CIC-IDS2017 files here (not included), see data/README.md
│
├── checkpoints/            trained models, judges and input scalers from the paper's run, one folder per stage (19 MB)
├── results/                results of the paper's run, one folder per stage, and Tables 3-5 (tables_iid.md)
├── paper/                  code that turns results into the paper's figures and tables, see paper/README.md
│
└── work/                   created when you run the experiment: your own data, models and results (not in git)
```

Where to look for what:

| I want to ... | Look at |
|---|---|
| understand the method without code | `docs/concepts.md` |
| see every C2 and C3 rule | `docs/rules.md` |
| see the per-attack values of every target point | `results/tables_iid.md` |
| see how the experiment runs from raw data to tables | `docs/pipeline.md` |
| find the code for M1, the line search, C2, C3, AS, ... | `docs/code_map.md` |
| re-implement it on my own data or model | `docs/reimplementation.md` |
| know what a column in `summary_all.csv` means | `docs/code_map.md`, section 4 |
| read the attack code itself | `src/lib/attack.py` (search and checks), `src/lib/flow_rules.py` (C2 rules) |

---

## 4. Reproduction levels

| Level | Command | What it does | Needs | Time |
|---|---|---|---|---|
| 1. Figures | `python reproduce.py figures` | Figures 2-4 from the small input files in `paper/inputs/`; PNGs compared with the paper | CPU | ~1 min |
| 2. Tables | `python reproduce.py tables` | Tables 3-5 from the shipped results | CPU | seconds |
| 3. Attack | `python reproduce.py attack` | rebuilds the data split from the raw data, reruns the whole attack with the shipped models, compares with the shipped results | data, 2 GPUs | many hours |
| 4. Full | `python reproduce.py full` | everything from the raw data, including training all models | data, 2 GPUs | days |
| Verify | `python reproduce.py verify` | compares a finished run in `work/` with the shipped results | CPU | minutes |

Levels 3 and 4, step by step:

1. Get the data (`data/README.md`): six files into `data/raw/`.
2. Make a **second** environment for the experiment (it needs Python 3.11, the figures need 3.14, so the two cannot
   share one): `python3.11 -m venv .venv-exp`, activate it, `pip install -r requirements.txt` (install the CUDA build
   of PyTorch as noted in the file).
3. Optional: `python reproduce.py attack --dry-run` prints the stages it will run, and runs nothing.
4. Run `python reproduce.py attack` (or `full`). Everything is written to `work/`; the last lines say which checks
   match.

Good to know:
- Level 3 reuses the shipped models, so it trains nothing. The data split it rebuilds was checked to be
  byte-identical to the one used in the paper.
- Level 4 retrains the models. GPU training is not bit-exact across machines and library versions, so small `DIFF`s
  are expected there.
- `src/s8_fedevade_triad.py` and `src/s9_without_correction.py` assume 2 GPUs (`SLOTS = [0, 0, 1, 1]`, two jobs per
  GPU). Edit that line for another number of GPUs.
- Stage `s3_folds` always reports two failed checks: two features have zero variance in the training part of folds 2 and
  4. They were reviewed when the split was built; `reproduce.py` accepts exactly these two.
- Levels 3 and 4 were not run end to end with `reproduce.py` itself (it was written on a machine without a GPU);
  they call the same stages that produced the paper's results.
- `verify` needs numpy, pandas and matplotlib. If the experiment environment lacks matplotlib, run it in the level 1-2
  environment: `python reproduce.py verify --work work`.
- To run single stages yourself instead of a whole level, see `src/README.md`.

---

## 5. Paper item → where it comes from

| Paper item | Produced by | Checked by |
|---|---|---|
| Figure 1 (overview) | hand-drawn | – |
| Table 1 (49 C2 rules; full list in `docs/rules.md`) | `src/lib/flow_rules.py` (`FlowRules`); checked on real flows in stage `s4_consistency_rules` | – |
| Table 2 (F1-F6 per attack group) | `FUNC_RULES` and `Cell.functional` in `src/lib/attack.py` | – |
| Table 3 (AS, RQ1) | stage `s8_fedevade_triad` → `paper/tables.py` → `results/tables_iid.md` | `reproduce.py tables` |
| Table 4 (CVR of M1N-M3N, RQ2) | stage `s9_without_correction` → `paper/tables.py` → `results/tables_iid.md` | `reproduce.py tables` |
| Table 5 (RES and C1-C3 passed, RQ3) | stage `s8_fedevade_triad` → `paper/tables.py` → `results/tables_iid.md` | `reproduce.py tables` |
| per-attack values of M2, M3, M2F, M3F (promised in the paper) | `results/tables_iid.md`, section "Per-attack values for every target point" | `reproduce.py tables` |
| Figure 2 (AS and RES of M1) | `paper/figures/fig2_as_res.py` | `reproduce.py figures` |
| Figures 3-4 (Bot case study) | `paper/figures/fig3_bot_scatter.py`, `fig4_bot_10targets.py` | `reproduce.py figures` |
| Section 5.1.1 (8 attacks with at least 500 valid connections; PortScan 147) | stage `s3_folds` → `results/s3_folds/data_composition.csv` | – |
| Section 5.1.2 (model choice) | stage `s5_model_selection` → `results/s5_model_selection/selected.json` | – |
| Section 5.1.2 (test F1 and false positive rate) | stage `s6_federated_training` → `results/s6_federated_training/test_scores_by_fold.csv` (IID rows: mean and sample SD of `test_f1`, mean of `test_fpr`) | – |

---

## 6. Notes

- Dataset: CIC-IDS2017 as corrected by Engelen et al. (2021). It is not redistributed here; see `data/README.md`.
- `src/lib/external/` contains the needed parts of FedArtML, tabularbench and A2PM (all MIT), with their licenses;
  see its README.
- Some log messages of the experiment are in Korean.
- Not included: the dataset, the cleaned and split data, and the per-cell attack files of `s8_fedevade_triad` (about 20 GB). The
  values that Figures 3-4 need from those files are in `paper/inputs/`.
