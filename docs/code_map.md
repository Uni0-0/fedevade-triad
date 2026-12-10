# Code map: paper → code

Function names are given instead of line numbers; search for them in the file. `Cell` is in `src/lib/attack.py`,
`FlowRules` in `src/lib/flow_rules.py`.

## Names

The code was written before the paper's final wording:

| Code | Paper |
|---|---|
| goal (`goals`, `m1f_goal`) | target point |
| repair (`repair=`, `fix_relations`, `NOREPAIR`) | correction (`NOREPAIR` = M1N-M3N) |
| function, functional (`FUNC_RULES`, `fn_ok`) | behavior indicators, indicator rules |
| client | institution / insider |
| `caught`, `passed`, `success`, `true_success` | T, P, E, V |

## FedEvade (Section 3)

| Paper | Code |
|---|---|
| global model f, threshold τ = 0.5 | `Cell.probs`; `THR` in `src/lib/train.py` |
| targets T (detected test records; the same for all insiders because s8 and s9 set `shared_targets`) | `Cell.run`: `caught = p0 >= THR` |
| 12 sender-side features A | `SENDER12` in `src/lib/data.py` |
| M1 (same-port normal mean; < 30 records → all TCP normals) | `Cell.port_goals`, `MIN_PORT = 30` |
| M2 (closest missed attack of the same type) | `Cell.run`: `anc`, `goals["M2"]` |
| M3 (closest TCP normal training record of the insider that f calls benign) | `Cell.run`: `m3_rows`, `goals["M3"]` |
| M1F-M3F (only candidates that follow the indicator rules) | `Cell.m1f_goal`, `Cell.nearest_functional` |
| line search, 81 values of t | `GRID`, `Cell.search` |
| clipping, rounding, correction, derived features | `FlowRules.project`, `fix_relations`, `recompute_B` |
| value range | `local_range` in `src/lib/flow_rules.py` |

## TRIAD (Section 4)

| Paper | Code |
|---|---|
| C1 | `Cell.search`: `self.probs(X) < THR` |
| C2 (49 rules + value range; list in `rules.md`) | `FlowRules.ruler`, `relation_checks`, `derived_ok` |
| C3 (F1-F6) | `FUNC_RULES`, `Cell.functional`; F5 minimum: `rmin` (all institutions' training data of the fold) |

**The code flags `c2`, `c3`, `c4` are not the paper's C2 and C3.** `FlowRules.ruler` splits the paper's C2 into
`c2` (immutable features), `c3` (value format), `c4` (derived features and relations R1-R30, duration floor) and
`range`; the paper's C2 holds when all four hold. The paper's C3 is `fn_ok`.

## Metrics (Section 5.1.3), computed in `paper/tables.py`

| Paper | From `summary.csv` |
|---|---|
| AS = \|E\|/\|T\| (Table 3) | `success / caught` |
| CVR = \|P \ E\|/\|P\| (Table 4, M1N-M3N) | `inv_c4 / passed` (without correction only `c4` can fail) |
| RES = \|V\|/\|E\| (Table 5, C3 passed) | `true_success / success` |
| \|V\|/\|T\| (Table 5, C1-C3 passed) | `true_success / caught` |

Each rate is computed per run (model × fold × insider), averaged over the insiders of a fold that have a value, then reported as mean
± sample SD over the 5 folds (`fold_means`, `rate`). Runs with a zero denominator are left out (†: fewer than 5
folds). "Total (8 attacks)" adds the counts of the 8 attacks within a run before dividing.

## `summary.csv` columns

One row per cell × attack × method. `results/s8_fedevade_triad/summary.csv`: 13,440 rows, methods M1-M3, M1F-M3F, M4,
M5. `results/s9_without_correction/summary.csv`: 1,200 rows, the same columns, methods M1N-M3N, IID only.

| Column | Meaning |
|---|---|
| `cell` | cell name, for example `mlp_f0_iid_K5_c0` |
| `kind`, `env`, `fold`, `K`, `client` | `mlp`/`cnn`; `iid` (paper), `a1.0`/`a0.5`/`a0.1`, `central`; fold 0-4; K = 5 (1 for `central`); insider 0-4 (0 for `central`) |
| `attack`, `method` | one of the 8 attacks; `M1`-`M3`, `M1F`-`M3F` (s8), `M1N`-`M3N` (s9); `M4`, `M5` (s8, not in the paper) |
| `caught`, `passed`, `success`, `true_success` | \|T\|, \|P\|, \|E\|, \|V\| |
| `invalid`, `inv_c2`, `inv_c3`, `inv_c4`, `inv_range` | \|P \ E\| and which part of C2 failed |
| `fn_fail_F1` ... `fn_fail_F6` | of \|E\|, how many broke each indicator rule |
| `applicable`, `reason` | whether the method was run; `reason` says why not (`no_targets`, `no_local_attack_train`, `no_anchor` for M2/M2F) |

Other columns (`*_strict`, `coh*`, `tb_*`, `*_median`, ...) are recorded extra checks and statistics, not used in the
paper.
