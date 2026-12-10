# Code map: where each part of the paper is in the code

Function names are given instead of line numbers, so they stay valid when the code changes. Search for them in
the file (for example `def search` in `src/lib/attack.py`).

## 1. FedEvade (paper section 3)

| Paper | Code | Notes |
|---|---|---|
| global model f, score, threshold τ = 0.5 | `Cell.probs` in `src/lib/attack.py`; `THR` in `src/lib/train.py` | input transform `Cell.to_in`: `log1p`, then the fold's scaler |
| the insider's data | `Cell.__init__`: `self.own = partition == client` | the institution partition comes from stage s3_folds |
| targets T | `Cell.run`: `te_idx`, `caught = p0 >= THR` | test records of the attack that f detects; shared by all insiders (`shared_targets`) |
| sender-side features A (12) | `SENDER12` in `src/lib/data.py`; `self.A` | the only features the search moves |
| distance for "closest" | `Cell.to_in_A`, `Cell.nearest` | Euclidean distance on the 12 features after the model's scaling |
| M1, same-port normal mean | `Cell.port_goals`, `Cell.goal_from`; `MIN_PORT = 30` | fallback: mean of all the insider's normal TCP training records |
| M2, missed same-type attack (anchor) | `Cell.run`: `anc`, `goals["M2"]` | anchors = insider's training records of that attack with score < 0.5 |
| M3, nearest model-normal record | `Cell.run`: `m3_rows`, `goals["M3"]` | insider's normal TCP training records with score < 0.5 |
| M1F | `Cell.m1f_goal`, `Cell._mean_functional` | mean over the normal records that follow the indicator rules |
| M2F, M3F | `Cell.nearest_functional` | nearest among the candidates that follow the indicator rules |
| M1N-M3N (correction off) | `NOREPAIR`, `NOREPAIR_BASE`; `search(..., repair=False)` | same target points as M1-M3 |
| line search over 81 values of t | `GRID`, `Cell.search` | stops at the first t that passes C1 and C2 |
| clip to range, round, correction | `FlowRules.project` → `FlowRules.fix_relations`, `FlowRules.recompute_B` in `src/lib/flow_rules.py` | the 14 derived features are recomputed in `recompute_B` |
| value range of each attack | `local_range` in `src/lib/flow_rules.py`, called in `Cell.run` | min/max of the insider's training records of that attack (checked against A2PM) |

## 2. TRIAD (paper section 4)

| Paper | Code | Notes |
|---|---|---|
| C1 passing the model | `Cell.search`: `self.probs(X) < THR` | |
| C2 flow-feature consistency | `FlowRules.ruler` in `src/lib/flow_rules.py` | returns **four** flags, see the warning below |
| Table 1 rules R1-R30, TCP, bounds (full list: `rules.md`) | `FlowRules.relation_checks` | `DUR_MAX = 120e6` μs, `PKT_MAX = 65535` |
| derived-feature formulas | `FlowRules.derived_ok`, `FlowRules.recompute_B` | |
| C2 rules checked on real flows | `fixed_rule_table`, `mutation_test` in `src/s4_consistency_rules.py` | every real flow must pass; broken flows must fail |
| C2 cross-check with tabularbench | `FlowRules.tb_constraints`, `tb_checker` | agreement recorded as `tb_agree` / `tb_n` |
| C3 indicator rules F1-F6 | `FUNC_RULES` and `Cell.functional` in `src/lib/attack.py` | attack groups: `GROUPS` in `src/lib/data.py` |
| F5 minimum rate | `Cell.run`: `rmin` | from all clients' training records of the fold, not only the insider's |

> **Watch out: the names `c2`, `c3`, `c4` in the code are not the paper's C2 and C3.** `FlowRules.ruler` splits the
> paper's **C2** into four parts:
>
> | Code flag | Part of the paper's C2 |
> |---|---|
> | `c2` | features the insider cannot change kept their values ("Immutable features") |
> | `c3` | value format: non-negative integers, sent bytes > 0 |
> | `c4` | derived-feature formulas and the relations of `relation_checks` (R1-R30, DUR_FLOOR, and U1-U3 for UDP flows) |
> | `range` / `rg` | values within the attack's observed range |
>
> The paper's C2 holds when all four hold. The paper's **C3** is `fn_ok` (from `Cell.functional`).

The 49 rules of Table 1 and their names in the code:

| Table 1 group | Rules | Code |
|---|---|---|
| Immutable features | 1 | `c2` flag (`FlowRules.ruler`) |
| Value format | 3 | `c3` flag (`FlowRules.ruler`) |
| Derived-feature formulas | 14 | `FlowRules.derived_ok` (part of `c4`) |
| Time | 6 | `R1`-`R6` in `FlowRules.relation_checks` |
| Size | 5 | `R7`-`R11` |
| Count | 2 | `R12`-`R13` |
| TCP | 4 | `R14`-`R17` |
| Upper bounds | 2 | `R18`-`R19` (`DUR_MAX`, `PKT_MAX`) |
| Duration lower bound | 1 | `DUR_FLOOR` |
| Same-unit (mean ≤ max, part ≤ whole) | 11 | `R20`-`R30` |
| | **49** | |

