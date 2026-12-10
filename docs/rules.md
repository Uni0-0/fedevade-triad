# The rules of TRIAD: all 49 consistency rules (C2) and the indicator rules (C3)

The paper's Table 1 summarises the 49 consistency rules of C2 and Table 2 the indicator rules F1-F6 of C3. This page
lists every rule as the code checks it. C2 consistency rules: `FlowRules` in `src/lib/flow_rules.py`. C3 indicator rules:
`FUNC_RULES` and `Cell.functional` in `src/lib/attack.py`.

Notation: x is the original record (the target) and x′ the modified record that is judged. N = Total Fwd Packet
(sent packets), L = Total Length of Fwd Packet (sent bytes), min/max = Fwd Packet Length Min/Max, IAT = the time
between two sent packets (Fwd IAT Min/Max/Total), duration = Flow Duration. Times are in microseconds (μs). Comparisons
allow a small tolerance: mostly 1e-6; R4 and R5 allow ±1 μs; R6, R11-R16 are exact; R20-R30 allow 1e-6 + 1e-6·|right
side| (`relation_checks`).

The code flags `c2`, `c3`, `c4` and `rg` named below are parts of check C2; they are not the checks C2 and C3.

## Which features may change

| Group | Count | Features |
|---|---|---|
| Sender-side features A (the insider moves these) | 12 | Flow Duration, Total Fwd Packet, Total Length of Fwd Packet, Fwd Packet Length Max, Fwd Packet Length Min, Fwd IAT Total, Fwd IAT Max, Fwd IAT Min, Fwd PSH Flags, Fwd Header Length, FWD Init Win Bytes, Fwd Act Data Pkts |
| Derived features (recomputed from A) | 14 | listed in the "Derived features" rules below |
| Fixed features (keep their value) | 50 | all other input features, for example everything measured on the receiving side (Bwd ...) |

## C2: the 49 consistency rules

### Immutable features (1 rule): code flag `c2`

| # | Rule |
|---|---|
| 1 | The 50 fixed features of x′ equal those of x |

### Value format (3 rules): code flag `c3` (`FlowRules.format_ok`)

| # | Rule |
|---|---|
| 2 | The 12 sender-side features are integers |
| 3 | All features are ≥ 0 |
| 4 | Sent bytes L > 0 |

### Derived features (14 rules): part of code flag `c4` (`FlowRules.derived_ok`, formulas in `recompute_B`)

Each derived feature must equal its formula (duration in seconds where a rate is computed; division by 0 gives 0).
Lb, Nb = bytes and packets of the backward direction (fixed).

| # | Derived feature | Formula |
|---|---|---|
| 5 | Fwd Packet Length Mean | L / N |
| 6 | Fwd Segment Size Avg | L / N |
| 7 | Average Packet Size | (L + Lb) / (N + Nb) |
| 8 | Packet Length Mean | (L + Lb) / (N + Nb) |
| 9 | Flow Bytes/s | (L + Lb) / duration |
| 10 | Flow Packets/s | (N + Nb) / duration |
| 11 | Fwd Packets/s | N / duration |
| 12 | Down/Up Ratio | Nb / N |
| 13 | Fwd IAT Mean | Fwd IAT Total / (N − 1) |
| 14 | PSH Flag Count | Fwd PSH Flags + Bwd PSH Flags |
| 15 | URG Flag Count | Fwd URG Flags + Bwd URG Flags |
| 16 | Bwd Packets/s | Nb / duration |
| 17 | Flow IAT Mean | Flow Duration / (N + Nb − 1) |
| 18 | Packet Length Max | max(Fwd Packet Length Max, Bwd Packet Length Max) |

### Relations between features (31 rules): part of code flag `c4` (`FlowRules.relation_checks`)

