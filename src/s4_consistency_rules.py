"""Stage s4_consistency_rules: the judges (relation rules, coherence calibration, RF), built per fold from that fold's training
and validation data only, and checked before any attack runs."""
import json

import numpy as np
import pandas as pd
import torch

from src.lib.coherence import ALPHA, ConformalCoherence
from src.lib.common import CKPT, PROCESSED, RESULTS, Checker, write_json
from src.lib.data import CONDITIONS, FOLDS, KS, MAIN8, SENDER12, cond_name, load_features, load_meta, load_partition, load_scaler
from src.lib.partition import TEST, TRAIN, VAL
from src.lib.flow_rules import DERIVED, TCP, UDP, FlowRules, filter_invariants, inv_holds, local_range, mine_invariants

STAGE = "s4_consistency_rules"
OUT = RESULTS / STAGE
N_JOBS = 24
RS = 0
MEAN_PASS, BENIGN_REJ = 0.94, 0.95
D13_MUT = {"R20": ("Flow IAT Max", "Flow IAT Mean", -1), "R21": ("Flow IAT Min", "Flow IAT Mean", 1),
           "R22": ("Fwd IAT Std", "Fwd IAT Max", 1), "R23": ("Fwd Packet Length Std", "Fwd Packet Length Max", 1),
           "R24": ("Packet Length Std", "Packet Length Max", 1), "R25": ("Packet Length Min", "Packet Length Mean", 1),
           "R26": ("Subflow Fwd Packets", "Total Fwd Packet", 1), "R27": ("Subflow Fwd Bytes", "Total Length of Fwd Packet", 1),
           "R28": ("Fwd Packet/Bulk Avg", "Total Fwd Packet", 1), "R29": ("Fwd Bytes/Bulk Avg", "Total Length of Fwd Packet", 1),
           "R30": ("Fwd Seg Size Min", "Fwd Header Length", 4)}


# ---------- C2 consistency rules: validity, mutation and range tests ----------
def fixed_rule_table(R, X, lab, proto, rs, k):
    chk = R.relation_checks(X, proto)
    chk["FORMAT int>=0 (12)"] = ((np.abs(X[:, R.A] - np.round(X[:, R.A])) < 1e-6) & (X[:, R.A] >= 0)).all(axis=1)
    chk["C3 bytes>0"] = X[:, R.ix["Total Length of Fwd Packet"]] > 0
    chk["DERIVED 14"] = R.derived_ok(X)
    inv_keys = [c for c in chk if c.startswith("I")]
    inv_all = np.all([chk.pop(c) for c in inv_keys], axis=0) if inv_keys else np.ones(len(X), bool)
    groups = {}
    for part, pn in ((VAL, "val"), (TEST, "test")):
        groups[f"{pn}_benign_TCP"] = (rs == part) & (lab == "BENIGN") & (proto == TCP)
        groups[f"{pn}_benign_UDP"] = (rs == part) & (lab == "BENIGN") & (proto == UDP)
        groups[f"{pn}_main8"] = (rs == part) & np.isin(lab, MAIN8)
    tab = pd.DataFrame({g: {r: 100 * v[m].mean() for r, v in chk.items()} for g, m in groups.items()})
    tab.loc["DATA RELATIONS (TCP)"] = {g: 100 * inv_all[m].mean() if g.endswith("TCP") or g.endswith("main8") else np.nan
                                       for g, m in groups.items()}
    tab.loc["n_rows"] = {g: int(m.sum()) for g, m in groups.items()}
    tab.to_csv(OUT / f"f{k}_rule_validity.csv")
    fixed = [r for r in tab.index if r not in ("DATA RELATIONS (TCP)", "n_rows")]
    bad = []
    for r in fixed:
        for g in tab.columns:
            if r == "C3 bytes>0" and "benign" in g:
                continue
            if tab.loc[r, g] < 100:
                bad.append(f"{r}@{g}={tab.loc[r, g]:.4f}")
    return tab, bad


