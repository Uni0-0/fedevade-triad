"""Coherence check: split-conformal test of whether a sample still looks like its attack class."""
import numpy as np
import torch

ALPHA = 0.05


def nn_dist(Q, R, device, chunk=1024):
    Rt = torch.as_tensor(R, dtype=torch.float32, device=device)
    out = np.empty(len(Q))
    for s in range(0, len(Q), chunk):
        q = torch.as_tensor(Q[s:s + chunk], dtype=torch.float32, device=device)
        d = torch.cdist(q, Rt, compute_mode="donot_use_mm_for_euclid_dist").min(dim=1)
        out[s:s + chunk] = d.values.double().cpu().numpy()
    return out


class ConformalCoherence:
    def __init__(self, ref, cal, device):
        self.ref, self.device = np.asarray(ref, dtype=np.float32), device
        self.cal = np.sort(nn_dist(cal, self.ref, device))

    def scores(self, Z):
        return nn_dist(Z, self.ref, self.device)

    def pvalues(self, Z=None, s=None):
        s = self.scores(Z) if s is None else s
        n_ge = len(self.cal) - np.searchsorted(self.cal, s, side="left")
        return (1 + n_ge) / (len(self.cal) + 1)

    def is_attack_like(self, Z=None, s=None):
        return self.pvalues(Z, s) >= ALPHA
