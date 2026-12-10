"""One federated training run (model, fold, partition condition, K): Flower (flwr) FedAvg simulation.

Usage: python -m src.lib.federated_worker '<json: {"spec": ..., "fold": k, "cond": "iid"|1.0|0.5|0.1, "K": 5, "rounds": 200,
       "tag": "...", "out": "s6_federated_training", "part_dir": "partitions" (optional)}>'"""
import json
import os
import sys

CFG = json.loads(sys.argv[1]) if __name__ == "__main__" else json.loads(os.environ["FL_CFG"])
os.environ["FL_CFG"] = json.dumps(CFG)
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

import shutil
import time
from collections import OrderedDict

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

from src.lib.common import CKPT, RESULTS, write_json
from src.lib.data import load_partition
from src.lib.models import make_model
from src.lib.partition import TRAIN, VAL
from src.lib.train import BATCH, LR, class_weights, fold_data, metrics_from_pred, set_deterministic

SPEC, FOLD, COND, K, ROUNDS, TAG = CFG["spec"], int(CFG["fold"]), CFG["cond"], int(CFG["K"]), int(CFG["rounds"]), CFG["tag"]
SEED = FOLD
OUT, CK = RESULTS / CFG["out"], CKPT / CFG["out"]
CDIR = CKPT / "fl_cache" / TAG


def get_w(m):
    return [v.detach().cpu().numpy() for v in m.state_dict().values()]


def set_w(m, arrays):
    m.load_state_dict(OrderedDict((k, torch.tensor(a)) for k, a in zip(m.state_dict().keys(), arrays)), strict=True)


