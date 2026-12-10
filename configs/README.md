# configs/

| File | What it is |
|---|---|
| `run_s8.json` | `{"stages": ["s8_fedevade_triad"]}` |
| `run_s9.json` | `{"stages": ["s9_without_correction"]}` |
| `reference_data.json` | expected sizes and SHA-256 of the raw data (stage `s1_raw_data`) and expected row and label counts after cleaning (`s2_cleaning`); the stages check against it |

`reproduce.py` writes its own stage list into the work folder (`work/reproduce_<level>.json`), so these files only
matter when you run stages directly.
