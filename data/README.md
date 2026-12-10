# data/: the dataset (not included)

The experiments use CIC-IDS2017 as corrected by Engelen et al. ("Troubleshooting an Intrusion Detection Dataset:
the CICIDS2017 Case Study", IEEE SPW 2021). Download it from the authors' page and put these six files in
`data/raw/`:

```
data/
└── raw/
    ├── dataset.zip
    ├── Monday-WorkingHours.csv
    ├── Tuesday-WorkingHours.csv
    ├── Wednesday-WorkingHours.csv
    ├── Thursday-WorkingHours.csv
    └── Friday-WorkingHours.csv
```

| File | Bytes | SHA-256 |
|---|---|---|
| `dataset.zip` (the original archive) | 333,841,436 | `4d535da19795d85376ae1397d161329e3b06fc47d9a5a68cd9be2cd7ecee0f2a` |
| `Monday-WorkingHours.csv` | 208,244,807 | `580bc5b3a48ccaa9b61d6936bb88adb00a6a069a02c974e946bd324bc09971bc` |
| `Tuesday-WorkingHours.csv` | 178,453,210 | `59d60eff01526b511fa575a08a9a0e241674276adf1aa07471c947f7d733e19a` |
| `Wednesday-WorkingHours.csv` | 291,529,516 | `820446eb19713031827a1893871e30fb9da4c3b21ad5cd15d9a2ef6686a37583` |
| `Thursday-WorkingHours.csv` | 187,707,525 | `3db32a8e9a4da80aa15fd0bbf69733c8de8c6e6147fe279770eec1be6c263d65` |
| `Friday-WorkingHours.csv` | 282,607,319 | `8bf5a79222d2a553b75fe1ee81cc3ddff89b87befaef52e62368fdb2e3a79def` |

Check them before a long run (Linux/macOS: `sha256sum data/raw/*`; Windows PowerShell:
`Get-FileHash data\raw\*`).

Stage `s1` copies the files from `data/raw/` (or the folder in `FEDEVADE_RAW`, or `reproduce.py --raw DIR`) into
`work/data/raw/` and checks the sizes and the hash of `dataset.zip` against `configs/reference_data.json`. Stage `s2`
checks the row and label counts after cleaning against the same file (2,097,099 flows).
