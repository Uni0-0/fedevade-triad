# FedEvade / TRIAD

Code, trained models and results for the paper on **FedEvade**, an evasion attack by an insider of a
federated-learning intrusion detection system, and **TRIAD**, a three-check evaluation of such attacks
(anonymous submission).

This README is written so that someone new to the topic can (1) check the paper's numbers in a few minutes,
(2) understand what each part of the code does, and (3) re-implement the method.

---

## 1. The paper in five sentences

1. Several organisations train one network intrusion detection model together with **federated learning** (FL); at
   the end every organisation runs the same **global model** on its own network.
2. A malicious **insider** at one of these organisations therefore holds an exact copy of the model the others use,
   and can test, in private, how to change its attack traffic so that the model calls it normal (**FedEvade**).
3. A changed record only matters if it could really appear on the network and still works as an attack, so the paper
   judges every changed record with three checks, **TRIAD**: C1 the model calls it normal, C2 the flow features are
   still consistent with each other, C3 the attack still does its job.
4. On CIC-IDS2017 (8 attack types, 5 organisations, MLP and 1D-CNN models) the insider could evade detection for some
   attack types but not others, and evasion that ignores C2 or C3 is mostly not a real threat.
5. The numbers behind Tables 3-5 and Figures 2-5 all come from this repository.

New to the terms? Read [`docs/concepts.md`](docs/concepts.md) first (10 minutes, no code).

---

## 2. Quick start: check the paper's numbers (CPU, about 2 minutes)

```
git clone <this repository> && cd fedevade-triad
python -m venv .venv
.venv\Scripts\activate                # Linux/macOS: source .venv/bin/activate
pip install -r requirements-paper.txt

python reproduce.py figures           # draws Figures 2-5 into paper/outputs/ and compares them with the paper
python reproduce.py tables            # recomputes Tables 3-5 from the shipped results and compares them
```

Every check prints `MATCH` or `DIFF`. Expected output:

```
MATCH  figure fig2_as_res.png  (byte-identical to the submitted paper's image)
...
MATCH  Tables 3-4: seed report (IID)  (vs results/seed_report_iid.md)
MATCH  Table 5: rq2_cvr_iid.csv  (54 rows, max |diff| 2.84e-14)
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
│   ├── pipeline.md         the experiment step by step: what each stage reads, does and writes
│   ├── code_map.md         where each part of the paper is in the code, and what the output columns mean
│   └── reimplementation.md how to re-implement FedEvade and TRIAD, with pseudocode
│
├── src/                    the experiment (stages s0-s8 and sup_rq2), see src/README.md
├── configs/                which stages to run, and the expected sizes and hashes of the dataset
├── scripts/run.ps1         runs the stages of a config on Windows with conda, without the checks of reproduce.py
├── data/                   put the CIC-IDS2017 files here (not included), see data/README.md
│
├── checkpoints/            trained models and judges from the paper's run (25 MB)
├── results/                results of the paper's run (summaries behind Tables 3-5), see results/README.md
├── paper/                  code that turns results into the paper's figures and tables, see paper/README.md
│
└── work/                   created when you run the experiment: your own data, models and results (not in git)
```

Where to look for what:

| I want to ... | Look at |
|---|---|
| understand the method without code | `docs/concepts.md` |
| see how the experiment runs from raw data to tables | `docs/pipeline.md` |
| find the code for M1, the line search, C2, C3, AS, ... | `docs/code_map.md` |
| re-implement it on my own data or model | `docs/reimplementation.md` |
| know what a column in `summary_all.csv` means | `docs/code_map.md`, section 4 |
| read the attack code itself | `src/lib/attack.py` (search and checks), `src/lib/rules2.py` (C2 rules) |

---

## 4. Reproduction levels

| Level | Command | What it does | Needs | Time |
|---|---|---|---|---|
| 1. Figures | `python reproduce.py figures` | Figures 2-5 from the shipped snapshots; PNGs compared with the paper | CPU | ~1 min |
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
- `src/s8_tables.py` and `src/sup_rq2.py` assume 2 GPUs (`SLOTS = [0, 0, 1, 1]`, two jobs per GPU). Edit that line
  for another number of GPUs.
- Stage `s2` always reports two failed checks: two features have zero variance in the training part of folds 2 and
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
| Table 1 (49 C2 rules) | `src/lib/rules2.py` (`FlowRules`); checked on real flows in `src/s3_rulers.py` | – |
| Table 2 (F1-F6 per attack group) | `FUNC_RULES` and `Cell.functional` in `src/lib/attack.py` | – |
| Tables 3-4 (AS, RES) | stage `s8` → `paper/seed_report.py` → `results/seed_report_iid.md` (last section) | `reproduce.py tables` |
| Table 5 (CVR of M1N-M3N) | stage `sup_rq2` → `paper/prepare/p4_rq2_cvr.py` | `reproduce.py tables` |
| Table 6 (summary) | values copied from Tables 3-5 | – |
| Figure 2 (AS and RES of M1) | `paper/figures/fig2_as_res.py` | `reproduce.py figures` |
| Figure 3 (M1 vs M1F; not placed as an image in the submitted version) | `paper/figures/fig3_m1_m1f.py` | `reproduce.py figures` |
| Figures 4-5 (Bot case study) | `paper/figures/fig4_bot_scatter.py`, `fig5_bot_10targets.py` | `reproduce.py figures` |
| Section 5.1.2 (model choice, test F1) | stages `s4`, `s5` (`results/s4/selected.json`, `results/s5/main_model.json`) | – |

---

## 6. Notes

- Dataset: CIC-IDS2017 as corrected by Engelen et al. (2021). It is not redistributed here; see `data/README.md`.
- `src/lib/external/` contains the needed parts of FedArtML, tabularbench and A2PM (all MIT), with their licenses;
  see its README.
- The generated reports and tables (`results/seed_report_iid.md`, the `s8` Markdown tables) and some log messages are
  in Korean. Their headings are kept as written because `paper/` reads them.
- Not included: the dataset, the cleaned and split data, and the per-cell attack files of `s8` (about 20 GB). The
  values that Figures 4-5 need from those files are in `paper/inputs/`.
