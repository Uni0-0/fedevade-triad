# checkpoints/: trained models of the paper's run

One folder per stage that trains something (`docs/pipeline.md`). `reproduce.py attack` copies the three folders into
`work/checkpoints/` and attacks the models, so no training is needed.

| Folder | Files | What they are |
|---|---|---|
| `s5_model_selection/` | `f{fold}_mlp_L2_W128.pt`, `f{fold}_cnn_C3_F32.pt` (10) | the two chosen architectures trained centrally on each fold (the `central` cells of s8) |
| `s6_federated_training/` | `{mlp,cnn}_f{fold}_{cond}_K5_best.pt` (40) | the **federated global models**: 2 models × 5 folds × 4 conditions (`iid`, `a1.0`, `a0.5`, `a0.1`). The paper attacks the `iid` ones |
| `s4_consistency_rules/` | `rf_f{fold}.joblib`, `coherence_cal_f{fold}.npz` (10) | extra judges loaded by every attack cell (random forest, coherence calibration); not used for the paper's metrics |
| `scalers/` | `scaler_f{fold}.json` (5) | the input scaling of each fold (`mean`, `std` of `log1p(x)` over the training part; 76 values each, in the order of `features`). Stage s3 writes the same files to `work/data/processed/`; they are here so that the models can be used without running s3 |

A `.pt` file is a dictionary saved with `torch.save`. Run this from the repository folder (experiment environment):

```python
import json, numpy as np, torch
from src.lib.models import make_model

ck = torch.load("checkpoints/s6_federated_training/mlp_f0_iid_K5_best.pt", map_location="cpu")
model = make_model(ck["spec"], len(ck["features"]))   # ck["spec"], e.g. {"kind": "mlp", "L": 2, "W": 128}
model.load_state_dict(ck["state_dict"]); model.eval()

sc = json.load(open("checkpoints/scalers/scaler_f0.json"))    # the scaler of the same fold
assert sc["features"] == ck["features"]
def score(X):   # X: array (n, 76) of raw flow features, columns in the order ck["features"]
    Z = (np.log1p(np.clip(X, 0, None)) - np.array(sc["mean"])) / np.array(sc["std"])
    with torch.no_grad():
        return torch.sigmoid(model(torch.tensor(Z, dtype=torch.float32))).squeeze(1).numpy()
# score >= 0.5 means "attack" (detected)
```