def mutation_test(R, X, lab, rs, rng):
    ix, g = R.ix, (lambda Y, n: Y[:, R.ix[n]])
    tr = (rs == TRAIN) & np.isin(lab, MAIN8)
    lohi = {a: local_range(X[tr & (lab == a)][:, R.A]) for a in MAIN8}
    ok0 = (tr & R.relations_ok(X, TCP) & R.format_ok(X) & R.derived_ok(X) & (g(X, "Total Fwd Packet") >= 3)
           & (g(X, "Fwd IAT Total") > 0) & (g(X, "Fwd IAT Min") < g(X, "Fwd IAT Max")))
    idx = rng.choice(np.flatnonzero(ok0), 500, replace=False)
    T, L = X[idx], lab[idx]
    LO, HI = np.vstack([lohi[a][0] for a in L]), np.vstack([lohi[a][1] for a in L])
    checkers = {a: R.tb_checker(*lohi[a]) for a in MAIN8 if (L == a).any()}

    def judge(Y):
        c2, c3, c4, rg = R.ruler(Y, T, LO, HI, TCP)
        return c2 & c3 & c4 & rg

    def tb_judge(Y):
        out = np.zeros(len(Y), bool)
        for a, chk in checkers.items():
            m = L == a
            out[m] = chk.check_constraints(T[m], Y[m]).astype(bool)
        return out

    def mut(name):
        Y = T.copy()
        N = g(Y, "Total Fwd Packet")
        if name == "C2 frozen":   Y[:, ix["Total Bwd packets"]] += 1
        elif name == "C3 bytes>0":
            for n in ["Total Length of Fwd Packet", "Fwd Packet Length Max", "Fwd Packet Length Min"]: Y[:, ix[n]] = 0
        elif name == "TYPE int":  Y[:, ix["Flow Duration"]] += 0.5
        elif name == "TYPE >=0":  Y[:, ix["Fwd PSH Flags"]] = -1
        elif name == "DER":       Y[:, ix["Flow Bytes/s"]] *= 1.01; return Y
        elif name == "RANGE":     Y[:, ix["Flow Duration"]] = HI[:, SENDER12.index("Flow Duration")] + 1
        elif name == "R1":        Y[:, ix["Flow Duration"]] = g(Y, "Fwd IAT Total") - 1
        elif name == "R2":        Y[:, ix["Fwd IAT Min"]] = g(Y, "Fwd IAT Max") + 1
        elif name == "R3":        Y[:, ix["Fwd IAT Max"]] = g(Y, "Fwd IAT Total") + 1
        elif name == "R4":        Y[:, ix["Fwd IAT Total"]] = (N - 1) * g(Y, "Fwd IAT Min") - 2
        elif name == "R5":        Y[:, ix["Fwd IAT Total"]] = (N - 1) * g(Y, "Fwd IAT Max") + 2
        elif name == "R6":
            Y[:, ix["Total Fwd Packet"]] = 1; Y[:, ix["Fwd Header Length"]] = 20
            Y[:, ix["Fwd PSH Flags"]] = np.minimum(g(Y, "Fwd PSH Flags"), 1)
            Y[:, ix["Fwd Act Data Pkts"]] = np.minimum(g(Y, "Fwd Act Data Pkts"), 1)
        elif name == "R7":        Y[:, ix["Fwd Packet Length Min"]] = g(Y, "Fwd Packet Length Max") + 1
        elif name == "R8":        Y[:, ix["Total Length of Fwd Packet"]] = N * g(Y, "Fwd Packet Length Max") + 1
        elif name == "R9":        Y[:, ix["Fwd Packet Length Min"]] = np.floor(g(Y, "Total Length of Fwd Packet") / N) + 1
        elif name == "R10":       Y[:, ix["Fwd Packet Length Max"]] = g(Y, "Total Length of Fwd Packet") + 1
        elif name == "R11":
            Y[:, ix["Total Fwd Packet"]] = 1; Y[:, ix["Fwd Header Length"]] = 20
            for n in ["Fwd IAT Total", "Fwd IAT Max", "Fwd IAT Min"]: Y[:, ix[n]] = 0
            Y[:, ix["Fwd PSH Flags"]] = 0; Y[:, ix["Fwd Act Data Pkts"]] = 1
            Y[:, ix["Fwd Packet Length Min"]] = 0; Y[:, ix["Fwd Packet Length Max"]] = g(Y, "Total Length of Fwd Packet")
        elif name == "R12":       Y[:, ix["Fwd PSH Flags"]] = N + 1
        elif name == "R13":       Y[:, ix["Fwd Act Data Pkts"]] = N + 1
        elif name == "R14":       Y[:, ix["Fwd Header Length"]] = 20 * N - 4
        elif name == "R15":       Y[:, ix["Fwd Header Length"]] = 60 * N + 4
        elif name == "R16":       Y[:, ix["FWD Init Win Bytes"]] = 65536
        elif name == "R17":       Y[:, ix["Fwd Header Length"]] = np.clip(g(Y, "Fwd Header Length") + 2, 20 * N, 60 * N - 2)
        elif name == "R18":       Y[:, ix["Flow Duration"]] = 120e6 + 1
        elif name == "R19":       Y[:, ix["Fwd Packet Length Max"]] = 65536
        elif name == "DUR_FLOOR": Y[:, ix["Flow Duration"]] = Y[:, R.TF].max(axis=1) - 1
        elif name in D13_MUT:
            a, b, d = D13_MUT[name]
            Y[:, ix[a]] = g(Y, b) + d * np.maximum(1, np.ceil(1e-3 * np.abs(g(Y, b))))
        return R.recompute_B(Y)

    names = (["C2 frozen", "C3 bytes>0", "TYPE int", "TYPE >=0", "DER", "RANGE"] + [f"R{i}" for i in range(1, 20)]
             + ["DUR_FLOOR"] + list(D13_MUT))
    rows = [{"mutation": "none (original)", "n": len(T), "ruler_flagged": int((~judge(T)).sum()),
             "tb_flagged": int((~tb_judge(T)).sum()), "rule_flagged": np.nan}]
    for nm in names:
        Y = mut(nm)
        chk = R.relation_checks(Y, TCP)
        rows.append({"mutation": nm, "n": len(Y), "ruler_flagged": int((~judge(Y)).sum()),
                     "tb_flagged": int((~tb_judge(Y)).sum()),
                     "rule_flagged": int((~chk[nm]).sum()) if nm in chk else np.nan})
    return pd.DataFrame(rows)