| # | Code | Group | Rule |
|---|---|---|---|
| 19 | R1 | Time | Fwd IAT Total ≤ duration |
| 20 | R2 | Time | Fwd IAT Min ≤ Fwd IAT Max |
| 21 | R3 | Time | Fwd IAT Max ≤ Fwd IAT Total |
| 22 | R4 | Time | Fwd IAT Total ≥ (N − 1) · Fwd IAT Min − 1 |
| 23 | R5 | Time | Fwd IAT Total ≤ (N − 1) · Fwd IAT Max + 1 |
| 24 | R6 | Time | if N = 1: Fwd IAT Total = Max = Min = 0 |
| 25 | R7 | Size | min ≤ max |
| 26 | R8 | Size | L ≤ N · max |
| 27 | R9 | Size | L ≥ N · min |
| 28 | R10 | Size | max ≤ L |
| 29 | R11 | Size | if N = 1: min = max = L |
| 30 | R12 | Count | Fwd PSH Flags ≤ N |
| 31 | R13 | Count | Fwd Act Data Pkts ≤ N |
| 32 | R14 | TCP | Fwd Header Length ≥ 20 · N |
| 33 | R15 | TCP | Fwd Header Length ≤ 60 · N |
| 34 | R16 | TCP | FWD Init Win Bytes ≤ 65,535 |
| 35 | R17 | TCP | Fwd Header Length is a multiple of 4 |
| 36 | R18 | Upper bound | duration ≤ 120 s (120,000,000 μs) |
| 37 | R19 | Upper bound | max ≤ 65,535 bytes |
| 38 | DUR_FLOOR | Duration lower bound | duration ≥ the largest of the 16 fixed time features (Bwd IAT Total/Max/Min/Mean/Std, Flow IAT Max/Min/Std, Idle Mean/Std/Max/Min, Active Mean/Std/Max/Min) |
| 39 | R20 | Same unit | Flow IAT Mean ≤ Flow IAT Max |
| 40 | R21 | Same unit | Flow IAT Min ≤ Flow IAT Mean |
| 41 | R22 | Same unit | Fwd IAT Std ≤ Fwd IAT Max |
| 42 | R23 | Same unit | Fwd Packet Length Std ≤ max |
| 43 | R24 | Same unit | Packet Length Std ≤ Packet Length Max |
| 44 | R25 | Same unit | Packet Length Min ≤ Packet Length Mean |
| 45 | R26 | Same unit | Subflow Fwd Packets ≤ N |
| 46 | R27 | Same unit | Subflow Fwd Bytes ≤ L |
| 47 | R28 | Same unit | Fwd Packet/Bulk Avg ≤ N |
| 48 | R29 | Same unit | Fwd Bytes/Bulk Avg ≤ L |
| 49 | R30 | Same unit | Fwd Seg Size Min ≤ Fwd Header Length |

R14-R17 and R20-R30 apply to TCP flows; each target is judged with its own protocol. For UDP flows R14-R17 are
replaced by U1-U3 (header length = 8 · N, no PSH flags, window = 0; part of flag `c4`, not among the 49) and R20-R30 are
not checked. All 8 attacks evaluated are TCP.

### Value range (not counted among the 49): code flag `rg`

Each of the 12 sender-side features of x′ lies within the minimum and maximum of that feature over the insider's own
valid (established-connection) training records of the same attack type (`local_range` in `src/lib/flow_rules.py`).

x′ passes C2 only if all 49 rules and the value range hold (`c2 & c3 & c4 & rg` in the code).

### How the rules were checked

Stage s4 (`src/s4_consistency_rules.py`) checks that every real validation and test flow (valid connections; benign TCP/UDP flows and
the 8 attacks; sent bytes > 0 only for the attacks) passes the rules, and that deliberately broken flows fail them (`fixed_rule_table`, `mutation_test`). The rules are also written a second time in the constraint
language of tabularbench (`FlowRules.tb_constraints`), and every attack cell records how often the two agree
(`tb_n`, `tb_agree` in `results/s8_fedevade_triad/summary.csv`). The `*_strict` columns there come from an extra check
with relations mined from the data (`results/s4_consistency_rules/f*_invariants.json`); they are not used for the
paper's tables.

## C3: the indicator rules F1-F6

Each rule is a necessary condition: breaking it means the record can hardly behave as that attack. x′ is compared with
the original x, or with values observed in training records of the same attack.

| Rule | Code check | Meaning |
|---|---|---|
| F1 | Fwd Act Data Pkts(x′) ≥ 1 | at least one sent packet carries data |
| F2 | L(x′) ≥ L(x) | sent bytes do not decrease (login attempts, bot messages) |
| F3 | duration(x′) ≥ duration(x) | the connection is held at least as long (slow DoS) |
| F4 | Fwd Packets/s(x′) ≤ Fwd Packets/s(x) | the sending rate does not increase (slow DoS) |
| F5 | Fwd Packets/s(x′) ≥ the lowest Fwd Packets/s of this attack in the valid training records of **all** institutions in the fold | requests are still sent fast (volumetric DoS) |
| F6 | duration(x′) ≤ duration(x) | the connection is not longer (brute force retries quickly) |

| Attack group | Attacks | Rules |
|---|---|---|
| Brute force | FTP-Patator, SSH-Patator | F1, F2, F6 |
| Slow DoS | DoS slowloris, DoS Slowhttptest | F1, F3, F4 |
| Volumetric DoS | DoS Hulk, DoS GoldenEye, DDoS | F1, F5 |
| Bot | Bot | F1, F2 |

The comparisons in F2-F6 allow a tolerance of 1e-6 · max(1, |value|). Target points M1F-M3F use the same rules to
choose their candidates (`Cell.m1f_goal`, `Cell.nearest_functional`).
