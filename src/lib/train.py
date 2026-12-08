"""Shared training code: fold data, deterministic mode, confusion-matrix metrics, one centralized training run,
scoring."""
import copy
import time

import numpy as np
import torch
import torch.nn as nn

from src.lib.data import load_features, load_meta, load_scaler

BATCH, LR, EPOCHS, THR = 1024, 1e-3, 200, 0.5


def set_deterministic():
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def fold_data(k):
    df, feat = load_features()
    meta = load_meta()
    assert (meta["Flow ID"].to_numpy() == df["Flow ID"].to_numpy()).all()
    sc = load_scaler(k)
    assert sc["features"] == feat
    Z = ((np.log1p(df[feat].to_numpy(dtype="float64")) - np.array(sc["mean"])) / np.array(sc["std"])).astype(np.float32)
    return Z, meta, feat, meta[f"split_f{k}"].to_numpy()


def cm_metrics(tp, fp, fn, tn):
    div = lambda a, b: a / b if b else 0.0
    prec, rec, spec = div(tp, tp + fp), div(tp, tp + fn), div(tn, tn + fp)
    den = ((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)) ** 0.5
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": div(tp + tn, tp + fp + fn + tn),
            "precision": prec, "recall": rec, "specificity": spec, "fpr": div(fp, fp + tn),
            "fnr": div(fn, fn + tp), "f1": div(2 * tp, 2 * tp + fp + fn), "balanced_acc": (rec + spec) / 2,
            "mcc": div(tp * tn - fp * fn, den)}


def metrics_from_pred(pred, y):
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    return cm_metrics(tp, fp, fn, tn)


def class_weights(y):
    n_c = np.bincount(y, minlength=2).astype(float)
    return len(y) / (2 * n_c)


@torch.no_grad()
def logits(model, X, chunk=65536):
    model.eval()
    return torch.cat([model(X[i:i + chunk]).squeeze(1) for i in range(0, len(X), chunk)])


def scores(model, Z, dev):
    X = torch.as_tensor(Z, device=dev)
    return torch.sigmoid(logits(model, X)).cpu().numpy()


def train_central(model, Ztr, ytr, Zva, yva, seed, dev, name, epochs=EPOCHS, log_every=10):
    X_tr, y_tr = torch.as_tensor(Ztr, device=dev), torch.as_tensor(ytr, dtype=torch.int64, device=dev)
    X_va, y_va = torch.as_tensor(Zva, device=dev), torch.as_tensor(yva, dtype=torch.int64, device=dev)
    w_c = torch.as_tensor(class_weights(ytr), dtype=torch.float32, device=dev)
    bce = nn.BCEWithLogitsLoss(reduction="none")
    wloss = lambda lg, y: (w_c[y] * bce(lg, y.float())).mean()
    g = torch.Generator(device=dev).manual_seed(seed)
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    best_loss, best_ep, best_state, hist, t0 = float("inf"), 0, None, [], time.time()
    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(len(X_tr), device=dev, generator=g)
        run = 0.0
        for i in range(0, len(perm), BATCH):
            idx = perm[i:i + BATCH]
            loss = wloss(model(X_tr[idx]).squeeze(1), y_tr[idx])
            opt.zero_grad(); loss.backward(); opt.step()
            run += loss.item() * len(idx)
        lg = logits(model, X_va)
        va_loss = wloss(lg, y_va).item()
        m = metrics_from_pred((lg > 0).long().cpu().numpy(), yva)
        hist.append({"epoch": ep, "train_loss": run / len(perm), "val_loss": va_loss, **{"val_" + k: v for k, v in m.items()}})
        if va_loss < best_loss:
            best_loss, best_ep, best_state = va_loss, ep, copy.deepcopy(model.state_dict())
        if ep % log_every == 0 or ep == 1:
            print(f"{name} ep {ep:3d} | val loss {va_loss:.5f} | val F1 {m['f1']:.5f} | best ep {best_ep} | {time.time() - t0:.0f}s",
                  flush=True)
    return best_state, best_ep, hist