def udp_mutation_test(R, X, lab, proto, rs, rng):
    ix = R.ix
    pool = np.flatnonzero((rs == TRAIN) & (lab == "BENIGN") & (proto == UDP) & R.relations_ok(X, UDP))
    T = X[rng.choice(pool, 500, replace=False)]
    rows = [{"mutation": "UDP none (original)", "n": len(T), "ruler_flagged": int((~R.relations_ok(T, UDP)).sum())}]
    for nm, col, f in [("U1", "Fwd Header Length", lambda Y: Y[:, ix["Fwd Header Length"]] + 4),
                       ("U2", "Fwd PSH Flags", lambda Y: np.ones(len(Y))),
                       ("U3", "FWD Init Win Bytes", lambda Y: np.full(len(Y), 1024.0))]:
        Y = T.copy()
        Y[:, ix[col]] = f(Y)
        rows.append({"mutation": nm, "n": len(Y), "ruler_flagged": int((~R.relations_ok(Y, UDP)).sum())})
    return pd.DataFrame(rows)


def range_check(Xa, lab, meta, ck):
    rs = meta["split_f0"].to_numpy()
    n, bad = 0, 0
    for cond in CONDITIONS:
        for K in KS:
            if not (PROCESSED / "partitions" / f"f0_{cond_name(cond)}_K{K}.npy").exists():
                continue
            client = load_partition(0, cond, K)
            for c in range(K):
                for a in MAIN8:
                    m = (rs == TRAIN) & (client == c) & (lab == a)
                    if m.sum() == 0:
                        continue
                    try:
                        local_range(Xa[m])
                    except AssertionError:
                        bad += 1
                    n += 1
    ck.eq("f0 A2PM IntervalPattern range == direct min/max (all insiders x attacks)", 0, bad)
    ck.note("f0 range checks", n)


