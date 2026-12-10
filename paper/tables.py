"""Tables 3-5 of the paper, plus the per-attack values for every target point that the paper leaves to this repository.

    python tables.py                 # reads the results (see paths.py), writes outputs/tables_iid.md and .csv
    python tables.py --out DIR       # write into DIR instead

Inputs (IID rows only):
    <results>/s8_fedevade_triad/summary_all.csv      search with correction, target points M1-M3 and M1F-M3F
    <results>/s9_without_correction/summary_all.csv  search without correction, M1N-M3N

Counts per run (one run = model x fold x insider; 5 folds x 5 insiders = 25 runs per model):
    T = caught         initially detected records
    P = passed         modified records that pass C1
    E = success        ... that also pass C2
    V = true_success   ... that also pass C3
    P minus E = inv_c4 (search without correction; there only the relation part of C2 can fail)

Rates, as in the paper (Section 5.1.3):
    AS    = E / T      Table 3 (RQ1)
    CVR   = (P - E)/P  Table 4 (RQ2), on M1N-M3N
    RES   = V / E      Table 5 (RQ3), "C3 passed"
    joint = V / T      Table 5 (RQ3), "C1-C3 passed"
    1. rate of each run; runs with a zero denominator are left out
    2. mean over the insiders of each fold
    3. mean and sample standard deviation over the folds; "n=k" when only k < 5 folds have a value (the paper's †)
    "Total (8 attacks)": the counts of the 8 attacks are added within each run before dividing.
Counts in parentheses are the mean over the 25 runs. Numbers are written as in the paper: one decimal; two decimals
when 0 < x < 0.095; one significant digit when that still rounds to 0.00.
"""
import argparse
import collections
import csv
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import OUTPUTS, RESULTS  # noqa: E402

KINDS = [("mlp", "MLP"), ("cnn", "1D-CNN")]
ATTACKS = ["Bot", "SSH-Patator", "DoS slowloris", "DoS Slowhttptest", "FTP-Patator", "DoS GoldenEye", "DoS Hulk",
           "DDoS"]
TOTAL = "Total (8 attacks)"
COUNTS = ("caught", "passed", "success", "true_success", "inv_c4")


def load(path):
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["env"] == "iid" and r["attack"] in ATTACKS]


def runs(rows, kind, method, attack):
    """{(fold, client): Counter of COUNTS}, one entry per run."""
    out = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["kind"] == kind and r["method"] == method and (attack == TOTAL or r["attack"] == attack):
            for c in COUNTS:
                out[(r["fold"], r["client"])][c] += int(r[c])
    assert len(out) == 25, (kind, method, attack, len(out))
    return out


def fold_means(rr, num, den):
    per_fold = collections.defaultdict(list)
    for (fold, _), c in rr.items():
        if c[den] > 0:
            per_fold[fold].append(100.0 * c[num] / c[den])
    return {f: st.mean(v) for f, v in sorted(per_fold.items())}


def num(x):
    if x == 0:
        return "0.0"
    if x < 0.095:
        two = "%.2f" % x
        return two if two != "0.00" else ("%.10f" % float("%.1g" % x)).rstrip("0")
    return "%.1f" % x


def count(x):
    if x == 0:
        return "0"
    if x < 0.05:                       # e.g. 1 record over 25 runs: 0.04, not "0.0"
        return "%.2f" % x
    return "{:,.0f}".format(x) if x >= 9.95 else "%.1f" % x


def mean_count(rr, c):
    return sum(x[c] for x in rr.values()) / len(rr)


def rate(rr, n, d, with_count=None):
    """{"mean", "sd", "nfold", "text"}; text as printed in the paper's tables."""
    fm = fold_means(rr, n, d)
    r = {"mean": None, "sd": None, "nfold": len(fm), "count": None}
    if with_count:
        r["count"] = count(mean_count(rr, with_count))
    if not fm:
        r["text"] = "—"
        return r
    v = list(fm.values())
    r["mean"], r["sd"] = st.mean(v), (st.stdev(v) if len(v) > 1 else None)
    t = num(r["mean"]) + (" (%s)" % r["count"] if r["count"] is not None else "")
    t += "" if r["sd"] is None else " ± " + num(r["sd"])
    r["text"] = t + ("" if len(v) == 5 else " †n=%d" % len(v))
    return r


def build(s8, rq2):
    """Every value of the paper's Tables 3-5 and of the supplementary per-attack table, as a list of dicts."""
    recs = []

    def add(table, kind, method, attack, metric, r, detected=None):
        recs.append({"table": table, "model": kind, "method": method, "attack": attack, "metric": metric,
                     "text": r["text"], "mean": "" if r["mean"] is None else "%.6f" % r["mean"],
                     "sd": "" if r["sd"] is None else "%.6f" % r["sd"], "nfold": r["nfold"],
                     "count": "" if r["count"] is None else r["count"], "detected": detected or ""})

    for kind, _ in KINDS:
        for a in ATTACKS + [TOTAL]:
            det = count(mean_count(runs(s8, kind, "M1", a), "caught"))
            for m in ("M1", "M2", "M3", "M1F", "M2F", "M3F"):
                rr = runs(s8, kind, m, a)
                d = count(mean_count(rr, "caught"))
                assert d == det, (kind, m, a)
                add("3" if m in ("M1", "M2", "M3") else "S", kind, m, a, "AS", rate(rr, "success", "caught", "success"), d)
                add("5", kind, m, a, "RES", rate(rr, "true_success", "success"), d)
                add("5", kind, m, a, "joint", rate(rr, "true_success", "caught", "true_success"), d)
            for m in ("M1N", "M2N", "M3N"):
                add("4", kind, m, a, "CVR", rate(runs(rq2, kind, m, a), "inv_c4", "passed", "passed"))
    return recs


