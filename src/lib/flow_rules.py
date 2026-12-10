"""Feature-relation rules (C2): is the record a valid flow?"""
import numpy as np

from src.lib.data import SENDER12

B11 = ["Fwd Packet Length Mean", "Fwd Segment Size Avg", "Average Packet Size", "Packet Length Mean",
       "Flow Bytes/s", "Flow Packets/s", "Fwd Packets/s", "Down/Up Ratio", "Fwd IAT Mean",
       "PSH Flag Count", "URG Flag Count"]
DER3 = ["Bwd Packets/s", "Flow IAT Mean", "Packet Length Max"]
DERIVED = B11 + DER3
TIME_FLOOR = ["Bwd IAT Total", "Bwd IAT Max", "Bwd IAT Min", "Bwd IAT Mean", "Bwd IAT Std", "Flow IAT Max", "Flow IAT Min",
              "Flow IAT Std", "Idle Mean", "Idle Std", "Idle Max", "Idle Min", "Active Mean", "Active Std", "Active Max",
              "Active Min"]
DUR_MAX = 120e6            # μs
PKT_MAX = 65535
TCP, UDP = 6, 17


def sf(a, b):
    return np.divide(a, b, out=np.zeros_like(a, dtype=float), where=b != 0)


class FlowRules:

    def __init__(self, feat, invariants=(), d13=True):
        self.feat = list(feat)
        self.d13 = d13
        self.ix = {n: i for i, n in enumerate(self.feat)}
        self.A = np.array([self.ix[n] for n in SENDER12])
        self.B = np.array([self.ix[n] for n in DERIVED])
        self.TF = np.array([self.ix[n] for n in TIME_FLOOR])
        self.invariants = list(invariants)
        self.FROZEN = np.array([i for i in range(len(self.feat)) if i not in set(self.A) | set(self.B)])

    def g(self, X, n):
        return X[:, self.ix[n]]

    def recompute_B(self, X):
        ix = self.ix
        X = X.copy()
        Nf, Nb = X[:, ix["Total Fwd Packet"]], X[:, ix["Total Bwd packets"]]
        Lf, Lb = X[:, ix["Total Length of Fwd Packet"]], X[:, ix["Total Length of Bwd Packet"]]
        dur = X[:, ix["Flow Duration"]] / 1e6
        X[:, ix["Fwd Packet Length Mean"]] = sf(Lf, Nf)
        X[:, ix["Fwd Segment Size Avg"]] = sf(Lf, Nf)
        X[:, ix["Average Packet Size"]] = sf(Lf + Lb, Nf + Nb)
        X[:, ix["Packet Length Mean"]] = sf(Lf + Lb, Nf + Nb)
        X[:, ix["Flow Bytes/s"]] = sf(Lf + Lb, dur)
        X[:, ix["Flow Packets/s"]] = sf(Nf + Nb, dur)
        X[:, ix["Fwd Packets/s"]] = sf(Nf, dur)
        X[:, ix["Down/Up Ratio"]] = sf(Nb, Nf)
        X[:, ix["Fwd IAT Mean"]] = sf(X[:, ix["Fwd IAT Total"]], Nf - 1)
        X[:, ix["PSH Flag Count"]] = X[:, ix["Fwd PSH Flags"]] + X[:, ix["Bwd PSH Flags"]]
        X[:, ix["URG Flag Count"]] = X[:, ix["Fwd URG Flags"]] + X[:, ix["Bwd URG Flags"]]
        X[:, ix["Bwd Packets/s"]] = sf(Nb, dur)
        X[:, ix["Flow IAT Mean"]] = sf(X[:, ix["Flow Duration"]], Nf + Nb - 1)
        X[:, ix["Packet Length Max"]] = np.maximum(X[:, ix["Fwd Packet Length Max"]], X[:, ix["Bwd Packet Length Max"]])
        return X

    def fix_relations(self, X):
        c = lambda n: self.ix[n]
        g = lambda n: X[:, c(n)]
        N = np.maximum(X[:, c("Total Fwd Packet")], 1)
        if self.d13:
            N = np.maximum(N, np.ceil(np.maximum(g("Subflow Fwd Packets"), g("Fwd Packet/Bulk Avg"))))
        X[:, c("Total Fwd Packet")] = N
        mn, mx = X[:, c("Fwd Packet Length Min")], X[:, c("Fwd Packet Length Max")]
        need24 = np.where(g("Bwd Packet Length Max") < g("Packet Length Std"), g("Packet Length Std"), 0)
        if self.d13:
            mx = np.maximum(mx, np.ceil(np.maximum(g("Fwd Packet Length Std"), need24)))
        mx = np.minimum(mx, PKT_MAX)                                                  # R19
        mn = np.minimum(mn, mx)
        Nb, Lb = g("Total Bwd packets"), g("Total Length of Bwd Packet")
        Lfloor = np.ceil(np.maximum.reduce([g("Subflow Fwd Bytes"), g("Fwd Bytes/Bulk Avg"),
                                            g("Packet Length Min") * (N + Nb) - Lb, np.zeros(len(X))])) * self.d13
        mx = np.where(N > 1, np.maximum(mx, np.ceil((Lfloor - mn) / np.maximum(N - 1, 1))), np.maximum(mx, Lfloor))
        mx = np.minimum(mx, PKT_MAX)
        b1, b2 = mx + (N - 1) * mn, mn + (N - 1) * mx
        L = np.clip(np.maximum(X[:, c("Total Length of Fwd Packet")], Lfloor), np.minimum(b1, b2), np.maximum(b1, b2))
        one = N == 1
        mn, mx = np.where(one, L, mn), np.where(one, L, mx)
        X[:, c("Fwd Packet Length Min")], X[:, c("Fwd Packet Length Max")] = mn, mx
        X[:, c("Total Length of Fwd Packet")] = L
        imn, imx = X[:, c("Fwd IAT Min")], X[:, c("Fwd IAT Max")]
        if self.d13:
            imx = np.maximum(imx, np.ceil(g("Fwd IAT Std")))                          # R22
        imn = np.minimum(imn, imx)
        k = np.maximum(N - 2, 0)
        b1, b2 = imx + k * imn, imn + k * imx
        tot = np.clip(X[:, c("Fwd IAT Total")], np.minimum(b1, b2), np.maximum(b1, b2))
        two = N == 2
        imn, imx = np.where(two, tot, imn), np.where(two, tot, imx)
        imn, imx, tot = (np.where(one, 0, v) for v in (imn, imx, tot))
        X[:, c("Fwd IAT Min")], X[:, c("Fwd IAT Max")], X[:, c("Fwd IAT Total")] = imn, imx, tot
        X[:, c("Flow Duration")] = np.maximum(X[:, c("Flow Duration")], tot)
        X[:, c("Flow Duration")] = np.maximum(X[:, c("Flow Duration")], X[:, self.TF].max(axis=1))
        n1 = N + Nb - 1
        if self.d13:
            X[:, c("Flow Duration")] = np.maximum(X[:, c("Flow Duration")], np.ceil(n1 * g("Flow IAT Min")))   # R21
            X[:, c("Flow Duration")] = np.where(n1 > 0, np.minimum(X[:, c("Flow Duration")],
                                                                   np.floor(n1 * g("Flow IAT Max"))),
                                                X[:, c("Flow Duration")])                            # R20
        X[:, c("Flow Duration")] = np.minimum(X[:, c("Flow Duration")], DUR_MAX)                     # R18
        lo_h = np.maximum(20 * N, g("Fwd Seg Size Min")) if self.d13 else 20 * N                    # R30
        X[:, c("Fwd Header Length")] = np.clip(4 * np.ceil(np.clip(X[:, c("Fwd Header Length")], lo_h, 60 * N) / 4),
                                               lo_h, 60 * N)                                         # R14·R15·R17
        for n in ["Fwd PSH Flags", "Fwd Act Data Pkts"]:
            X[:, c(n)] = np.minimum(X[:, c(n)], N)
        X[:, c("FWD Init Win Bytes")] = np.minimum(X[:, c("FWD Init Win Bytes")], 65535)
        return X

    def project(self, X, lo, hi, repair=True):
        A = self.A
        X = X.copy()
        if not repair:
            X[:, A] = np.clip(X[:, A], lo, hi)
            X[:, A] = np.round(np.clip(X[:, A], 0, None))
            return self.recompute_B(X)
        for _ in range(10):
            X[:, A] = np.clip(X[:, A], lo, hi)
            X[:, A] = np.round(np.clip(X[:, A], 0, None))
            X = self.fix_relations(X)
        return self.recompute_B(X)

    def relation_checks(self, X, proto=TCP):
        g = lambda n: self.g(X, n)
        proto = np.broadcast_to(np.asarray(proto), (len(X),))
        tcp, udp = proto == TCP, proto == UDP
        N, L = g("Total Fwd Packet"), g("Total Length of Fwd Packet")
        mn, mx = g("Fwd Packet Length Min"), g("Fwd Packet Length Max")
        imn, imx, tot = g("Fwd IAT Min"), g("Fwd IAT Max"), g("Fwd IAT Total")
        hdr, win, psh = g("Fwd Header Length"), g("FWD Init Win Bytes"), g("Fwd PSH Flags")
        e = 1e-6
        out = {"R1": tot <= g("Flow Duration") + e, "R2": imn <= imx + e, "R3": imx <= tot + e,
               "R4": tot >= (N - 1) * imn - 1, "R5": tot <= (N - 1) * imx + 1,
               "R6": (N != 1) | ((tot == 0) & (imx == 0) & (imn == 0)),
               "R7": mn <= mx + e, "R8": L <= N * mx + e, "R9": L >= N * mn - e, "R10": mx <= L + e,
               "R11": (N != 1) | ((mn == mx) & (mx == L)),
               "R12": psh <= N, "R13": g("Fwd Act Data Pkts") <= N,
               "R14": ~tcp | (hdr >= 20 * N), "R15": ~tcp | (hdr <= 60 * N), "R16": ~tcp | (win <= 65535),
               "R17": ~tcp | (np.abs(np.mod(hdr, 4)) < 1e-9),
               "R18": g("Flow Duration") <= DUR_MAX + e, "R19": mx <= PKT_MAX + e,
               "U1": ~udp | (np.abs(hdr - 8 * N) < 1e-9), "U2": ~udp | (psh == 0), "U3": ~udp | (win == 0),
               "DUR_FLOOR": g("Flow Duration") >= X[:, self.TF].max(axis=1) - e}
        le = lambda a, b: ~tcp | (a <= b + 1e-6 + 1e-6 * np.abs(b))
        out.update({} if not self.d13 else {"R20": le(g("Flow IAT Mean"), g("Flow IAT Max")), "R21": le(g("Flow IAT Min"), g("Flow IAT Mean")),
                    "R22": le(g("Fwd IAT Std"), imx), "R23": le(g("Fwd Packet Length Std"), mx),
                    "R24": le(g("Packet Length Std"), g("Packet Length Max")),
                    "R25": le(g("Packet Length Min"), g("Packet Length Mean")),
                    "R26": le(g("Subflow Fwd Packets"), N), "R27": le(g("Subflow Fwd Bytes"), L),
                    "R28": le(g("Fwd Packet/Bulk Avg"), N), "R29": le(g("Fwd Bytes/Bulk Avg"), L),
                    "R30": le(g("Fwd Seg Size Min"), hdr)})
        for k, inv in enumerate(self.invariants):
            out[f"I{k}"] = ~tcp | inv_holds(inv, X, self.ix)
        return out

    def relations_ok(self, X, proto=TCP):
        return np.all(list(self.relation_checks(X, proto).values()), axis=0)

    def format_ok(self, X):
        A = self.A
        return ((np.abs(X[:, A] - np.round(X[:, A])) < 1e-6).all(axis=1) & (X >= -1e-9).all(axis=1)
                & (X[:, self.ix["Total Length of Fwd Packet"]] > 0))

    def derived_ok(self, X):
        return np.isclose(X[:, self.B], self.recompute_B(X)[:, self.B], rtol=1e-6, atol=1e-6).all(axis=1)

    def ruler(self, XP, T, lo, hi, proto=TCP):
        tol = lambda ref: 1e-6 * np.maximum(1, np.abs(ref))
        c2 = (np.abs(XP[:, self.FROZEN] - T[:, self.FROZEN]) <= tol(T[:, self.FROZEN])).all(axis=1)
        c3 = self.format_ok(XP)
        c4 = self.derived_ok(XP) & self.relations_ok(XP, proto)
        rng = ((XP[:, self.A] >= lo - 1e-9) & (XP[:, self.A] <= hi + 1e-9)).all(axis=1)
        return c2, c3, c4, rng

    def tb_constraints(self, lo, hi):
        from tabularbench.constraints.constraints import Constraints
        from tabularbench.constraints.relation_constraint import (Constant, EqualConstraint, Feature, LessConstraint,
                                                                  LessEqualConstraint, OrConstraint, SafeDivision)
        F = lambda n: Feature(n)
        C = Constant
        e = 1e-6
        N, L = F("Total Fwd Packet"), F("Total Length of Fwd Packet")
        mn, mx = F("Fwd Packet Length Min"), F("Fwd Packet Length Max")
        imn, imx, tot = F("Fwd IAT Min"), F("Fwd IAT Max"), F("Fwd IAT Total")
        zero_if_one = OrConstraint([LessEqualConstraint(C(2), N),
                                    EqualConstraint(tot, C(0)) & EqualConstraint(imx, C(0)) & EqualConstraint(imn, C(0))])
        eq_if_one = OrConstraint([LessEqualConstraint(C(2), N), EqualConstraint(mn, mx) & EqualConstraint(mx, L)])
        rel = [LessConstraint(C(0), L),                                                    # code flag c3 (value format)
               LessEqualConstraint(tot, F("Flow Duration") + C(e)), LessEqualConstraint(imn, imx + C(e)),
               LessEqualConstraint(imx, tot + C(e)), LessEqualConstraint((N - C(1)) * imn - C(1), tot),
               LessEqualConstraint(tot, (N - C(1)) * imx + C(1)), zero_if_one,
               LessEqualConstraint(mn, mx + C(e)), LessEqualConstraint(L, N * mx + C(e)),
               LessEqualConstraint(N * mn - C(e), L), LessEqualConstraint(mx, L + C(e)), eq_if_one,
               LessEqualConstraint(F("Fwd PSH Flags"), N), LessEqualConstraint(F("Fwd Act Data Pkts"), N),
               LessEqualConstraint(C(20) * N, F("Fwd Header Length")), LessEqualConstraint(F("Fwd Header Length"), C(60) * N),
               LessEqualConstraint(F("FWD Init Win Bytes"), C(65535)),
               EqualConstraint(F("Fwd Header Length") % C(4), C(0)),                       # R17
               LessEqualConstraint(F("Flow Duration"), C(DUR_MAX + e)),                    # R18
               LessEqualConstraint(mx, C(PKT_MAX + e))]                                    # R19
        rel += [LessEqualConstraint(F(n), F("Flow Duration") + C(e)) for n in TIME_FLOOR]
        r_le = lambda a, b: LessEqualConstraint(F(a), F(b) + C(1e-6) + C(1e-6) * F(b))
        rel += [] if not self.d13 else [r_le("Flow IAT Mean", "Flow IAT Max"), r_le("Flow IAT Min", "Flow IAT Mean"),
                r_le("Fwd IAT Std", "Fwd IAT Max"), r_le("Fwd Packet Length Std", "Fwd Packet Length Max"),
                r_le("Packet Length Std", "Packet Length Max"), r_le("Packet Length Min", "Packet Length Mean"),
                r_le("Subflow Fwd Packets", "Total Fwd Packet"), r_le("Subflow Fwd Bytes", "Total Length of Fwd Packet"),
                r_le("Fwd Packet/Bulk Avg", "Total Fwd Packet"), r_le("Fwd Bytes/Bulk Avg", "Total Length of Fwd Packet"),
                r_le("Fwd Seg Size Min", "Fwd Header Length")]
        for inv in self.invariants:
            rel.append(inv_tb(inv, F, C, OrConstraint, LessConstraint, LessEqualConstraint, EqualConstraint))
        n_nonderived = len(rel)
        Nb, Lb = F("Total Bwd packets"), F("Total Length of Bwd Packet")
        dur = F("Flow Duration") / C(1e6)
        rhs = {"Fwd Packet Length Mean": SafeDivision(L, N, C(0)), "Fwd Segment Size Avg": SafeDivision(L, N, C(0)),
               "Average Packet Size": SafeDivision(L + Lb, N + Nb, C(0)), "Packet Length Mean": SafeDivision(L + Lb, N + Nb, C(0)),
               "Flow Bytes/s": SafeDivision(L + Lb, dur, C(0)), "Flow Packets/s": SafeDivision(N + Nb, dur, C(0)),
               "Fwd Packets/s": SafeDivision(N, dur, C(0)), "Down/Up Ratio": SafeDivision(Nb, N, C(0)),
               "Fwd IAT Mean": SafeDivision(tot, N - C(1), C(0)),
               "PSH Flag Count": F("Fwd PSH Flags") + F("Bwd PSH Flags"), "URG Flag Count": F("Fwd URG Flags") + F("Bwd URG Flags"),
               "Bwd Packets/s": SafeDivision(Nb, dur, C(0)),
               "Flow IAT Mean": SafeDivision(F("Flow Duration"), N + Nb - C(1), C(0))}
        for n, r in rhs.items():
            rel.append(EqualConstraint(F(n), r, C(1e-6) + C(1e-6) * r))
        sA = set(self.A)
        types = np.array(["int" if i in sA else "real" for i in range(len(self.feat))])
        mutable = np.array([i in sA | set(self.B) for i in range(len(self.feat))])
        lower, upper = np.zeros(len(self.feat)), np.full(len(self.feat), np.inf)
        lower[self.A], upper[self.A] = lo, hi
        return Constraints(types, mutable, lower, upper, rel, list(self.feat)), n_nonderived

    def tb_checker(self, lo, hi):
        from tabularbench.constraints.constraints_checker import ConstraintChecker
        return ConstraintChecker(self.tb_constraints(lo, hi)[0], tolerance=0.0)


