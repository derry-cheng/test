# AI Data-Center Demand-Response Verification

## Current revision

The November 30 revision is documented in [the Chinese review and action report](reports/revision_20261130/review_and_actions_zh.md). The [10-page manuscript](paper/main.pdf) and its [source/hash manifest](paper/build_manifest.json) are the authoritative paper assets. Experiments 33–40 retain the task-execution and network evidence; Experiments 41–43 add certified recalibration, independent measured-power validation and a multiday native-cost extension.

| Evidence | Authoritative location |
|---|---|
| Exp41: certified trajectory calibration, 16 method records on 65 evaluation days | `experiments/exp41_certified_recalibration/` and `results/exp41_certified_recalibration/` |
| Exp42: 4,215 evaluation windows across 53 dates, including 1,474 GPU-node windows | `experiments/exp42_independent_power/` and `results/exp42_independent_power/` |
| Exp43: all 48 offers across three dates and two network conditions | `experiments/exp43_multiday_native_value/` and `results/exp43_multiday_native_value/` |
| Measured-power inputs and source receipts | `data/external/surf_lisa_sample/` |
| Historical results with original path compatibility | `results/legacy/` |
| C1–C5 and M1–M5 implementation status | `reports/revision_20261130/` |
| Repository publication checks | `reports/publication_20261130/` |

The revised common-meter credit-overlap F1 is 0.618962, compared with 0.620294 for the original joint calibration. Average unsupported credit improves, while missed credit increases. Exp43 has eight complete admissions, all on nominal day 114. The scientific targets remain explicitly open; publication does not change the experimental conclusions.

## Verify a clean checkout

Use Python 3.13 and run from this directory:

```bash
python -m pip install -r requirements-ci.txt
PYTHONPATH=code/src:vendor OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 HIGHS_NUM_THREADS=1 python -m pytest -q tests code/tests
python code/scripts/verify_nov30_delivery.py
```

`requirements-ci.txt` includes the unchanged recorded numerical environment, pytest, and seaborn required by the historical visualization module. The latter dependency was identified during clean-runner publication checks; no experimental outputs were regenerated to address it.

The delivery verifier checks 297 SHA-256 bindings, 44 compatibility links, the 10-page manuscript, and frozen experiment receipts. The CI workflow additionally checks all 209 transferred archive files against their hashes and runs the regression test entry point. `remote_repository_modified: false` in the original revision receipts records the pre-publication state; the publication directory records the later GitHub transfer. Numerical records and historical receipts are preserved unchanged.

## Reproduction and storage

Experiment runners and protocols are under `experiments/`; frozen numerical outputs are under `results/`. Read each protocol before rerunning into a separate working copy. Historical reconstruction and data semantics remain documented in `DATA.md`, `ARCHIVE_STATUS.md`, and `experiments/README.md`.

This checkout includes the restored historical outputs and all eight measured-power source files. The legacy `restore_compact_artifacts.py` targets the pre-migration layout and should not be run over the migrated checkout. Original gzip/NPZ backing archives are retained as provenance. Relative compatibility links preserve historical readers. Current verification uses the commands above rather than the November 29 manuscript audit.

[Project structure](PROJECT_STRUCTURE.md) describes the directory layout. Original scientific records remain available, and numerical files are transferred byte-for-byte from the approved evidence archive.
