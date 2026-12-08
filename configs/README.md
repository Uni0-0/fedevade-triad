# configs/

| File | What it is |
|---|---|
| `run.json` | stages run by `scripts/run.ps1` by default: `{"stages": ["s8"]}` |
| `run_rq2.json` | `{"stages": ["sup_rq2"]}` |
| `reference_v4.json` | expected sizes and SHA-256 of the raw data (`s0`) and expected row and label counts after cleaning (`s1`); the stages check against it |

`reproduce.py` writes its own stage list into the work folder (`work/reproduce_<level>.json`), so these files only
matter when you run stages directly.
