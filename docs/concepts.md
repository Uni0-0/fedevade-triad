# Concepts: the paper in plain words

No code here. After reading this page you should be able to follow `pipeline.md` and `code_map.md`. The words are
the paper's; section 6 lists the older names that still appear in the code.

## 1. The setting

**Network intrusion detection (NIDS).** Network traffic is summarised into *flow records*: one record per connection,
with about 80 numbers (flow features) such as the number of packets sent, the bytes sent, the time between packets
and the duration. A machine-learning model reads the 76 numeric features of a record and outputs a score between 0
and 1. A score of 0.5 or more means "attack" (detected), below 0.5 means "benign".

**Labels.** In the revised CIC-IDS2017, every record is BENIGN, one of several attack types, or an "Attempted"
attack that never got through. For training, attacks are 1 and both BENIGN and Attempted records are 0. In this
documentation **normal** means label BENIGN; Attempted records are never used as target points.

**Valid records.** Two kinds of records are set aside when choosing targets, anchors and value ranges: attack records
that carry no data (sent bytes = 0, a connection that was never really established) and records whose 76 features
exactly equal a record with a different label (the model cannot tell them apart). All other records are **valid**.
The 8 attack types are those with at least 500 valid records.

**Federated learning (FL).** K institutions (here K = 5) want one good model but cannot share their raw traffic.
Each round, every institution trains the current model on its own data for one epoch and sends only the weights to a
server; the server averages them (FedAvg) and sends the average back. Training runs 200 rounds; the averaged model of
the round with the lowest validation loss becomes the **global model f**, and every institution deploys it.

**The insider.** One of the five institutions has a malicious insider. The insider trains honestly (no poisoning),
so nothing looks wrong during training. But after training the insider has an exact copy of f, the model the other
four institutions (the *victim institutions*) use. The insider can now try, in private, to change its own attack
traffic until f calls it benign, and then send that traffic to a victim institution. This is **FedEvade**.

What the insider knows and can do (threat model):
- knows f completely, plus its own institution's data and labels, and the destination port of the target service;
- does not know the other institutions' data (one exception in the evaluation, see F5 in section 3);
- can only change what its own host sends: the 12 **sender-side features** (for example Flow Duration, Total Fwd
  Packet, Total Length of Fwd Packet, Fwd IAT Min). Features set by the receiving side cannot be changed. 14
  **derived features** (for example Fwd Packet Length Mean = sent bytes / sent packets) change with them.

## 2. How the insider changes a record (FedEvade)

1. **Target x.** A valid attack record that f detects (score ≥ 0.5), an *initially detected record*. The set of
   targets is T. In this run all insiders attack the same targets: every detected record of that attack type in the
   fold's test set.
2. **Target point g.** A point "on the benign side" that decides the direction of the change, taken from the
   insider's own training data:
   - **M1, same-service normal mean**: the average of the insider's normal TCP records with the same destination
     port as the target (if fewer than 30 such records, the average of all its normal TCP records).
   - **M2, missed attack of the same type**: the closest valid record of the same attack type that f already calls
     benign (an *anchor*, a false negative). If there is none, the attempt fails.
   - **M3, closest normal**: the closest normal TCP record that f calls benign.
   - "Closest" is measured on the 12 sender-side features, after the same scaling the model uses.
   - **M1F, M2F, M3F** are the same, but only candidates that follow the indicator rules of the attack (section 3,
     comparing the candidate with the target) are allowed (the *indicator condition*). If no candidate qualifies,
     that target cannot move and counts as a failure.
3. **Line search.** Only the 12 sender-side features move, along the straight line from x to g:
   `x_A(t) = x_A + t (g_A - x_A)`. t takes 81 values (0, and 80 log-spaced values from 1e-5 to 1), smallest first,
   so the first success is close to the smallest change.
4. **Correction.** Every test point is made realistic before it is judged. Three steps, applied 10 times in a row:
   clip the 12 features to the range seen for that attack type in the insider's training data; round them to
   non-negative integers; adjust them in a fixed order so that the relations between features hold (the correction
   step). Then the 14 derived features are recomputed; the other 50 features stay as they were. If the relations
   still fail after the 10 passes, C2 rejects this t and the search moves on.
5. **Stop** at the first t where the corrected point passes both C1 and C2. If no t works, the attempt fails.
6. **M1N, M2N, M3N** are the same search with the correction step turned off: the test point is still clipped,
   rounded and its derived features recomputed, but relations are not adjusted, and the search stops at the first t
   that passes C1. They are used only to measure how often ignoring the relations breaks them (RQ2, Table 4).

## 3. How a modified record is judged (TRIAD)

A modified record x′ is checked in order:

| Check | Question | Rule |
|---|---|---|
| **C1** passing the model | does f call it benign? | f(x′) < 0.5 |
| **C2** flow-feature consistency | could this record appear in real traffic? | 49 consistency rules (Table 1) and the observed value range |
| **C3** behavior indicators | does it still show the indicators of its attack type? | the indicator rules of its attack group (Table 2) |

C2 in more detail (Table 1; `rules.md` lists all 49 rules): features the insider cannot change keep their values;
values are non-negative integers and sent bytes > 0; the 14 derived features equal their formulas; and relations
such as "sum of inter-arrival times ≤ flow duration", "packets × min length ≤ sent bytes ≤ packets × max length",
"header length between 20 and 60 bytes per packet", "flow duration ≤ 120 s", "mean ≤ max".

C3, the indicator rules (Table 2). Each is a *necessary* condition: breaking it means the record can hardly behave as
that attack.

