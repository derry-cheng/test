# Project structure and authoritative outputs

The project separates reusable implementation, experiment protocols,
measurement/reconstruction evidence, reports, and manuscript assets. Current
results belong to Experiments 33–36. Experiments 1–32 and the aggregate
`run_all.py` pipeline remain historical records.

| Directory | Role |
|---|---|
| `code/src/aicdr/` | Forecasting, declaration validation, exact spatial contracts, network optimization, and current/historical audits |
| `code/scripts/` | Input restoration and the single-threaded current test/audit entry point |
| `code/tests/`, `tests/` | Current regression suites and explicitly scoped historical invariants |
| `experiments/exp33_spatial_contract/` | Scheduling protocols, frozen decisions, independent scoring, settlement, strict admission, and capacity certificates |
| `experiments/exp34_independent_verification/` | Corrected source units, causal calibration, state-conditioned curves, paired verification, and declaration attacks |
| `experiments/exp35_network_transfer/` | Complete-recovery RTS-24 replay of fixed Exp33 profiles |
| `experiments/exp36_current_ac/` | Planned/realized AC domains, native-setpoint diagnostics, corrective reactive witnesses, and independent verification |
| Experiment directories 1–32 | Historical protocols and numerical records; no automatic current-evidence status |
| `data/raw/` | Source notices, public network cases, and restored raw files; large workload/telemetry CSVs are ignored by Git |
| `data/processed/` | Historical aggregate tensors/manifests; normal loading requires the corrected schema/unit marker |
| `configs/` | Historical aggregate-study configuration; current protocols live with their experiments |
| `results/` | Cross-experiment result index, without duplicate raw releases or checkpoints |
| `reports/review/` | Review resolution and explicitly marked superseded reviews |
| `reports/reproducibility/` | Current release audit, reconstruction provenance, and historical release records |
| `paper/` | LaTeX, bibliography, figure sources, and compiled manuscript |
| `audit/`, `artifacts/` | Retained historical audit/stage metadata unless a file identifies the current revision |

## Primary evidence locations

Exp33's authoritative 200-row index is
`experiments/exp33_spatial_contract/results/all_contract_cells.csv`.
`strict_admission_method_summary.csv` and
`strict_admitted_contract_metrics.csv` expose method denominators and admitted
contracts. The two `settlement_three_stage_*.csv` tables retain uncapped,
frozen-reference-intersection, and procurement-cap ledgers.
`results/capacity_quote/` contains eight exact empty-domain certificates.
Protocol directories retain every original decision and amendment; runtime
logs are under `results/logs/`.

Exp34's main result is `results/state_v4/summary_metrics.csv`, with daily
outcomes, paired confidence intervals, fit-availability records, and core/Joint
job curves beside it. `results/online_v3/` contains corrected causal forecasts
and separate scoring labels. `results/paired_v3/` is the same-outcome
submission-only comparison. `results/final/` and `results/online_v2/` retain
earlier diagnostics.

Exp35 uses `results/final/transfer_results.csv` and `summary.json` for its
200-cell domain, with 96 evaluable inputs. Its partial-domain first attempt is
under `results/diagnostics/incomplete_domain_v1/`.

Exp36's corrective results are under `results/planned_reactive/` and
`results/realized_reactive/`. Native fixed-setpoint outcomes remain under
`results/planned/` and `results/realized/`. Every layer separates certificates,
violations, numerical unknowns, and unavailable parents. Independent witness
verification is saved in `results/independent_verification.json`.

## Version and storage discipline

Source/protocol hashes bind a result to its implementation and inputs. A new
estimator, closing allowance, population scale, or payment rule receives a
separate protocol and retains its predecessor. Scientific tables use the
frozen planning inventory as their denominator; missing trajectories remain
explicit rows.

Bytecode, temporary files, and redundant build products are excluded from Git.
Large public CSVs are restored from recorded sources instead of being copied
into every experiment. The current audit reports inventory and manuscript
checks; this structure document does not certify a page count or unconditional
methodological success.

Large generated CSV files retain their experiment/result hierarchy as gzip
archives. `artifacts/compact_results.json` and
`code/scripts/restore_compact_artifacts.py` restore exact original paths and
hashes for analysis; no rows or historical outcomes are removed.
