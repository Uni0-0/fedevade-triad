# Concepts: the paper in plain words

No code here. After reading this page you should be able to follow `pipeline.md` and `code_map.md`.

## 1. The setting

**Network intrusion detection (NIDS).** Network traffic is summarised into *flow records*: one record per connection,
with about 80 numbers such as the number of packets sent, the bytes sent, the time between packets and the duration.
A machine-learning model reads the 76 numeric features of a record and outputs a score between 0 and 1. A score of
0.5 or more means "attack" (detected), below 0.5 means "normal".

**Labels.** In the corrected CIC-IDS2017, every record is BENIGN, one of several attack types, or an "Attempted"
attack that never got through. For training, attacks are 1 and both BENIGN and Attempted records are 0. In this
documentation **normal** means label BENIGN; Attempted records are never used as goal points.

**Valid records.** Two kinds of records are set aside when choosing targets, anchors and value ranges: attack records
that carry no data (sent bytes = 0, an empty connection) and records whose 76 features exactly equal a record with a
different label (the model cannot tell them apart). All other records are **valid**. The 8 attack types are those
with at least 500 valid records.

**Federated learning (FL).** K organisations (here K = 5) want one good model but cannot share their raw traffic.
Each round, every organisation trains the current model on its own data for one epoch and sends only the weights to a
server; the server averages them (FedAvg) and sends the average back. Training runs 200 rounds; the averaged model of
the round with the lowest validation loss becomes the **global model f**, and every organisation runs it.

**The insider.** One of the five organisations has a malicious insider. The insider trains honestly (no poisoning),
so nothing looks wrong during training. But after training the insider has an exact copy of f, the model the other
four organisations use. The insider can now try, in private, to change its own attack traffic until f calls it
normal, and then send that traffic to another organisation. This is **FedEvade**.

What the insider knows and can do (threat model):
- knows f completely, plus its own organisation's data and labels, and the destination port of the target service;
- does not know the other organisations' data (one exception in the evaluation, see F5 in section 3);
- can only change what its own host sends: the 12 **sender-side features** (for example Flow Duration, Total Fwd
  Packet, Total Length of Fwd Packet, Fwd IAT Min). Features set by the receiving side cannot be changed. 14
  **derived features** (for example Fwd Packet Length Mean = sent bytes / sent packets) change with them.

## 2. How the insider changes a record (FedEvade)

1. **Target x.** A valid attack record that f detects (score ≥ 0.5). The set of targets is T. In this run all
   insiders attack the same targets: every detected record of that attack type in the fold's test set.
2. **Goal point g.** A record "on the normal side" to move towards, chosen from the insider's own training data:
   - **M1, same-service normal mean**: the average of the insider's normal TCP records with the same destination
     port as the target (if fewer than 30 such records, the average of all its normal TCP records).
   - **M2, missed attack of the same type**: the closest valid record of the same attack type that f already calls
     normal (an *anchor*). If there is none, the attempt fails.
   - **M3, nearest normal**: the closest normal TCP record that f calls normal.
   - "Closest" is measured on the 12 sender-side features, after the same scaling the model uses.
   - **M1F, M2F, M3F** are the same, but only candidates that keep the attack's function (the F rules of section 3,
     comparing the candidate with the target) are allowed. If no candidate qualifies, that target cannot move and
     counts as a failure.
3. **Line search.** Only the 12 sender-side features move, along the straight line from x to g:
   `x_A(t) = x_A + t (g_A - x_A)`. t takes 81 values (0, and 80 log-spaced values from 1e-5 to 1), smallest first,
   so the first success is close to the smallest change.
4. **Repair.** Every trial point is made realistic before it is judged. Three steps, applied 10 times in a row:
   clip the 12 features to the range seen for that attack type in the insider's training data; round them to
   non-negative integers; adjust them in a fixed order so that the feature relations hold. Then the 14 derived
   features are recomputed; the other 50 features stay as they were. If the relations still fail after the 10
   passes, C2 rejects this t and the search moves on.
5. **Stop** at the first t where the repaired point passes both C1 and C2. If no t works, the attempt fails.
6. **M1N, M2N, M3N** are the same search without the relation adjustment: the trial point is still clipped, rounded
   and its derived features recomputed, but relations are not fixed, and the search stops at the first t that
   passes C1. They are used only to measure how often ignoring the relations breaks them (RQ2, Table 5).

## 3. How a changed record is judged (TRIAD)

A changed record x′ is checked in order:

| Check | Question | Rule |
|---|---|---|
| **C1** model passed | does f call it normal? | f(x′) < 0.5 |
| **C2** consistent flow | could this record exist on a real network? | 49 rules between features (Table 1) and the observed value range |
| **C3** attack still works | does it still behave like this attack type? | the F rules of its attack group (Table 2) |

C2 in more detail (Table 1; `code_map.md` lists the code name of every rule group): features the insider cannot
change keep their values; values are non-negative integers and sent bytes > 0; the 14 derived features equal their
formulas; and relations such as "sum of inter-arrival times ≤ flow duration", "packets × min length ≤ sent bytes ≤
packets × max length", "header length between 20 and 60 bytes per packet", "flow duration ≤ 120 s", "mean ≤ max".

