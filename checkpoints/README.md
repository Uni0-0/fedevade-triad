# checkpoints/: trained models of the paper's run

| Folder | Files |
|---|---|
| `s6_federated_training/` | the **federated global models** `{mlp,cnn}_f{fold}_{cond}_K5_best.pt` (40); the paper attacks the `iid` ones |
| `s5_model_selection/` | the two chosen architectures trained centrally per fold: `mlp_f{fold}_L2_W128.pt`, `cnn_f{fold}_C3_F32.pt` (10) |
| `s4_consistency_rules/` | extra judges (`random_forest_f{fold}.joblib`, `coherence_calibration_f{fold}.npz`), not used for the paper's metrics |
| `s3_folds/` | `scaler_f{fold}.json`: copy of the input scaling that s3 writes to `work/data/processed/`: `mean`, `std` of `log1p(x)` on the training part, feature order in `features` |

Loading a model (experiment environment, repository folder):

```python
import json, numpy as np, torch
from src.lib.models import make_model

ck = torch.load("checkpoints/s6_federated_training/mlp_f0_iid_K5_best.pt", map_location="cpu")
model = make_model(ck["spec"], len(ck["features"])); model.load_state_dict(ck["state_dict"]); model.eval()
sc = json.load(open("checkpoints/s3_folds/scaler_f0.json"))              # same fold
def score(X):   # X: (n, 76) raw flow features in the order ck["features"]; score >= 0.5 = attack
    Z = (np.log1p(np.clip(X, 0, None)) - np.array(sc["mean"])) / np.array(sc["std"])
    with torch.no_grad():
        return torch.sigmoid(model(torch.tensor(Z, dtype=torch.float32))).squeeze(1).numpy()
```
