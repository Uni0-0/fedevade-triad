# Re-implementing FedEvade and TRIAD

This page describes the method independently of this code base, so that you can apply it to another dataset or
model. `code_map.md` shows where each step is in this repository.

## What you need

- a trained detector `f(x) -> score in [0, 1]`, with a threshold (here 0.5);
- the insider's own labelled training data, and the records to attack (targets);
- the list of features the attacker controls (`A`, here 12 sender-side flow features), the features computed from
  them (`D`, here 14), and the rest (fixed);
- the consistency rules between flow features (C2) and, per attack group, the indicator rules (C3).

## Step 1: targets and target points

```
T = [x for x in attack_records_of_type(a) if f(x) >= 0.5]           # detected attacks

dist(u, v) = || scale(u)[A] - scale(v)[A] ||_2                        # same scaling as the model input

M1(x) = mean of insider's normal TCP records with dst_port == port(x)  # if fewer than 30: mean of all normal TCP
M2(x) = argmin dist(x, y) over insider's training records y of type a with f(y) < 0.5   # none -> attempt fails
M3(x) = argmin dist(x, y) over insider's normal TCP training records y with f(y) < 0.5

M1F, M2F, M3F: the same, but only over candidates y that satisfy the indicator rules of type a
               when y's values are compared with x's (e.g. F2: sent_bytes(y) >= sent_bytes(x))
```

## Step 2: line search with correction

```
GRID = [0] + 80 values log-spaced from 1e-5 to 1                      # 81 values, increasing

for t in GRID:
    z = x.copy()
    z[A] = x[A] + t * (g[A] - x[A])                                   # move only the controlled features
    z = correct(z)                                                    # M1N-M3N: without step 3
    if f(z) < 0.5 and C2(z, x):                                       # M1N-M3N: only f(z) < 0.5
        return z, t                                                   # first point that passes
return None                                                           # evasion failed
```

`correct(z)`, as in this code (`FlowRules.project` in `src/lib/flow_rules.py`):

1. clip each controlled feature to `[min, max]` of the insider's training records of type `a`;
2. round to non-negative integers;
3. adjust controlled values in a fixed order so that the relations hold: sent packets; packet lengths and sent bytes;
   inter-arrival times and duration (≤ 120 s); header length, flag counts, initial window. At each step keep the
   same-unit relations with the features that did not change (mean ≤ max, part ≤ whole);
4. do steps 1-3 ten times in a row (fixing one relation can break another; there is no early stop);
5. recompute the derived features `D` from their formulas; leave every other feature unchanged.

If the relations still fail after the ten passes, C2 rejects this t and the search goes on to the next one.
The variants without correction (M1N-M3N) still do steps 1, 2 and 5 once; only step 3 is left out.

## Step 3: TRIAD

```
C1(z)    = f(z) < 0.5
C2(z, x) = fixed features unchanged
           and value format ok (integers >= 0, sent bytes > 0)
           and derived features == their formulas
           and all relations R1-R30 hold (time, size, count, TCP, upper bounds, duration lower bound, same-unit)
           and controlled features within the attack's observed [min, max]
C3(z, x) = all indicator rules of the attack group hold, comparing z with the original x
```

Indicator rules F1-F6 (necessary conditions only; small tolerance `1e-6 * max(1, |value|)`):

| Rule | Condition |
|---|---|
| F1 | `Fwd Act Data Pkts(z) >= 1` |
| F2 | `Total Length of Fwd Packet(z) >= that of x` |
| F3 | `Flow Duration(z) >= that of x` |
| F4 | `Fwd Packets/s(z) <= that of x` |
| F5 | `Fwd Packets/s(z) >= min over the fold's training records of type a` (all clients, not only the insider) |
| F6 | `Flow Duration(z) <= that of x` |

Groups: brute force F1, F2, F6; slow DoS F1, F3, F4; volumetric DoS F1, F5; bot F1, F2.

## Step 4: count and average

```
per cell (model, fold, insider) and attack type:
    T = targets, P = {z passing C1}, E = {z in P passing C2}, V = {z in E passing C3}
    AS = |E| / |T|,  RES = |V| / |E|,  joint = |V| / |T|,  CVR = |P \ E| / |P|   (CVR on the search without correction)

per fold:  mean over insiders (for RES, skip cells with E = 0)
report:    mean ± sample SD over folds; "Total" adds counts over attack types before dividing
```

## Details that change the numbers

- **Split by connection**, not by record. Records of one connection are near copies; splitting them across train
  and test inflates detection.
- **Use only training data** for scalers, value ranges, F5's minimum and model selection.
- **Same scaling for distances as for the model** (here `log1p`, then standardisation per fold), on the 12 controlled
  features only.
- **Search order matters.** t increases from 0; the first point that passes is kept, so a later, larger change is
  never preferred.
- **Missing target points count as failures.** M2 without anchors (`applicable` = False in the output), a target for
  which an F variant finds no candidate that follows the indicator rules (its target point is then the target itself, so the search
  cannot move it; counted in `goal_fallback_n`), or an insider with no training records of the attack (`in_scope` =
  False, so no value range) all give zero successes, and the targets stay in the denominator of AS.
- **Targets are shared.** In this run every insider attacks all detected records of the fold's test set.
- With correction on, P = E by construction (the search only stops where C2 holds). That is why CVR uses the no-correction
  variants.
