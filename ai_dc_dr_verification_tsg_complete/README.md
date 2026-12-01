# Verifiable data-center demand response

The December 1 revision reconstructs the calibrated workload-to-contract interface, native quadratic dispatch certificates and complete-cycle electrical verification. The current manuscript and numerical evidence retain one accepted task population, its calibrated baseline and its physical units through planning and realized scoring.

| Entry | Location |
|---|---|
| Current ten-page manuscript | `paper/main.pdf` |
| C1–C5 and M1–M5 revision report | `reports/revision_20261201/review_and_actions_zh.md` |
| Source and numerical bindings | `paper/build_manifest.json`, `paper/results_manifest.json` |
| Unified task contract | `experiments/exp45_unified_contract/`, `results/exp45_unified_contract/` |
| Complete AC verification | `experiments/exp48_unified_ac/`, `results/exp48_unified_ac/` |
| Matched mechanisms and AC controls | `experiments/exp50_matched_mechanisms/`, `experiments/exp53_matched_ac/` |
| Strictly chronological calibration | `experiments/exp51_prequential_calibration/` |
| Independent metering | `experiments/exp46_metering_transport/`, `results/exp46_metering_transport/` |

The unified spatial contract has 34 complete admissions across 17 dates and two network regimes, versus 30 fixed-site admissions; admitted response energy increases by 27.9% under identical offered quantities. Complete physical checks cover 67,928 distinct available electrical inputs in that panel. All 308 parent offers are retained. The separate 520-offer mechanism comparison includes every declared condition and its independent electrical witnesses.

Credit-overlap F1 remains below 0.9, and all-baseline/all-metric superiority is not established. Rolling completed-cohort calibration improves mean/tail risk but remains above the original calibration budgets. These open scientific targets and the measurement boundaries are recorded in the revision report; no unsuccessful conditions or competing results were removed.

## Reproduce and verify

Use Python 3.13 from this directory:

```bash
python -m pip install -r requirements-ci.txt
PYTHONPATH=code/src:vendor OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 HIGHS_NUM_THREADS=1 python -m pytest -q tests code/tests
python code/scripts/verify_current_delivery.py
```

Numerical reproduction is defined by each experiment protocol. `.github/workflows/revision-round2.yml` reproduces the latest numerical extension with bounded parallelism; the manuscript publication workflow rebuilds tables, figures and PDF from the released results. Read the protocol before rerunning a frozen directory. Historical experiment results remain byte-preserved under `results/legacy/`; compatibility links preserve their readers.

See `PROJECT_STRUCTURE.md` for directory roles and `DATA.md` for physical input semantics. Generated caches and LaTeX intermediate files are not part of the research release.
