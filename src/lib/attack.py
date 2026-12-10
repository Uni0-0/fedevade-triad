"""One attack cell (environment x fold k x K x insider c): the FedEvade search and the TRIAD judgments.
Stages s8_fedevade_triad (main run) and s9_without_correction use the same code.

Usage: python -m src.lib.attack '<json: {"env", "fold", "name", "K" (default 1), "client" (default 0),
       "ckpt" (optional, default from results/s6_federated_training/main_model.json), "out_dir" (optional),
       "methods" (optional), "part_dir" (optional, default "partitions"), "shared_targets" (optional, default false),
       "rules_d13" (optional, default true), "m1_goal" (optional, "port" or "all_benign", default "port")}>'"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from src.lib.common import CKPT, REPO, RESULTS, _write_csv, write_json

sys.path.insert(0, str(REPO / "src" / "lib" / "external"))

from src.lib.coherence import ALPHA, nn_dist
from src.lib.data import GROUPS, MAIN8, cond_name, load_features, load_meta, load_partition, load_scaler
from src.lib.models import central_name, make_model, spec_name
from src.lib.partition import TEST, TRAIN
from src.lib.flow_rules import TCP, FlowRules, local_range
from src.lib.train import THR

GRID = np.concatenate([[0.0], np.geomspace(1e-5, 1.0, 80)])
FUNC_RULES = {"brute-force": ["F1", "F2", "F6"], "slow-DoS": ["F1", "F3", "F4"],
              "volumetric-DoS": ["F1", "F5"], "botnet": ["F1", "F2"]}
F_ALL = ["F1", "F2", "F3", "F4", "F5", "F6"]
METHODS = ["M1", "M2", "M2F", "M3", "M4", "M5", "M1F", "M3F", "M1N", "M2N", "M3N"]
# N methods: same clipping and rounding as their base method, correction off (NOREPAIR)
CONSTRAINED = {"M1": True, "M2": True, "M2F": True, "M3": True, "M4": False, "M5": True, "M1F": True, "M3F": True,
               "M1N": True, "M2N": True, "M3N": True}
NOREPAIR = {"M1N", "M2N", "M3N"}
NOREPAIR_BASE = {"M1N": "M1", "M2N": "M2", "M3N": "M3"}
MIN_PORT = 30
BENIGN = "BENIGN"
CHUNK = 65536

TARGET_COLS = ["env", "fold", "K", "client", "attack", "method", "tid", "dst_port", "proto", "p_before", "m1_fallback",
               "goal_fallback", "dup_train", "in_scope", "applicable", "reason", "goal_row", "anchor",
               "passed", "success", "invalid", "true_success", "t", "prob_after", "l2", "l0", "c2", "c3", "c4", "range",
               "fn_ok", "fn_F1", "fn_F2", "fn_F3", "fn_F4", "fn_F5", "fn_F6", "fn_rate_pos", "dist_in12",
               "p76", "p12", "coh76_ok", "coh12_ok", "reliable76", "reliable12", "rf_pred",
               "blocked_relations", "n_blocked",
               "passed_strict", "success_strict", "invalid_strict", "true_success_strict", "t_strict", "l2_strict",
               "p76_strict", "p12_strict", "coh76_ok_strict", "coh12_ok_strict"]
SUMMARY_COLS = ["env", "fold", "K", "client", "attack", "method", "insider_test_n", "not_caught", "caught", "dup_n",
                "in_scope", "applicable", "reason", "local_train_attack_n", "anchors_available",
                "passed", "success", "invalid", "inv_c2", "inv_c3", "inv_c4", "inv_range", "true_success",
                "passed_strict", "success_strict", "invalid_strict", "true_success_strict", "strict_blocked_at_main",
                "fn_fail_F1", "fn_fail_F2", "fn_fail_F3", "fn_fail_F4", "fn_fail_F5", "fn_fail_F6",
                "coh76_ok", "coh12_ok", "reliable76", "reliable12",
                "evasion_rate", "true_rate", "evasion_rate_strict", "true_rate_strict", "evasion_rate_no_dup",
                "det_before", "det_after", "det_after_strict", "detection_evasion_rate", "detection_evasion_rate_strict",
                "t_median", "l2_median", "l0_median", "t_strict_median", "m1_fallback_n", "goal_fallback_n",
                "tb_n", "tb_agree", "tb_strict_n", "tb_strict_agree", "seconds"]


def parse_env(env):
    if isinstance(env, str):
        if env in ("central", "iid"):
            return env
        return float(env[1:]) if env.startswith("a") else float(env)
    return float(env)


def env_name(env):
    env = parse_env(env)
    return "central" if env == "central" else cond_name(env)


def model_ckpt(kind, spec, fold, env, K):
    env = parse_env(env)
    if env == "central":
        return CKPT / "s5_model_selection" / f"{central_name(spec_name(spec), fold)}.pt"
    if int(K) != 5:
        raise ValueError(f"no checkpoint location for K={K}")
    return CKPT / "s6_federated_training" / f"{kind}_f{fold}_{cond_name(env)}_K{K}_best.pt"


def cell_name(kind, fold, env, K, client):
    env = parse_env(env)
    if env == "central":
        return f"{kind}_f{fold}_central_c0"
    return f"{kind}_f{fold}_{cond_name(env)}_K{K}_c{client}"


def _med(v):
    v = np.asarray(v, float)
    v = v[~np.isnan(v)]
    return float(np.median(v)) if len(v) else np.nan


def _rate(a, b):
    return float(a) / b if b else np.nan


class Cell:
    def __init__(self, cfg):
        t0 = time.time()
        self.env = parse_env(cfg["env"])
        self.central = self.env == "central"
        self.k, self.K, self.c = int(cfg["fold"]), int(cfg.get("K", 1)), int(cfg.get("client", 0))
        if self.central:
            self.K, self.c = 1, 0
        self.methods = list(cfg.get("methods", METHODS))
        if self.central and "methods" not in cfg:
            self.methods = [m for m in self.methods if m != "M5"]
        assert set(self.methods) <= set(METHODS), self.methods
        self.dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        df, feat = load_features()
        meta = load_meta()
        assert len(meta) == len(df) and (meta["Flow ID"].to_numpy() == df["Flow ID"].to_numpy()).all(), "meta != cleaned"
        self.X = df[feat].to_numpy(dtype="float64")
        del df
        sc = load_scaler(self.k)
        assert list(sc["features"]) == feat, "scaler feature order != cleaned.pkl feature order"
        self.feat = feat
        self.mu, self.sd = np.asarray(sc["mean"], float), np.asarray(sc["std"], float)
        self.lab = meta["Label"].to_numpy()
        self.valid = meta["valid"].to_numpy().astype(bool)
        self.proto = meta["Protocol"].to_numpy()
        self.port = meta["Dst Port"].to_numpy()
        self.y = meta["y"].to_numpy()
        self.rs = meta[f"split_f{self.k}"].to_numpy()
        self.dup = meta[f"dup_f{self.k}"].to_numpy().astype(bool)
        del meta
        if self.central:
            self.own = np.ones(len(self.X), bool)
        else:
            part = load_partition(self.k, self.env, self.K, cfg.get("part_dir", "partitions"))
            assert len(part) == len(self.X), "partition length != data"
            self.own = part == self.c
            assert self.own.any(), f"client {self.c} has no rows"

        self.shared_targets = bool(cfg.get("shared_targets", False))

        inv = json.loads((RESULTS / "s4_consistency_rules" / f"f{self.k}_invariants.json").read_text(encoding="utf-8"))["kept"]
        self.d13 = bool(cfg.get("rules_d13", True))
        self.m1_goal = cfg.get("m1_goal", "port")
        assert self.m1_goal in ("port", "all_benign"), self.m1_goal
        self.R = FlowRules(feat, d13=self.d13)
        self.RS = FlowRules(feat, inv, d13=self.d13)
        self.A = self.R.A
        self.n_inv = len(inv)

        main = None
        ck_path = cfg.get("ckpt")
        if not ck_path:
            main = json.loads((RESULTS / "s6_federated_training" / "main_model.json").read_text(encoding="utf-8"))
            ck_path = model_ckpt(main["kind"], main["spec"], self.k, self.env, self.K)
        self.ckpt_path = str(ck_path)
        ck = torch.load(self.ckpt_path, map_location=self.dev)
        assert list(ck["features"]) == feat, "checkpoint feature order differs"
        if "fold" in ck:
            assert int(ck["fold"]) == self.k, f"checkpoint fold {ck['fold']} != {self.k}"
        if not self.central and "K" in ck:
            assert int(ck["K"]) == self.K, f"checkpoint K {ck['K']} != {self.K}"
        self.spec = ck["spec"]
        self.model = make_model(self.spec, len(feat)).to(self.dev)
        self.model.load_state_dict(ck["state_dict"])
        self.model.eval()
        self.ck_round = int(ck.get("round", ck.get("epoch", -1)))

        self.cal = np.load(CKPT / "s4_consistency_rules" / f"coherence_calibration_f{self.k}.npz")
        self.reliable = json.loads((RESULTS / "s4_consistency_rules" / "coherence_reliable.json").read_text(encoding="utf-8"))
        from joblib import load as jl_load
        self.rf = jl_load(CKPT / "s4_consistency_rules" / f"random_forest_f{self.k}.joblib")
        try:
            self.rf.set_params(n_jobs=int(os.environ.get("OMP_NUM_THREADS", "4")))
        except ValueError:
            pass
        self.t_setup = time.time() - t0

    def to_in(self, X):
        out = np.empty(X.shape, np.float32)
        for s in range(0, len(X), CHUNK):
            out[s:s + CHUNK] = (np.log1p(np.clip(X[s:s + CHUNK], 0, None)) - self.mu) / self.sd
        return out

    def to_in_A(self, X):
        A = self.A
        out = np.empty((len(X), len(A)), np.float32)
        for s in range(0, len(X), CHUNK):
            out[s:s + CHUNK] = (np.log1p(np.clip(X[s:s + CHUNK][:, A], 0, None)) - self.mu[A]) / self.sd[A]
        return out

    @torch.no_grad()
    def probs(self, X):
        if len(X) == 0:
            return np.zeros(0)
        out = []
        for s in range(0, len(X), CHUNK):
            z = torch.as_tensor(self.to_in(X[s:s + CHUNK]), device=self.dev)
            out.append(torch.sigmoid(self.model(z).squeeze(1)).double().cpu().numpy())
        return np.concatenate(out)

    @torch.no_grad()
    def nearest(self, QA, CA):
        C = torch.as_tensor(CA, dtype=torch.float32, device=self.dev)
        ch = max(1, min(4096, (1 << 26) // max(len(CA), 1)))
        out = np.empty(len(QA), np.int64)
        for s in range(0, len(QA), ch):
            q = torch.as_tensor(QA[s:s + ch], dtype=torch.float32, device=self.dev)
            out[s:s + ch] = torch.cdist(q, C, compute_mode="donot_use_mm_for_euclid_dist").argmin(dim=1).cpu().numpy()
        return out

    def nearest_functional(self, QA, T, CA, C, a, rmin):
        ix = self.R.ix
        rules = FUNC_RULES[next(k for k, v in GROUPS.items() if a in v)]
        v = lambda X, nm: X[:, ix[nm]]
        tol = lambda b: 1e-6 * np.maximum(1.0, np.abs(b))
        La, da, ra = v(C, "Total Length of Fwd Packet"), v(C, "Flow Duration"), v(C, "Fwd Packets/s")
        own = np.ones(len(C), bool)
        if "F1" in rules: own &= v(C, "Fwd Act Data Pkts") >= 1
        if "F5" in rules: own &= ra >= rmin - tol(rmin)
        Cg = torch.as_tensor(CA, dtype=torch.float32, device=self.dev)
        ch = max(1, min(4096, (1 << 26) // max(len(CA), 1)))
        idx, has = np.zeros(len(QA), np.int64), np.zeros(len(QA), bool)
        for s in range(0, len(QA), ch):
            Ts = T[s:s + ch]
            ok = np.broadcast_to(own, (len(Ts), len(C))).copy()
            L0, d0, r0 = (v(Ts, nm)[:, None] for nm in ("Total Length of Fwd Packet", "Flow Duration", "Fwd Packets/s"))
            if "F2" in rules: ok &= La[None] >= L0 - tol(L0)
            if "F3" in rules: ok &= da[None] >= d0 - tol(d0)
            if "F4" in rules: ok &= ra[None] <= r0 + tol(r0)
            if "F6" in rules: ok &= da[None] <= d0 + tol(d0)
            q = torch.as_tensor(QA[s:s + ch], dtype=torch.float32, device=self.dev)
            d = torch.cdist(q, Cg, compute_mode="donot_use_mm_for_euclid_dist")
            d[~torch.as_tensor(ok, device=self.dev)] = float("inf")
            mn, am = d.min(dim=1)
            idx[s:s + ch], has[s:s + ch] = am.cpu().numpy(), torch.isfinite(mn).cpu().numpy()
        return idx, has

    def functional_mask(self, T, C, a, rmin):
        ix = self.R.ix
        rules = FUNC_RULES[next(k for k, v in GROUPS.items() if a in v)]
        v = lambda X, nm: X[:, ix[nm]]
        tol = lambda b: 1e-6 * np.maximum(1.0, np.abs(b))
        La, da, ra = v(C, "Total Length of Fwd Packet"), v(C, "Flow Duration"), v(C, "Fwd Packets/s")
        own = np.ones(len(C), bool)
        if "F1" in rules: own &= v(C, "Fwd Act Data Pkts") >= 1
        if "F5" in rules: own &= ra >= rmin - tol(rmin)
        ok = np.broadcast_to(own, (len(T), len(C))).copy()
        L0, d0, r0 = (v(T, nm)[:, None] for nm in ("Total Length of Fwd Packet", "Flow Duration", "Fwd Packets/s"))
        if "F2" in rules: ok &= La[None] >= L0 - tol(L0)
        if "F3" in rules: ok &= da[None] >= d0 - tol(d0)
        if "F4" in rules: ok &= ra[None] <= r0 + tol(r0)
        if "F6" in rules: ok &= da[None] <= d0 + tol(d0)
        return ok

    def _mean_functional(self, T_sub, Cand, a, rmin):
        n = len(T_sub)
        G, has = np.zeros((n, Cand.shape[1]), dtype=Cand.dtype), np.zeros(n, bool)
        chunk = max(1, min(512, (1 << 24) // max(Cand.shape[0], 1)))
        for s in range(0, n, chunk):
            ok = self.functional_mask(T_sub[s:s + chunk], Cand, a, rmin)
            for ii in range(len(ok)):
                if ok[ii].any():
                    G[s + ii], has[s + ii] = Cand[ok[ii]].mean(axis=0), True
        return G, has

    def m1f_goal(self, T, ports_t, ben_rows, a, rmin):
        Xb, pb = self.X[ben_rows], self.port[ben_rows]
        n = len(T)
        G, has = T.copy(), np.zeros(n, bool)
        cnt = pd.Series(pb).value_counts()
        big = set(cnt.index[cnt.to_numpy() >= MIN_PORT].tolist())
        is_big = np.isin(ports_t, list(big)) if big else np.zeros(n, bool)
        for p in np.unique(ports_t[is_big]):
            sel = np.flatnonzero(ports_t == p)
            g, h = self._mean_functional(T[sel], Xb[pb == p], a, rmin)
            G[sel[h]], has[sel[h]] = g[h], True
        sel = np.flatnonzero(~is_big)
        if len(sel):
            g, h = self._mean_functional(T[sel], Xb, a, rmin)
            G[sel[h]], has[sel[h]] = g[h], True
        return G, has

    @staticmethod
    def port_goals(Xb, ports):
        if len(Xb) == 0:
            return None
        g = pd.DataFrame(Xb).groupby(ports, sort=True)
        n = g.size()
        means = g.mean()
        keep = n.index[n.to_numpy() >= MIN_PORT]
        return {"overall": Xb.mean(axis=0), "means": means.loc[keep], "n_rows": int(len(Xb)),
                "n_ports": int(len(n)), "n_ports_ge_min": int(len(keep))}

    @staticmethod
    def goal_from(pg, ports_t):
        G = np.tile(pg["overall"], (len(ports_t), 1))
        has = np.isin(ports_t, pg["means"].index.to_numpy())
        if has.any():
            G[has] = pg["means"].loc[ports_t[has]].to_numpy(dtype=float)
        return G, ~has

    def search(self, T, G, constrained, lo, hi, prt, repair=True):
        n = len(T)
        pm, ps = np.zeros(n, bool), np.zeros(n, bool)
        tm, ts = np.full(n, np.nan), np.full(n, np.nan)
        XM, XS = np.full_like(T, np.nan), np.full_like(T, np.nan)
        D = G - T
        A = self.A
        for t in GRID:
            todo = ~(pm & ps)
            if not todo.any():
                break
            rows = np.flatnonzero(todo)
            Tt = T[rows]
            if constrained:
                X = Tt.copy()
                X[:, A] = Tt[:, A] + t * D[rows][:, A]
                X = self.R.project(X, lo, hi, repair=repair)
                if repair:
                    c2, c3, c4, rg = self.R.ruler(X, Tt, lo, hi, prt[rows])
                    vm = c2 & c3 & c4 & rg
                else:
                    vm = np.ones(len(rows), bool)
            else:
                X = Tt + t * D[rows]
                vm = np.ones(len(rows), bool)
            low = self.probs(X) < THR
            hm = low & vm & ~pm[rows]
            if hm.any():
                r = rows[hm]
                pm[r], tm[r], XM[r] = True, t, X[hm]
            need = np.flatnonzero(low & vm & ~ps[rows])
            if len(need):
                if constrained and repair:
                    s2, s3, s4, sg = self.RS.ruler(X[need], Tt[need], lo, hi, prt[rows][need])
                    ok = s2 & s3 & s4 & sg
                else:
                    ok = np.ones(len(need), bool)
                r = rows[need[ok]]
                ps[r], ts[r], XS[r] = True, t, X[need[ok]]
        return pm, tm, XM, ps, ts, XS

    def functional(self, XP, T, a, rmin, rmax):
        ix = self.R.ix
        grp = next(k for k, v in GROUPS.items() if a in v)
        rules = FUNC_RULES[grp]
        v = lambda X, nm: X[:, ix[nm]]
        tol = lambda b: 1e-6 * np.maximum(1.0, np.abs(b))
        dur, dur0 = v(XP, "Flow Duration"), v(T, "Flow Duration")
        L, L0 = v(XP, "Total Length of Fwd Packet"), v(T, "Total Length of Fwd Packet")
        rate, rate0 = v(XP, "Fwd Packets/s"), v(T, "Fwd Packets/s")
        allf = {"F1": v(XP, "Fwd Act Data Pkts") >= 1, "F2": L >= L0 - tol(L0), "F3": dur >= dur0 - tol(dur0),
                "F4": rate <= rate0 + tol(rate0), "F5": rate >= rmin - tol(rmin), "F6": dur <= dur0 + tol(dur0)}
        ok = np.all([allf[r] for r in rules], axis=0)
        flags = {r: (allf[r].astype(float) if r in rules else np.full(len(XP), np.nan)) for r in F_ALL}
        pos = (rate - rmin) / (rmax - rmin) if ("F5" in rules and rmax > rmin) else np.full(len(XP), np.nan)
        return ok, flags, pos

    def pvalues(self, Zq, ref, key):
        cal = np.sort(np.asarray(self.cal[key], float))
        if len(Zq) == 0:
            return np.zeros(0)
        if len(ref) == 0:
            return np.full(len(Zq), np.nan)
        s = nn_dist(Zq, ref, self.dev)
        n_ge = len(cal) - np.searchsorted(cal, s, side="left")
        return (1 + n_ge) / (len(cal) + 1)

    def run(self, out_dir, name):
        t_run = time.time()
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        done_path = out_dir / f"{name}_done.json"
        done_path.unlink(missing_ok=True)
        X, A = self.X, self.A
        tr, te = self.rs == TRAIN, self.rs == TEST
        own, valid, lab = self.own, self.valid, self.lab
        envn = env_name(self.env)

        ben_all = tr & (lab == BENIGN) & (self.proto == TCP)
        ben_own = ben_all & own
        own_rows = np.flatnonzero(ben_own)
        pg_own = self.port_goals(X[own_rows], self.port[own_rows])
        if self.central:
            pg_all = pg_own
        else:
            all_rows = np.flatnonzero(ben_all)
            pg_all = self.port_goals(X[all_rows], self.port[all_rows])
        g_all_benign = X[tr & (lab == BENIGN) & own].mean(axis=0)
        p_ben = self.probs(X[own_rows])
        m3_rows = own_rows[p_ben < THR]
        m3_A = self.to_in_A(X[m3_rows]) if len(m3_rows) else None
        del p_ben

        own_tr = own & tr
        cell = {"name": name, "env": envn, "fold": self.k, "K": self.K, "client": self.c, "ckpt": self.ckpt_path,
                "spec": self.spec, "model": spec_name(self.spec), "ckpt_round_or_epoch": self.ck_round,
                "methods": self.methods, "rules_d13": self.d13, "m1_goal": self.m1_goal, "thr": THR, "grid_steps": len(GRID), "min_port": MIN_PORT, "alpha": ALPHA,
                "n_invariants_strict": self.n_inv,
                "local_train_n": int(own_tr.sum()),
                "local_benign_tcp_n": int(len(own_rows)), "local_benign_tcp_model_ok_n": int(len(m3_rows)),
                "all_benign_tcp_n": int(ben_all.sum()),
                "local_ports": None if pg_own is None else {"ports": pg_own["n_ports"], "ports_ge_min": pg_own["n_ports_ge_min"]},
                "all_ports": None if pg_all is None else {"ports": pg_all["n_ports"], "ports_ge_min": pg_all["n_ports_ge_min"]},
                "local_attack_train_n": {a: int((own_tr & valid & (lab == a)).sum()) for a in MAIN8},
                "local_attack_ratio": _rate(int((own_tr & (self.y == 1)).sum()), int(own_tr.sum())),
                "reliable76": [a for a in MAIN8 if a in self.reliable.get("76", [])],
                "reliable12": [a for a in MAIN8 if a in self.reliable.get("12", [])],
                "m1_fallback_n": {}, "m5_fallback_n": {}, "m2f_no_anchor_n": {},
                "m1f_no_goal_n": {}, "m3f_no_goal_n": {}, "m1_m5_goal_dist12_median": {},
                "relation_blocks": {}, "seconds_by_attack": {}, "seconds_by_attack_method": {}}
        if pg_own is not None and pg_all is not None:
            mo, ma = pg_own["overall"][None], pg_all["overall"][None]
            cell["m1_m5_overall_mean_dist12"] = float(np.linalg.norm(self.to_in_A(mo)[0] - self.to_in_A(ma)[0]))
            cell["m1_m5_overall_mean_dist76"] = float(np.linalg.norm(self.to_in(mo)[0] - self.to_in(ma)[0]))
        print(f"[cell] {name} | {envn} f{self.k} K{self.K} c{self.c} | {spec_name(self.spec)} round/epoch {self.ck_round} | "
              f"local train {cell['local_train_n']:,} | local TCP benign {len(own_rows):,} (model-normal {len(m3_rows):,}) | "
              f"strict relations {self.n_inv} | setup {self.t_setup:.0f}s", flush=True)

        tgt_frames, sum_rows = [], []
        samp = {"X0": [], "XA": [], "tid": [], "method": [], "attack": []}
        for a in MAIN8:
            ta = time.time()
            tr_a = own_tr & valid & (lab == a)
            tmask = te if self.shared_targets else (own & te)
            te_idx = np.flatnonzero(tmask & valid & (lab == a))
            p0 = self.probs(X[te_idx])
            caught = p0 >= THR
            tid = te_idx[caught]
            T = X[tid]
            n = len(T)
            prt = self.proto[tid]
            in_scope = bool(tr_a.any())
            lo, hi = local_range(X[tr_a][:, A]) if in_scope else (None, None)
            an_idx = np.flatnonzero(tr_a)
            pa = self.probs(X[an_idx])
            anc = an_idx[pa < THR]
            ref_rows = tr & valid & (lab == a)
            Zref = self.to_in(X[ref_rows])
            Zref12 = np.ascontiguousarray(Zref[:, A])
            rel76, rel12 = a in cell["reliable76"], a in cell["reliable12"]
            Xref = X[ref_rows]
            rates = Xref[:, self.R.ix["Fwd Packets/s"]]
            rmin, rmax = (float(rates.min()), float(rates.max())) if len(rates) else (np.nan, np.nan)
            q5, q95 = (np.percentile(Xref[:, A], [5, 95], axis=0) if len(Xref) else (None, None))
            del Xref, rates

            goals, reasons = {}, {}
            m1_fb = np.zeros(n, bool)
            if n == 0:
                reasons = {m: "no_targets" for m in METHODS}
            elif not in_scope:
                reasons = {m: "no_local_attack_train" for m in METHODS}
            else:
                TA = self.to_in_A(T)
                if len(anc):
                    j = anc[self.nearest(TA, self.to_in_A(X[anc]))]
                    goals["M2"] = (X[j], True, j, np.zeros(n, bool))
                    goals["M4"] = (X[j], False, j, np.zeros(n, bool))
                    if "M2F" in self.methods:
                        jf, has = self.nearest_functional(TA, T, self.to_in_A(X[anc]), X[anc], a, rmin)
                        GF = np.where(has[:, None], X[anc[jf]], T)
                        goals["M2F"] = (GF, True, np.where(has, anc[jf], -1), ~has)
                        cell["m2f_no_anchor_n"][a] = int((~has).sum())
                else:
                    reasons["M2"] = reasons["M4"] = reasons["M2F"] = "no_anchor"
                if self.m1_goal == "all_benign":
                    G1, m1_fb = np.tile(g_all_benign, (n, 1)), np.ones(n, bool)
                    goals["M1"] = (G1, True, np.full(n, -1), m1_fb)
                elif pg_own is not None:
                    G1, m1_fb = self.goal_from(pg_own, self.port[tid])
                    goals["M1"] = (G1, True, np.full(n, -1), m1_fb)
                else:
                    reasons["M1"] = "no_local_benign_tcp"
                if "M1F" in self.methods:
                    if len(own_rows):
                        GF1, has1 = self.m1f_goal(T, self.port[tid], own_rows, a, rmin)
                        goals["M1F"] = (GF1, True, np.full(n, -1), ~has1)
                        cell["m1f_no_goal_n"][a] = int((~has1).sum())
                    else:
                        reasons["M1F"] = "no_local_benign_tcp"
                if m3_A is not None:
                    j = m3_rows[self.nearest(TA, m3_A)]
                    goals["M3"] = (X[j], True, j, np.zeros(n, bool))
                    if "M3F" in self.methods:
                        jf3, has3 = self.nearest_functional(TA, T, m3_A, X[m3_rows], a, rmin)
                        G3 = np.where(has3[:, None], X[m3_rows[jf3]], T)
                        goals["M3F"] = (G3, True, np.where(has3, m3_rows[jf3], -1), ~has3)
                        cell["m3f_no_goal_n"][a] = int((~has3).sum())
                else:
                    reasons["M3"] = "no_local_benign_model_normal"
                    if "M3F" in self.methods:
                        reasons["M3F"] = "no_local_benign_model_normal"
                if pg_all is not None:
                    G5, m5_fb = self.goal_from(pg_all, self.port[tid])
                    goals["M5"] = (G5, True, np.full(n, -1), m5_fb)
                    cell["m5_fallback_n"][a] = int(m5_fb.sum())
                    if "M1" in goals:
                        cell["m1_m5_goal_dist12_median"][a] = float(np.median(np.linalg.norm(
                            self.to_in_A(goals["M1"][0]) - self.to_in_A(G5), axis=1)))
                else:
                    reasons["M5"] = "no_benign_tcp"
                cell["m1_fallback_n"][a] = int(m1_fb.sum())
                for nm, base in NOREPAIR_BASE.items():
                    if nm not in self.methods:
                        continue
                    if base in goals:
                        G0, _, gr0, gf0 = goals[base]
                        goals[nm] = (G0, True, gr0, gf0)
                    else:
                        reasons[nm] = reasons.get(base, "no_goal")
            dup = self.dup[tid]
            print(f"  {a}: insider test {len(te_idx)} (caught {n}) | local train {int(tr_a.sum())} | anchors {len(anc)} | "
                  f"in scope {in_scope} | M1 fallback {int(m1_fb.sum())}", flush=True)

            cell["relation_blocks"][a] = {}
            cell["seconds_by_attack_method"][a] = {}
            for m in self.methods:
                tm0 = time.time()
                z = lambda dt=bool: np.zeros(n, dt)
                nan = lambda: np.full(n, np.nan)
                pm, ps, c2, c3, c4, rg, succ, succ_s, s_ok = (z() for _ in range(9))
                tm, ts, l2, l0, l2s, pr_after = (nan() for _ in range(6))
                p76, p12, p76s, p12s = (nan() for _ in range(4))
                coh76, coh12, coh76s, coh12s = (z() for _ in range(4))
                fn_ok, fn_ok_s = z(), z()
                fn_flags = {r: nan() for r in F_ALL}
                fn_pos, dist_in = nan(), nan()
                rf_pred = np.full(n, "", dtype=object)
                blocked, n_blocked = np.full(n, "", dtype=object), np.zeros(n, int)
                goal_row, goal_fb = np.full(n, -1), z()
                tb_n = tb_agree = tbs_n = tbs_agree = 0
                applicable = m in goals
                reason = "ok" if applicable else reasons.get(m, "unknown")
                if applicable:
                    G, cons, goal_row, goal_fb = goals[m]
                    pm, tm, XM, ps, ts, XS = self.search(T, G, cons, lo, hi, prt, repair=m not in NOREPAIR)
                    if pm.any():
                        r2, r3, r4, rr = self.R.ruler(XM[pm], T[pm], lo, hi, prt[pm])
                        c2[pm], c3[pm], c4[pm], rg[pm] = r2, r3, r4, rr
                        pr_after[pm] = self.probs(XM[pm])
                        l2[pm] = np.linalg.norm(self.to_in(XM[pm]) - self.to_in(T[pm]), axis=1)
                        l0[pm] = (np.abs(XM[pm] - T[pm]) > 1e-6).sum(axis=1)
                    succ = pm & c2 & c3 & c4 & rg
                    if ps.any():
                        s2, s3, s4, sg = self.RS.ruler(XS[ps], T[ps], lo, hi, prt[ps])
                        s_ok[ps] = s2 & s3 & s4 & sg
                        l2s[ps] = np.linalg.norm(self.to_in(XS[ps]) - self.to_in(T[ps]), axis=1)
                    succ_s = ps & s_ok
                    if pm.any():
                        tb = self.R.tb_checker(lo, hi).check_constraints(T[pm], XM[pm]).astype(bool)
                        tb_n, tb_agree = int(pm.sum()), int((tb == succ[pm]).sum())
                    if ps.any():
                        tb = self.RS.tb_checker(lo, hi).check_constraints(T[ps], XS[ps]).astype(bool)
                        tbs_n, tbs_agree = int(ps.sum()), int((tb == succ_s[ps]).sum())
                    if succ.any() and self.n_inv:
                        chk = self.RS.relation_checks(XM[succ], prt[succ])
                        keys = [kk for kk in chk if kk.startswith("I")]
                        F = ~np.column_stack([np.asarray(chk[kk], bool) for kk in keys])
                        inv_ids = np.array([int(kk[1:]) for kk in keys])
                        blocked[succ] = [";".join(map(str, inv_ids[np.flatnonzero(row)])) for row in F]
                        n_blocked[succ] = F.sum(axis=1)
                        cnt = F.sum(axis=0)
                        cell["relation_blocks"][a][m] = {keys[i]: int(cnt[i]) for i in np.flatnonzero(cnt)}
                    if succ.any():
                        Zs = self.to_in(XM[succ])
                        p76[succ] = self.pvalues(Zs, Zref, f"76_{a}")
                        p12[succ] = self.pvalues(np.ascontiguousarray(Zs[:, A]), Zref12, f"12_{a}")
                        rf_pred[succ] = self.rf.predict(XM[succ]).astype(str)
                        samp["X0"].append(T[succ].astype(np.float32)); samp["XA"].append(XM[succ].astype(np.float32))
                        samp["tid"].append(tid[succ]); samp["method"] += [m] * int(succ.sum())
                        samp["attack"] += [a] * int(succ.sum())
                    if succ_s.any():
                        Zs = self.to_in(XS[succ_s])
                        p76s[succ_s] = self.pvalues(Zs, Zref, f"76_{a}")
                        p12s[succ_s] = self.pvalues(np.ascontiguousarray(Zs[:, A]), Zref12, f"12_{a}")
                    with np.errstate(invalid="ignore"):
                        coh76, coh12 = succ & (p76 >= ALPHA), succ & (p12 >= ALPHA)
                        coh76s, coh12s = succ_s & (p76s >= ALPHA), succ_s & (p12s >= ALPHA)
                    if succ.any():
                        fo, flags, pos = self.functional(XM[succ], T[succ], a, rmin, rmax)
                        fn_ok[succ], fn_pos[succ] = fo, pos
                        for r in F_ALL:
                            fn_flags[r][succ] = flags[r]
                        if q5 is not None:
                            XA_ = XM[succ][:, A]
                            dist_in[succ] = ((XA_ >= q5) & (XA_ <= q95)).sum(axis=1)
                    if succ_s.any():
                        fn_ok_s[succ_s] = self.functional(XS[succ_s], T[succ_s], a, rmin, rmax)[0]
                true_s, true_ss = succ & fn_ok, succ_s & fn_ok_s
                inval, inval_s = pm & ~succ, ps & ~succ_s
                sec = time.time() - tm0
                cell["seconds_by_attack_method"][a][m] = round(sec, 2)

                tgt_frames.append(pd.DataFrame({
                    "env": envn, "fold": self.k, "K": self.K, "client": self.c, "attack": a, "method": m,
                    "tid": tid, "dst_port": self.port[tid], "proto": prt, "p_before": p0[caught], "m1_fallback": m1_fb,
                    "goal_fallback": goal_fb, "dup_train": dup, "in_scope": in_scope, "applicable": applicable,
                    "reason": reason, "goal_row": goal_row,
                    "anchor": goal_row if m in ("M2", "M2F", "M4") else np.full(n, -1),
                    "passed": pm, "success": succ, "invalid": inval, "true_success": true_s, "t": tm,
                    "prob_after": pr_after, "l2": l2, "l0": l0, "c2": c2, "c3": c3, "c4": c4, "range": rg,
                    "fn_ok": fn_ok, **{f"fn_{r}": fn_flags[r] for r in F_ALL}, "fn_rate_pos": fn_pos, "dist_in12": dist_in,
                    "p76": p76, "p12": p12, "coh76_ok": coh76, "coh12_ok": coh12, "reliable76": rel76,
                    "reliable12": rel12, "rf_pred": rf_pred, "blocked_relations": blocked, "n_blocked": n_blocked,
                    "passed_strict": ps, "success_strict": succ_s, "invalid_strict": inval_s,
                    "true_success_strict": true_ss, "t_strict": ts, "l2_strict": l2s,
                    "p76_strict": p76s, "p12_strict": p12s, "coh76_ok_strict": coh76s, "coh12_ok_strict": coh12s},
                    columns=TARGET_COLS))
                tn = len(te_idx)
                sum_rows.append({
                    "env": envn, "fold": self.k, "K": self.K, "client": self.c, "attack": a, "method": m,
                    "insider_test_n": tn, "not_caught": int(tn - n), "caught": n, "dup_n": int(dup.sum()),
                    "in_scope": in_scope, "applicable": applicable, "reason": reason,
                    "local_train_attack_n": int(tr_a.sum()), "anchors_available": int(len(anc)),
                    "passed": int(pm.sum()), "success": int(succ.sum()), "invalid": int(inval.sum()),
                    "inv_c2": int((inval & ~c2).sum()), "inv_c3": int((inval & ~c3).sum()),
                    "inv_c4": int((inval & ~c4).sum()), "inv_range": int((inval & ~rg).sum()),
                    "true_success": int(true_s.sum()),
                    "passed_strict": int(ps.sum()), "success_strict": int(succ_s.sum()),
                    "invalid_strict": int(inval_s.sum()), "true_success_strict": int(true_ss.sum()),
                    "strict_blocked_at_main": int((succ & (n_blocked > 0)).sum()),
                    **{f"fn_fail_{r}": int((fn_flags[r] == 0).sum()) for r in F_ALL},
                    "coh76_ok": int(coh76.sum()), "coh12_ok": int(coh12.sum()), "reliable76": rel76, "reliable12": rel12,
                    "evasion_rate": _rate(succ.sum(), n), "true_rate": _rate(true_s.sum(), n),
                    "evasion_rate_strict": _rate(succ_s.sum(), n), "true_rate_strict": _rate(true_ss.sum(), n),
                    "evasion_rate_no_dup": _rate(succ[~dup].sum(), int((~dup).sum())),
                    "det_before": _rate(n, tn), "det_after": _rate(n - succ.sum(), tn),
                    "det_after_strict": _rate(n - succ_s.sum(), tn),
                    "detection_evasion_rate": _rate(tn - n + succ.sum(), tn),
                    "detection_evasion_rate_strict": _rate(tn - n + succ_s.sum(), tn),
                    "t_median": _med(tm[succ]), "l2_median": _med(l2[succ]), "l0_median": _med(l0[succ]),
                    "t_strict_median": _med(ts[succ_s]),
                    "m1_fallback_n": int(m1_fb.sum()), "goal_fallback_n": int(np.asarray(goal_fb, bool).sum()),
                    "tb_n": tb_n, "tb_agree": tb_agree, "tb_strict_n": tbs_n, "tb_strict_agree": tbs_agree,
                    "seconds": round(sec, 2)})
                print(f"    {m}: applicable {applicable} ({reason}) | passed {int(pm.sum())} success {int(succ.sum())} "
                      f"invalid {int(inval.sum())} true {int(true_s.sum())} | strict success {int(succ_s.sum())} "
                      f"invalid {int(inval_s.sum())} true {int(true_ss.sum())} | tb {tb_agree}/{tb_n} | {sec:.1f}s", flush=True)
            cell["seconds_by_attack"][a] = round(time.time() - ta, 2)
            print(f"  {a}: done in {cell['seconds_by_attack'][a]:.1f}s", flush=True)
            del Zref, Zref12

        tg = pd.concat(tgt_frames, ignore_index=True) if tgt_frames else pd.DataFrame(columns=TARGET_COLS)
        sm = pd.DataFrame(sum_rows, columns=SUMMARY_COLS)
        _write_csv(tg, out_dir / f"{name}_targets.csv")
        _write_csv(sm, out_dir / f"{name}_summary.csv")
        cell["n_target_rows"] = int(len(tg))
        cell["n_targets"] = int(sm.loc[sm["method"] == self.methods[0], "caught"].sum()) if len(sm) else 0
        cell["n_non_tcp_targets"] = int((tg["proto"] != TCP).sum()) // max(len(self.methods), 1) if len(tg) else 0
        cell["tabularbench_points"], cell["tabularbench_agree"] = int(sm["tb_n"].sum()), int(sm["tb_agree"].sum())
        cell["seconds_setup"] = round(self.t_setup, 1)
        cell["seconds_total"] = round(self.t_setup + time.time() - t_run, 1)
        write_json(out_dir / f"{name}_cell.json", cell)
        tmp = out_dir / f"{name}_samples.tmp{os.getpid()}.npz"
        nf = len(self.feat)
        np.savez_compressed(
            tmp,
            X0=np.concatenate(samp["X0"]) if samp["X0"] else np.zeros((0, nf), np.float32),
            XA=np.concatenate(samp["XA"]) if samp["XA"] else np.zeros((0, nf), np.float32),
            tid=np.concatenate(samp["tid"]) if samp["tid"] else np.zeros(0, np.int64),
            method=np.array(samp["method"], dtype=str), attack=np.array(samp["attack"], dtype=str),
            feat=np.array(self.feat, dtype=str))
        os.replace(tmp, out_dir / f"{name}_samples.npz")
        pd.set_option("display.width", 250)
        if len(sm):
            print(sm[["attack", "method", "caught", "applicable", "passed", "success", "invalid", "true_success",
                      "success_strict", "invalid_strict", "evasion_rate", "true_rate"]].round(4).to_string(index=False))
        write_json(done_path, {"name": name, "env": envn, "fold": self.k, "K": self.K, "client": self.c,
                               "n_target_rows": cell["n_target_rows"], "seconds": cell["seconds_total"],
                               "files": [f"{name}_{s}" for s in ("targets.csv", "summary.csv", "cell.json", "samples.npz")]})
        print(f"[cell] {name} done: {cell['n_targets']} targets, tabularbench {cell['tabularbench_agree']}/"
              f"{cell['tabularbench_points']}, {cell['seconds_total']:.0f}s -> {out_dir}", flush=True)
        return cell


def run_cell(cfg):
    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "4")))
    cell = Cell(cfg)
    return cell.run(cfg.get("out_dir", str(RESULTS / "s8_fedevade_triad" / "cells")), cfg["name"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run_cell(json.loads(sys.argv[1]))