`R14`-`R17` and `R20`-`R30` apply to TCP flows only; `U1`-`U3` are their counterparts for UDP flows and are not
among the 49 rules of Table 1. Each target is judged with its own protocol; the number of non-TCP targets of a cell is
recorded as `n_non_tcp_targets`. When mined invariants are loaded (the `*_strict` columns), `relation_checks` also
returns `I0`, `I1`, ...; those are not part of the paper's C2.

## 3. Metrics and averaging (paper 5.1.3)

| Paper | Code |
|---|---|
| \|T\| | `caught` |
| \|P\| (passed C1) | `passed` |
| \|E\| (passed C1 and C2) | `success` = `passed & c2 & c3 & c4 & range` (in `Cell.run`) |
| \|V\| (passed C1, C2 and C3) | `true_success` = `success & fn_ok` |
| AS = \|E\| / \|T\| (Table 3) | `paper/tables.py`: `success / caught` |
| RES = \|V\| / \|E\| (Table 5, C3 passed) | `paper/tables.py`: `true_success / success` |
| joint rate \|V\| / \|T\| (Table 5, C1-C3 passed) | `paper/tables.py`: `true_success / caught` |
| CVR = \|P \ E\| / \|P\| (Table 4) | `paper/tables.py`: `inv_c4 / passed` for M1N-M3N. Without correction only `c4` can fail (`src/s9_without_correction.py` checks that `inv_c2`, `inv_c3` and `inv_range` are 0), so this equals `invalid / passed` |
| per-insider → per-fold mean → mean ± SD over folds | `fold_means` and `rate` in `paper/tables.py`. Cells with a zero denominator are left out |
| "Total (8 attacks)": add counts first, then divide | `runs` in `paper/tables.py` (`TOTAL`) |

## 4. Columns of `results/s8_fedevade_triad/summary_all.csv`

One row per cell × attack × method (13,440 rows). `results/s9_without_correction/summary_all.csv` has the same columns.

Identifying columns:

| Column | Meaning |
|---|---|
| `cell` | cell name |
| `kind` | `mlp` or `cnn` |
| `env` | `iid`, `a1.0`, `a0.5`, `a0.1` (Dirichlet α) or `central`. The paper uses `iid` |
| `fold`, `K`, `client` | fold 0-4, number of clients (5; 1 in `central` rows), the insider 0-4 (always 0 in `central` rows) |
| `attack`, `method` | one of the 8 attacks; `M1`-`M3`, `M1F`-`M3F` (paper), `M4`, `M5` (not in the paper) |

Counts used by the paper:

| Column | Meaning |
|---|---|
| `insider_test_n` | test records of this attack (shared targets: the whole fold's test set) |
| `caught` | \|T\|: of these, detected by f |
| `passed` | \|P\| |
| `success` | \|E\| |
| `true_success` | \|V\| |
| `invalid` | \|P \ E\| |
| `inv_c2`, `inv_c3`, `inv_c4`, `inv_range` | of `invalid`, how many broke each part of C2 (see the warning above) |
| `fn_fail_F1` ... `fn_fail_F6` | of `success`, how many broke each F rule |

Why a row may have no attempt:

| Column | Meaning |
|---|---|
| `in_scope` | the insider has training records of this attack (needed for the value range) |
| `applicable`, `reason` | a target point exists; if not, `reason` says why (`no_anchor`, `no_targets`, ...) |
| `anchors_available` | number of M2 anchors |
| `m1_fallback_n`, `goal_fallback_n` | targets whose M1 used the all-port mean / whose F target point was not found |

Recorded but **not used in the paper**:

| Columns | What they are |
|---|---|
| `*_strict` | the same search judged with extra mined invariants (`results/s4_consistency_rules/f*_invariants.json`) |
| `coh76_ok`, `coh12_ok`, `reliable76`, `reliable12` | conformal coherence test (`src/lib/coherence.py`) |
| `evasion_rate`, `true_rate`, `det_*` | pooled rates of this row (the paper averages per insider and fold instead) |
| `t_median`, `l2_median`, `l0_median` | median step t, L2 and L0 change of the successes |
| `tb_n`, `tb_agree` | agreement of C2 with tabularbench's checker |
| methods `M4`, `M5` | M2 target point without C2; M1 target point from all clients' data (not available to an insider) |

## 5. Data and models

| Paper | Code |
|---|---|
| cleaning, labels (5.1.1) | `src/s2_cleaning.py` |
| attack selection (≥ 500 valid connections) | `MIN_VALID` in `src/s3_folds.py` |
| connection-level 5-fold split | `src/lib/partition.py` |
| IID / Dirichlet client partitions | `src/lib/partition.py`, `src/s3_folds.py` |
| MLP and 1D-CNN | `make_mlp`, `CNN1D`, `make_model` in `src/lib/models.py` |
| central candidates, choice by validation F1 | `src/s5_model_selection.py` (`MLP_SPECS`, `CNN_SPECS`) |
| FedAvg, 200 rounds, best validation loss | `src/lib/fl_worker.py`, `src/s6_federated_training.py` |
| deterministic training | `src/lib/train.py` |