# ---------- coherence calibration and random forest (extra judges) ----------
def coherence_table(Z, lab, proto, valid, rs, k, device, sidx):
    rows, cal = [], {}
    for space in ("76", "12"):
        for a in MAIN8:
            sel = lambda part: (rs == part) & (lab == a) & valid
            ZZ = Z if space == "76" else Z[:, sidx]
            coh = ConformalCoherence(ZZ[sel(TRAIN)], ZZ[sel(VAL)], device)
            cal[f"{space}_{a}"] = coh.cal
            te_att = coh.is_attack_like(ZZ[sel(TEST)])
            ben_tcp = (rs == TEST) & (lab == "BENIGN") & (proto == TCP)
            ben_all = (rs == TEST) & (lab == "BENIGN")
            s_all = coh.scores(ZZ[ben_all])
            p_all = coh.pvalues(s=s_all)
            is_tcp = proto[ben_all] == TCP
            rows.append({"fold": k, "space": space, "attack": a, "n_ref": int(sel(TRAIN).sum()), "n_cal": int(sel(VAL).sum()),
                         "n_test_attack": int(sel(TEST).sum()), "test_attack_pass": float(te_att.mean()),
                         "n_test_benign_tcp": int(ben_tcp.sum()), "benign_tcp_rejected": float((p_all[is_tcp] < ALPHA).mean()),
                         "benign_all_rejected": float((p_all < ALPHA).mean())})
            print(f"  f{k} {space}-d {a}: test attack pass {rows[-1]['test_attack_pass']:.3f}, "
                  f"benign TCP rejected {rows[-1]['benign_tcp_rejected']:.3f}, all benign rejected {rows[-1]['benign_all_rejected']:.3f}",
                  flush=True)
    np.savez(CKPT / STAGE / f"coherence_calibration_f{k}.npz", **cal)
    return pd.DataFrame(rows)


def rf_judge(X, lab, rs, k):
    from joblib import dump
    from sklearn.ensemble import RandomForestClassifier
    y15 = np.where(pd.Series(lab).str.endswith(" - Attempted"), "BENIGN", lab)
    tr = rs == TRAIN
    rf = RandomForestClassifier(n_estimators=100, max_depth=20, class_weight="balanced", n_jobs=N_JOBS, random_state=k)
    rf.fit(X[tr], y15[tr])
    dump(rf, CKPT / STAGE / f"random_forest_f{k}.joblib", compress=3)
    te = rs == TEST
    pred = rf.predict(X[te])
    rec = {a: float((pred[y15[te] == a] == a).mean()) for a in MAIN8}
    rec["BENIGN"] = float((pred[y15[te] == "BENIGN"] == "BENIGN").mean())
    return rf.classes_.tolist(), rec