def main():
    from flwr.client import ClientApp, NumPyClient
    from flwr.common import Context, ndarrays_to_parameters
    from flwr.server import ServerApp, ServerAppComponents, ServerConfig
    from flwr.server.strategy import FedAvg
    from flwr.simulation import run_simulation

    n_feat = None

    class FLClient(NumPyClient):
        def __init__(self, cid):
            self.cid = cid

        def fit(self, parameters, config):
            set_deterministic()
            dev = torch.device("cuda")
            d = np.load(CDIR / f"client{self.cid}.npz")
            X, y = torch.tensor(d["X"], device=dev), torch.tensor(d["y"], device=dev)
            model = make_model(SPEC, X.shape[1] if len(X) else int(config["n_feat"])).to(dev)
            set_w(model, parameters)
            if len(X) == 0:
                return get_w(model), 0, {"train_loss": 0.0, "cid": self.cid}
            w_c = torch.tensor([config["w0"], config["w1"]], device=dev)
            bce = nn.BCEWithLogitsLoss(reduction="none")
            opt = torch.optim.Adam(model.parameters(), lr=LR)
            g = torch.Generator(device=dev).manual_seed(SEED * 100000 + int(config["round"]) * 1000 + self.cid)
            perm = torch.randperm(len(X), device=dev, generator=g)
            model.train()
            run = 0.0
            for i in range(0, len(perm), BATCH):
                idx = perm[i:i + BATCH]
                loss = (w_c[y[idx]] * bce(model(X[idx]).squeeze(1), y[idx].float())).mean()
                opt.zero_grad(); loss.backward(); opt.step()
                run += loss.item() * len(idx)
            return get_w(model), len(X), {"train_loss": run / len(X), "cid": self.cid}

    class SortedFedAvg(FedAvg):
        def aggregate_fit(self, server_round, results, failures):
            results = sorted(results, key=lambda r: int(r[1].metrics["cid"]))
            return super().aggregate_fit(server_round, results, failures)

    def client_fn(context: Context):
        return FLClient(int(context.node_config["partition-id"])).to_client()

    set_deterministic()
    t0 = time.time()
    Z, meta, feat, rs = fold_data(FOLD)
    n_feat = len(feat)
    y = meta["y"].to_numpy()
    client = load_partition(FOLD, COND, K, CFG.get("part_dir", "partitions"))
    tr = rs == TRAIN
    if CDIR.exists():
        shutil.rmtree(CDIR)
    CDIR.mkdir(parents=True)
    sizes = []
    for c in range(K):
        m = tr & (client == c)
        tmp = CDIR / f"client{c}.tmp.npz"
        np.savez(tmp, X=Z[m], y=y[m].astype(np.int64))
        os.replace(tmp, CDIR / f"client{c}.npz")
        sizes.append(int(m.sum()))
    print(f"[{TAG}] client train sizes {sizes}", flush=True)
    w_c = class_weights(y[tr])
    dev = torch.device("cuda")
    va = rs == VAL
    X_va = torch.tensor(Z[va], device=dev)
    y_va = torch.tensor(y[va], dtype=torch.int64, device=dev)
    w_dev = torch.tensor(w_c, dtype=torch.float32, device=dev)
    bce = nn.BCEWithLogitsLoss(reduction="none")
    del Z, meta
    torch.manual_seed(SEED)
    init_w = get_w(make_model(SPEC, n_feat))
    best, hist = {"loss": float("inf"), "round": -1, "metrics": None}, []
    OUT.mkdir(parents=True, exist_ok=True)
    CK.mkdir(parents=True, exist_ok=True)
    out_ck, out_hist = CK / f"{TAG}_best.pt", OUT / f"{TAG}_history.csv"

    @torch.no_grad()
    def evaluate_fn(server_round, parameters, config):
        model = make_model(SPEC, n_feat).to(dev)
        set_w(model, parameters)
        model.eval()
        z = torch.cat([model(X_va[i:i + 65536]).squeeze(1) for i in range(0, len(X_va), 65536)])
        loss = (w_dev[y_va] * bce(z, y_va.float())).mean().item()
        mm = metrics_from_pred((z > 0).long().cpu().numpy(), y_va.cpu().numpy())
        hist.append({"round": server_round, "val_loss": loss, **{"val_" + k: v for k, v in mm.items()}})
        if server_round > 0 and loss < best["loss"]:
            best.update(loss=loss, round=server_round, metrics=mm)
            torch.save({"spec": SPEC, "features": feat, "fold": FOLD, "cond": COND, "K": K, "seed": SEED,
                        "round": server_round, "state_dict": model.state_dict()}, out_ck)
        if server_round % 10 == 0:
            pd.DataFrame(hist).to_csv(out_hist, index=False)
            print(f"[{TAG}] round {server_round:3d} | val {loss:.5f} | F1 {mm['f1']:.4f} | best {best['round']} | "
                  f"{time.time() - t0:.0f}s", flush=True)
        return loss, {"f1": mm["f1"]}

    def server_fn(context: Context):
        strategy = SortedFedAvg(fraction_fit=1.0, min_fit_clients=K, min_available_clients=K, fraction_evaluate=0.0,
                                initial_parameters=ndarrays_to_parameters(init_w), evaluate_fn=evaluate_fn,
                                on_fit_config_fn=lambda r: {"round": r, "w0": float(w_c[0]), "w1": float(w_c[1]),
                                                            "n_feat": n_feat})
        return ServerAppComponents(strategy=strategy, config=ServerConfig(num_rounds=ROUNDS))

    par = min(K, 8)
    run_simulation(server_app=ServerApp(server_fn=server_fn), client_app=ClientApp(client_fn=client_fn),
                   num_supernodes=K,
                   backend_config={"client_resources": {"num_cpus": 1, "num_gpus": round(1.0 / par, 3)},
                                   "init_args": {"include_dashboard": False, "num_cpus": par, "num_gpus": 1,
                                                 "object_store_memory": 4 * 1024 ** 3}})
    pd.DataFrame(hist).to_csv(out_hist, index=False)
    assert len(hist) == ROUNDS + 1, f"history has {len(hist)} rows, expected {ROUNDS + 1}"
    shutil.rmtree(CDIR)
    write_json(OUT / f"{TAG}_done.json", {"tag": TAG, "spec": SPEC, "fold": FOLD, "cond": COND, "K": K, "rounds": ROUNDS,
                                          "client_train_sizes": sizes, "best_round": best["round"], "best_val_loss": best["loss"],
                                          **{"val_" + k: v for k, v in best["metrics"].items()},
                                          "seconds": round(time.time() - t0)})
    print(f"done {TAG}: best round {best['round']} val loss {best['loss']:.5f} | {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