def markdown(recs, s8):
    get = {(r["table"], r["model"], r["method"], r["attack"], r["metric"]): r for r in recs}

    def g(table, kind, m, a, metric):
        return get[(table, kind, m, a, metric)]

    L = ["# Tables 3-5 (IID) and per-attack values for every target point", "",
         "Written by `paper/tables.py`. Rates in %: five-fold mean ± sample SD of the per-fold insider mean; counts in",
         "parentheses are the mean over the 25 runs (5 folds x 5 insiders). †n=k: only k folds have a value (zero",
         "denominators left out). —: no run has a value.", ""]
    for kind, kname in KINDS:
        L += ["## Table 3 (RQ1), %s: AS = |E|/|T|" % kname, "",
              "| Attack | Detected | M1 | M2 | M3 |", "|---|---|---|---|---|"]
        for a in ATTACKS + [TOTAL]:
            c = [g("3", kind, m, a, "AS") for m in ("M1", "M2", "M3")]
            L.append("| %s | %s | %s |" % (a, c[0]["detected"], " | ".join(x["text"] for x in c)))
        L.append("")
    for kind, kname in KINDS:
        L += ["## Table 4 (RQ2), %s: CVR = |P \\ E|/|P|, search without correction" % kname, "",
              "Columns M1-M3 are the searches M1N-M3N; the count in parentheses is |P|.", "",
              "| Attack | M1 | M2 | M3 |", "|---|---|---|---|"]
        for a in ATTACKS + [TOTAL]:
            L.append("| %s | %s |" % (a, " | ".join(g("4", kind, m, a, "CVR")["text"] for m in ("M1N", "M2N", "M3N"))))
        L.append("")
    for kind, kname in KINDS:
        L += ["## Table 5 (RQ3), %s: C3 passed = RES = |V|/|E|; C1-C3 passed = |V|/|T|" % kname, "",
              "| Target | Attack | Without condition: C3 passed | C1-C3 passed | With condition: C3 passed | C1-C3 passed |",
              "|---|---|---|---|---|---|"]
        for t, attacks in (("M1", ATTACKS + [TOTAL]), ("M2", [TOTAL]), ("M3", [TOTAL])):
            for a in attacks:
                L.append("| %s | %s | %s |" % (t, a, " | ".join(
                    g("5", kind, m, a, metric)["text"] for m in (t, t + "F") for metric in ("RES", "joint"))))
        L.append("")
    L += ["## Per-attack values for every target point", "",
          "Table 5 shows M2 and M3 only as totals; this section gives every attack for all six target points.", ""]
    for kind, kname in KINDS:
        for m in ("M1", "M2", "M3", "M1F", "M2F", "M3F"):
            L += ["### %s, %s" % (kname, m), "",
                  "| Attack | Detected | AS = \\|E\\|/\\|T\\| (\\|E\\|) | RES = \\|V\\|/\\|E\\| | C1-C3 = \\|V\\|/\\|T\\| (\\|V\\|) |",
                  "|---|---|---|---|---|"]
            for a in ATTACKS + [TOTAL]:
                tab = "3" if m in ("M1", "M2", "M3") else "S"
                s = g(tab, kind, m, a, "AS")
                L.append("| %s | %s | %s | %s | %s |" % (a, s["detected"], s["text"], g("5", kind, m, a, "RES")["text"],
                                                         g("5", kind, m, a, "joint")["text"]))
            L.append("")
    L += ["## C1-C3 passed per fold, M1 → M1F", "",
          "Five fold values of |V|/|T| (%), fold 0 to 4. Table 5 sets a cell in bold when the value with the indicator",
          "condition is above 10 % in every fold.", ""]
    for kind, kname in KINDS:
        L += ["### %s" % kname, ""]
        for a in ATTACKS:
            fv = [" ".join("%.1f" % x for x in fold_means(runs(s8, kind, m, a), "true_success", "caught").values())
                  for m in ("M1", "M1F")]
            L.append("- %s: %s → %s" % (a, fv[0], fv[1]))
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=str(RESULTS), help="folder with s8_fedevade_triad/ and s9_without_correction/ (default: see paths.py)")
    ap.add_argument("--out", default=str(OUTPUTS))
    a = ap.parse_args()
    s8 = load(os.path.join(a.results, "s8_fedevade_triad", "summary_all.csv"))
    rq2 = load(os.path.join(a.results, "s9_without_correction", "summary_all.csv"))
    recs = build(s8, rq2)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "tables_iid.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown(recs, s8) + "\n")
    with open(os.path.join(a.out, "tables_iid.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(recs[0]))
        w.writeheader()
        w.writerows(recs)
    print("written:", os.path.join(a.out, "tables_iid.md"), "and tables_iid.csv")


if __name__ == "__main__":
    main()