| Rule | Meaning |
|---|---|
| F1 | at least one sent packet carries data |
| F2 | sent bytes do not decrease (the login attempt or bot message must still be sent) |
| F3 | flow duration does not decrease (slow DoS must hold the connection) |
| F4 | sent packet rate does not increase (slow DoS must stay slow) |
| F5 | sent packet rate ≥ the lowest rate this attack showed in the training data of **all** institutions in the fold (volumetric DoS must be fast) |
| F6 | flow duration does not increase (brute force must retry quickly) |

F5 is the one place where data beyond the insider's own is used: the paper defines its minimum over the whole fold's
training data, and the same minimum is used when M1F-M3F choose target points for volumetric DoS.

| Attack group | Attacks | Rules |
|---|---|---|
| Brute force | FTP-Patator, SSH-Patator | F1, F2, F6 |
| Slow DoS | DoS slowloris, DoS Slowhttptest | F1, F3, F4 |
| Volumetric DoS | DoS Hulk, DoS GoldenEye, DDoS | F1, F5 |
| Bot | Bot | F1, F2 |

## 4. The numbers

Count, for one attack type:

- **T**: targets (initially detected records);
- **P**: modified records that pass C1;
- **E**: of P, those that also pass C2 (successful evasion);
- **V**: of E, those that also pass C3 (indicator-retaining evasion).

So V ⊆ E ⊆ P ⊆ T, and

| Metric | Formula | Answers | Paper |
|---|---|---|---|
| **AS**, evasion success rate | \|E\| / \|T\| | RQ1: can the insider evade? | Table 3 |
| **CVR**, consistency violation rate | \|P \ E\| / \|P\| (for M1N-M3N) | RQ2: does evasion without correction break consistency? | Table 4 |
| **RES**, indicator retention rate | \|V\| / \|E\| | RQ3: do the evasions keep their behavior indicators? | Table 5, "C3 passed" |
| joint rate | \|V\| / \|T\| | RQ3: how many initially detected records pass all three checks? | Table 5, "C1-C3 passed" |

Why CVR uses M1N-M3N: the searches with correction look for a point that passes C1 **and** C2 at the same t, so every
point they return is already in E, and P = E by construction. Only the searches without correction stop at C1
alone, so only they can return points in P that are not in E.

Why the joint rate as well as RES: RES only looks at records that already evaded. A target point can raise RES while
lowering AS; the joint rate shows how many of the original attacks end up as indicator-retaining evasions.

## 5. How results are averaged

- A **fold** is one of 5 splits of the data (connection-level, stratified: 70 % train, 10 % validation, 20 % test).
  Nothing from the test part is used to build models, ranges or target points.
- A **cell** (the paper also says *run*) is one model × data condition × fold × insider. The paper uses the IID
  condition with K = 5: 2 models × 5 folds × 5 insiders = 50 cells. (Stage s8 also runs three skewed conditions and a
  central baseline, 210 cells in all; in a central cell there is no FL and the single "client" 0 holds all training
  data.)
- Under IID the 5 insiders of a fold attack the same model and the same targets; they differ in their own data, and
  so in their target points and value ranges. Averaging over them gives the result for a typical insider.
- Each metric is computed per cell, averaged over the 5 insiders of a fold, and the paper reports the mean ± sample
  standard deviation over the 5 folds. Cells with a zero denominator are left out; † (`n`) is shown when fewer than 5
  folds have a value. "Total (8 attacks)" adds up the counts of all 8 attacks in each cell before dividing. Counts in
  parentheses in Tables 3-5 are means over the 25 runs of a model.

## 6. Words used in the code and outputs

The code was written before the paper's final wording. These names mean the same thing:

| In the code and its outputs | In the paper |
|---|---|
| goal, `goals`, `goal_from`, `m1f_goal` | target point g |
| repair, `repair=True`, `fix_relations`, `NOREPAIR` | correction (`NOREPAIR` = M1N-M3N, correction turned off) |
| function, functional, `fn_ok`, `FUNC_RULES`, `fn_fail_F1`... | behavior indicators, indicator rules F1-F6 |
| `true_success`, "function-preserving evasion" | V, indicator-retaining evasion |
| "constraint violation", `rq2_c2_violation` | consistency violation |
| organisation, 기관 (Korean report) | institution, insider |

Other words:

| Word | Meaning |
|---|---|
| fold `k` / `f0`-`f4` | one of the 5 data splits. The Korean report calls a fold a "seed" (시드), because the fold number is also its random seed |
| client / insider `c` | one of the K = 5 institutions; in a cell, the insider |
| env / condition | how training data is spread over institutions: `iid`, or Dirichlet `a1.0`, `a0.5`, `a0.1` (each institution gets the attack types in random proportions; smaller α = more uneven); `central` = no FL. The paper reports `iid` |
| cell | model × condition × fold × insider (see section 5) |
| valid | see section 1 |
| target / `caught` | an initially detected record (T) |
| anchor | for M2, the missed attack of the same type |
| `passed`, `success`, `true_success` | P, E, V |
| `invalid` | P \ E (passed C1 but broke C2) |
| sender-side 12 (`SENDER12`, `A`) | the features the insider may change |
| `THR` | the detection threshold τ = 0.5 |
| `GRID` | the 81 values of t |
| coherence test, RF judge, `*_strict` | extra judges recorded in every cell but **not** used for the paper's metrics: a conformal test of whether a record still looks like its attack class, a random-forest attack classifier, and C2 with extra relations mined from data |
| FedArtML, tabularbench, A2PM | published tools whose needed parts are in `src/lib/external/`: label-skew measurement, an independent checker for feature constraints (used to cross-check C2), and value ranges |
| v4, v5, v6 (`V6_ROOT`, `reference_v4.json`) | internal version tags of the code base; they carry no meaning for the method |
