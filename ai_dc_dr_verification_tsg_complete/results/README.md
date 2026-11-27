# Current result index

Each experiment owns its outputs and provenance. This directory is an index;
raw source releases and large duplicate checkpoints are not copied here.
Experiments 33–36 are the current evidence chain. Experiments 1–32 remain
historical records with their original protocols and numerical scope.

| Evidence | Authoritative location | Interpretation |
|---|---|---|
| Main verification comparison | `experiments/exp34_independent_verification/results/state_v4/summary_metrics.csv` | 65 main evaluation days; validation and the four-day extension are separately labeled |
| Matched daily outcomes and intervals | Exp34 `state_v4/daily_metrics.csv`, `paired_confidence_intervals.csv` | Same-information forecasts, original credit definition, and paired uncertainty |
| Corrected declarations and labels | Exp34 `results/online_v3/` | Prediction manifest, scoring labels, fit-availability records, and input hashes have separate roles |
| Complete scheduling index | `experiments/exp33_spatial_contract/results/all_contract_cells.csv` | All 200 cells: 135 feasible integer optima and ten strict realized admissions |
| Strict method denominators | Exp33 `results/strict_admission_method_summary.csv` | Planned scenario admission and strict measured-label admission remain separate |
| Admitted contract details | Exp33 `results/strict_admitted_contract_metrics.csv` | Frozen procurement, actual signed service, original errors, and three-stage payment ledgers |
| Capacity boundary | Exp33 `results/service_capacity_upper_bound.*`, `results/capacity_quote/` | Physical upper bounds and eight exact empty-domain certificates; no fabricated positive quote |
| RTS-24 transfer | `experiments/exp35_network_transfer/results/final/transfer_results.csv` | 200 declared cells from two network backgrounds; 96 evaluable, 104 unavailable |
| Corrective AC, planned | `experiments/exp36_current_ac/results/planned_reactive/` | 4,480 certified of 5,040 declared cells; 560 unavailable parents |
| Corrective AC, realized | `experiments/exp36_current_ac/results/realized_reactive/` | 896 certified of 1,008 declared cells; 112 unavailable parents |
| Independent AC witness checks | Exp36 `results/independent_verification.json` | Recomputed bounds, fixed active dispatch, nodal balance, and source/output hashes |

The corrective AC layers have zero remaining numerical unknowns or converged
limit violations. Native fixed-setpoint outcomes remain in Exp36's `planned/`
and `realized/` directories. Unavailable parent trajectories stay in the full
denominator and are not counted as network certificates.

## Choosing the right denominator

Use the complete Exp33 merged index and its strict tables for current figures.
The initial incremental scorer omitted terminal infeasible rows in some raw
score CSVs; the independent audit restores them by left joining the frozen
planning inventory and records that provenance. Original raw files and hashes
remain available.

Different protocols, repeated cohorts, and core/Joint estimates must not be
pooled as independent observation days. A feasible integer solve is distinct
from risk/accuracy admission, purchased quantity, realized completion, positive
full-recovery value, or AC certification. Native and replicated benchmark
energy columns retain separate units.

## Historical records

The Exp1–32 `results/final/` directories, older aggregate audits, and earlier
revision manifests remain attributable to their historical units and input
semantics. Their former check counts and page counts are not current release
criteria. The main saved-evidence audit is now
`python -m aicdr.revision_release --root .` with `PYTHONPATH=code/src:vendor`.

### Compact artifact restoration

Large generated CSVs are stored losslessly as `.csv.gz` with both byte hashes
in `artifacts/compact_results.json`. From the project root, run
`python code/scripts/restore_compact_artifacts.py` before direct readers.
The combined revision-check helper and CI restore and verify these files
automatically; all experiment paths and original file contents stay unchanged.
