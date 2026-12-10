"""Detection models. Training, evaluation and attack code all use these definitions.

MLP = (Linear -> ReLU) x L -> Linear(1). 1D-CNN = (Conv1d -> ReLU) x C -> global average pooling -> Linear(1),
no BatchNorm.
spec examples: {"kind": "mlp", "L": 3, "W": 128} / {"kind": "cnn", "C": 2, "F": 64}"""
import torch.nn as nn


def make_mlp(n_in, L, W):
    layers, d = [], n_in
    for _ in range(L):
        layers += [nn.Linear(d, W), nn.ReLU()]
        d = W
    layers.append(nn.Linear(d, 1))
    return nn.Sequential(*layers)


class CNN1D(nn.Module):
    def __init__(self, n_in, C, F, k=3):
        super().__init__()
        layers, ch = [], 1
        for _ in range(C):
            layers += [nn.Conv1d(ch, F, kernel_size=k, padding=k // 2), nn.ReLU()]
            ch = F
        self.conv = nn.Sequential(*layers)
        self.head = nn.Linear(F, 1)

    def forward(self, x):
        h = self.conv(x.unsqueeze(1))
        return self.head(h.mean(dim=2))


def make_model(spec, n_in):
    if spec["kind"] == "mlp":
        return make_mlp(n_in, spec["L"], spec["W"])
    if spec["kind"] == "cnn":
        return CNN1D(n_in, spec["C"], spec["F"])
    raise ValueError(spec)


def spec_name(spec):
    return f"mlp_L{spec['L']}_W{spec['W']}" if spec["kind"] == "mlp" else f"cnn_C{spec['C']}_F{spec['F']}"


def central_name(name, k):
    """file name (no extension) of a centrally trained model: spec name mlp_L2_W128, fold 0 -> mlp_f0_L2_W128"""
    kind, arch = name.split("_", 1)
    return f"{kind}_f{k}_{arch}"