def run():
    torch.set_num_threads(N_JOBS)
    ck = Checker(STAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    (CKPT / STAGE).mkdir(parents=True, exist_ok=True)
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    df, feat = load_features()
    meta = load_meta()
    assert (meta["Flow ID"].to_numpy() == df["Flow ID"].to_numpy()).all()
    sidx = [feat.index(c) for c in SENDER12]
    X = df[feat].to_numpy(dtype="float64")
    del df
    lab, proto, valid = meta["Label"].to_numpy(), meta["Protocol"].to_numpy(), meta["valid"].to_numpy()
    rng = np.random.default_rng(RS)
    R0 = FlowRules(feat)
    range_check(X[:, R0.A], lab, meta, ck)

    coh_rows, rf_rows, inv_rows = [], [], []
    for k in range(FOLDS):
        print(f"===== fold {k} =====", flush=True)
        rs = meta[f"split_f{k}"].to_numpy()
        keep_rows = valid & (proto == TCP) & np.isin(lab, ["BENIGN"] + MAIN8)

        mined = mine_invariants(X[keep_rows & (rs == TRAIN)], feat, SENDER12 + DERIVED)
        kept, dropped = filter_invariants(mined, X[keep_rows & (rs == VAL)], R0.ix)
        te_ok = np.all([inv_holds(i, X[keep_rows & (rs == TEST)], R0.ix) for i in kept], axis=0)
        write_json(OUT / f"f{k}_invariants.json", {"fold": k, "kept": kept, "dropped": dropped})
        inv_rows.append({"fold": k, "mined": len(mined), "dropped_by_val": len(dropped), "kept": len(kept),
                         "test_real_pass": float(te_ok.mean())})
        print(f"f{k} invariants: mined {len(mined)}, dropped by val {len(dropped)}, kept {len(kept)}, "
              f"test real TCP pass {te_ok.mean():.6f}", flush=True)
        R = FlowRules(feat, kept)

        ok = valid & np.isin(proto, [TCP, UDP])
        tab, bad = fixed_rule_table(R, X[ok], lab[ok], proto[ok], rs[ok], k)
        print(f"f{k} rule validity (% of real flows):\n" + tab.round(4).to_string(), flush=True)
        ck.true(f"f{k} fixed rules hold on 100% of real val/test flows (benign TCP/UDP, main 8)", not bad, str(bad[:10]))

        mt = mutation_test(R, X, lab, rs, rng)
        mt.to_csv(OUT / f"f{k}_mutation.csv", index=False)
        print(f"f{k} mutation test:\n" + mt.to_string(index=False), flush=True)
        ck.true(f"f{k} originals never flagged (ruler and tabularbench)",
                mt.iloc[0]["ruler_flagged"] == 0 and mt.iloc[0]["tb_flagged"] == 0, str(mt.iloc[0].to_dict()))
        m1 = mt.iloc[1:]
        ck.true(f"f{k} every single-rule mutation flagged 100% (ruler and tabularbench agree)",
                bool((m1["ruler_flagged"] == m1["n"]).all() and (m1["tb_flagged"] == m1["n"]).all()),
                str(m1[(m1["ruler_flagged"] < m1["n"]) | (m1["tb_flagged"] < m1["n"])]["mutation"].tolist()))
        d13 = mt[mt["mutation"].isin(list(D13_MUT))]
        ck.true(f"f{k} R20-R30: each rule itself flags 100% of its mutation",
                bool(len(d13) == len(D13_MUT) and (d13["rule_flagged"] == d13["n"]).all()),
                str(d13[d13["rule_flagged"] < d13["n"]]["mutation"].tolist()))
        um = udp_mutation_test(R, X, lab, proto, rs, rng)
        print(um.to_string(index=False), flush=True)
        ck.true(f"f{k} UDP rules: originals 0 flagged, each mutation 100% flagged",
                um.iloc[0]["ruler_flagged"] == 0 and bool((um.iloc[1:]["ruler_flagged"] == um.iloc[1:]["n"]).all()))

        sc = load_scaler(k)
        assert sc["features"] == feat
        Z = ((np.log1p(X) - np.array(sc["mean"])) / np.array(sc["std"])).astype(np.float32)
        coh_rows.append(coherence_table(Z, lab, proto, valid, rs, k, device, sidx))
        del Z
        torch.cuda.empty_cache()

        # random forest judge
        classes, rec = rf_judge(X, lab, rs, k)
        rf_rows.append({"fold": k, **rec})
        print(f"f{k} RF ({len(classes)} classes) test recall: " + json.dumps({a: round(v, 4) for a, v in rec.items()}), flush=True)
        ck.eq(f"f{k} RF classes (13 attacks + BENIGN; Attempted merged into BENIGN)", 14, len(classes))
        ck.true(f"f{k} RF test recall >= 0.9 for all 8 main attacks", all(rec[a] >= 0.9 for a in MAIN8),
                {a: round(rec[a], 4) for a in MAIN8})

    inv = pd.DataFrame(inv_rows)
    inv.to_csv(OUT / "invariants_summary.csv", index=False)
    ck.note("data relations by fold", inv.to_dict("records"))
    coh = pd.concat(coh_rows)
    coh.to_csv(OUT / "coherence_validation.csv", index=False)
    rel = []
    for (space, a), g in coh.groupby(["space", "attack"]):
        ok = bool(g["test_attack_pass"].mean() >= MEAN_PASS and (g["benign_tcp_rejected"] >= BENIGN_REJ).all())
        rel.append({"space": space, "attack": a, "reliable": ok, "attack_pass_mean": g["test_attack_pass"].mean(),
                    "attack_pass_min": g["test_attack_pass"].min(),
                    "benign_tcp_rejected_min": g["benign_tcp_rejected"].min(),
                    "benign_all_rejected_min": g["benign_all_rejected"].min(), "folds": len(g)})
    rel = pd.DataFrame(rel)
    ck.eq("coherence table has 5 folds for every (space, attack)", [FOLDS], sorted(rel["folds"].unique().tolist()))
    rel.to_csv(OUT / "coherence_reliability.csv", index=False)
    print("coherence reliability:\n" + rel.round(4).to_string(index=False), flush=True)
    write_json(OUT / "coherence_reliable.json",
               {**{s: rel[(rel["space"] == s) & rel["reliable"]]["attack"].tolist() for s in ("76", "12")},
                "rule": f"5-fold mean test attack pass >= {MEAN_PASS} and benign TCP rejected >= {BENIGN_REJ} in every fold"})
    ck.note("coherence reliable attacks (76-d)", rel[(rel["space"] == "76") & rel["reliable"]]["attack"].tolist())
    ck.note("coherence NOT reliable attacks (76-d)", rel[(rel["space"] == "76") & ~rel["reliable"]]["attack"].tolist())
    pd.DataFrame(rf_rows).to_csv(OUT / "rf_recall.csv", index=False)
    return ck.finish()