def inv_tol(b):
    return 1e-6 + 1e-6 * np.abs(b)


def inv_holds(inv, X, ix):
    a = X[:, ix[inv["a"]]]
    if inv["kind"] == "mod":
        return np.abs(np.mod(np.round(a), inv["k"])) < 1e-9
    b = X[:, ix[inv["b"]]]
    if inv["kind"] == "le":
        return a <= b + inv_tol(b)
    if inv["kind"] == "eq":
        return np.abs(a - b) <= inv_tol(b)
    if inv["kind"] == "zero":
        return (a != 0) | (b == 0)
    raise ValueError(inv)


def inv_tb(inv, F, C, Or, Less, LessEq, Eq):
    a = F(inv["a"])
    if inv["kind"] == "mod":
        return Eq(a % C(inv["k"]), C(0))
    b = F(inv["b"])
    if inv["kind"] == "le":
        return LessEq(a, b + C(1e-6) + C(1e-6) * b)
    if inv["kind"] == "eq":
        return Eq(a, b, C(1e-6) + C(1e-6) * b)
    if inv["kind"] == "zero":
        return Or([Less(C(0), a), LessEq(b, C(0))])
    raise ValueError(inv)


def mine_invariants(X, feat, focus_names):
    ix = {n: i for i, n in enumerate(feat)}
    focus = set(ix[n] for n in focus_names)
    nz = [j for j in range(len(feat)) if np.ptp(X[:, j]) > 0]
    out = []
    for i in nz:
        for j in nz:
            if i == j or (i not in focus and j not in focus):
                continue
            a, b = X[:, i], X[:, j]
            if (a <= b + inv_tol(b)).all():
                out.append({"kind": "le", "a": feat[i], "b": feat[j]})
            if i < j and (np.abs(a - b) <= inv_tol(b)).all():
                out.append({"kind": "eq", "a": feat[i], "b": feat[j]})
            if (a == 0).any() and (b != 0).any() and ((a != 0) | (b == 0)).all():
                out.append({"kind": "zero", "a": feat[i], "b": feat[j]})
    for i in sorted(focus):
        a = X[:, i]
        if i in nz and np.all(np.abs(a - np.round(a)) < 1e-9):
            for k in (2, 4, 8):
                if (np.mod(a, k) == 0).all():
                    out.append({"kind": "mod", "a": feat[i], "k": k})
    return out


def local_range(X_ref_A):
    from a2pm.patterns.interval_pattern import IntervalPattern
    ip = IntervalPattern().fit(X_ref_A)
    lo, hi = X_ref_A.min(axis=0), X_ref_A.max(axis=0)
    assert np.array_equal(ip.moving_mins_, lo) and np.array_equal(ip.moving_maxs_, hi), "A2PM range != direct min/max"
    return lo, hi


def filter_invariants(invs, X_val, ix):
    keep, drop = [], []
    for inv in invs:
        (keep if inv_holds(inv, X_val, ix).all() else drop).append(inv)
    return keep, drop
