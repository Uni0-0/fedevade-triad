# Vendored third-party code

Only the needed modules are copied from the authors' official code, because the packages could not be installed
whole into the experiment environment.

| Files | Source | Commit | License | Used for | Changes |
|---|---|---|---|---|---|
| `fedartml_hd.py` | https://github.com/Sapienza-University-Rome/FedArtML (Jimenez-Gutierrez et al.) | d08c0ccae2b008c6f66a62e23431a1b3c6d54c64 | MIT (stated in setup.py) | stage s3_folds: Hellinger distance of the clients' label distributions (measured skew) | only the function `hellinger_distance` is copied |
| `tabularbench/constraints/`, `tabularbench/utils/` | https://github.com/serval-uni-lu/tabularbench (Simonetto et al.) | bfb75415a6a31a41ddfeef34478eea1da227d19c | MIT (`tabularbench/LICENSE`) | the C2 relation rules are re-checked with tabularbench's `ConstraintChecker` to confirm they agree | `utils/typing.py`: `np.float_` → `np.float64`. `constraints_fixer.py` and the attacks and models (for CAPGD) are not copied |
| `a2pm/patterns/` | https://github.com/vitorinojoao/a2pm (Vitorino et al.) | 6502223af86b8832591f68f87e53afefcf610937 | MIT (`a2pm/LICENSE.txt`) | value ranges for the C2 check (`IntervalPattern.moving_mins_`, `moving_maxs_`) | `__init__.py` emptied |