C3, the function rules (Table 2). Each is a *necessary* condition: breaking it means the record can hardly be that
attack.

| Rule | Meaning |
|---|---|
| F1 | at least one sent packet carries data |
| F2 | sent bytes do not decrease (the login attempt or bot message must still be sent) |
| F3 | flow duration does not decrease (slow DoS must hold the connection) |
| F4 | sent packet rate does not increase (slow DoS must stay slow) |
| F5 | sent packet rate ≥ the lowest rate this attack showed in the training data of **all** organisations in the fold (volumetric DoS must be fast) |
| F6 | flow duration does not increase (brute force must retry quickly) |

F5 is the one place where data beyond the insider's own is used: the paper defines its minimum over the whole fold's
training data, and the same minimum is used when M1F-M3F choose goal points for volumetric DoS.

| Attack group | Attacks | Rules |
|---|---|---|
| Brute force | FTP-Patator, SSH-Patator | F1, F2, F6 |
| Slow DoS | DoS slowloris, DoS Slowhttptest | F1, F3, F4 |
| Volumetric DoS | DoS Hulk, DoS GoldenEye, DDoS | F1, F5 |
| Bot | Bot | F1, F2 |

## 4. The three numbers

Count, for one attack type:

- **T**: targets (valid attack records that f detects);
- **P**: changed records that pass C1;
- **E**: of P, those that also pass C2 (successful evasion);
- **V**: of E, those that also pass C3 (evasion that still works as an attack).

So V ⊆ E ⊆ P ⊆ T, and

| Metric | Formula | Answers |
|---|---|---|
| **AS**, evasion success rate | \|E\| / \|T\| | RQ1: can the insider evade? |
| **CVR**, constraint violation rate | \|P \ E\| / \|P\| (for M1N-M3N) | RQ2: does evasion that ignores the relations break them? |
| **RES**, function retention rate | \|V\| / \|E\| | RQ3: do the evasions still work as attacks? |

Why CVR uses M1N-M3N: the searches with repair look for a point that passes C1 **and** C2 at the same t, so every
point they return is already in E, and P = E by construction. Only the searches without repair stop at C1 alone,
so only they can return points in P that are not in E.

## 5. How results are averaged

- A **fold** is one of 5 splits of the data (connection-level, stratified: 70 % train, 10 % validation, 20 % test).
  Nothing from the test part is used to build models, ranges or goal points.
- A **cell** is one model × data condition × fold × insider. The paper uses the IID condition with K = 5:
  2 models × 5 folds × 5 insiders = 50 cells. (Stage s8 also runs three skewed conditions and a central baseline,
  210 cells in all; in a central cell there is no FL and the single "client" 0 holds all training data.)
- Under IID the 5 insiders of a fold attack the same model and the same targets; they differ in their own data, and
  so in their goal points and value ranges. Averaging over them gives the result for a typical insider.
- Each metric is computed per cell, averaged over the 5 insiders of a fold, and the paper reports the mean ± sample
  standard deviation over the 5 folds. For RES, cells with E = 0 have no value and are left out; `n` is shown when
  fewer than 5 folds have a value. (For AS every cell of this run has targets.) "Total (8 attacks)" adds up the
  counts of all 8 attacks in each cell before dividing.

## 6. Words used in the code and outputs

| Word | Meaning |
|---|---|
| fold `k` / `f0`-`f4` | one of the 5 data splits. The Korean report calls a fold a "seed" (시드), because the fold number is also its random seed |
| client / insider `c` | one of the K = 5 organisations; in a cell, the insider. The Korean report says 기관 (organisation) |
| env / condition | how training data is spread over organisations: `iid`, or Dirichlet `a1.0`, `a0.5`, `a0.1` (each organisation gets the attack types in random proportions; smaller α = more uneven); `central` = no FL. The paper reports `iid` |
| cell | model × condition × fold × insider (see section 5) |
| valid | see section 1 |
| target / `caught` | a valid attack record that f detects (T) |
| goal / anchor | the goal point g; for M2 the missed same-type attack |
| `passed`, `success`, `true_success` | P, E, V |
| `invalid` | P \ E (passed C1 but broke C2) |
| sender-side 12 (`SENDER12`, `A`) | the features the insider may change |
| `THR` | the detection threshold, 0.5 |
| `GRID` | the 81 values of t |
| coherence test, RF judge, `*_strict` | extra judges recorded in every cell but **not** used for the paper's metrics: a conformal test of whether a record still looks like its attack class, a random-forest attack classifier, and C2 with extra relations mined from data |
| FedArtML, tabularbench, A2PM | published tools whose needed parts are in `src/lib/external/`: label-skew measurement, an independent checker for feature constraints (used to cross-check C2), and value ranges |
| v4, v5, v6 (`V6_ROOT`, `reference_v4.json`) | internal version tags of the code base; they carry no meaning for the method |
