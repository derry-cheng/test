# Implementation and executable interfaces

Reusable code is under `code/src/aicdr/`; experiment-specific orchestration
and immutable protocols are beside their evidence in `experiments/`. Current
scientific stages are Exp33–36. `run_all.py` and `pipeline.py` retain the older
Exp1–32 aggregate orchestration and do not dispatch the current experiments. Its audit-only entry now delegates to the current saved-evidence audit.

## Current implementation

| Component | Responsibility |
|---|---|
| `calibration_contract.py` | Corrected source-frame construction, issuer manifests, causal submission forecasts, and declaration binding |
| `verification_rebuild.py` | Paired task replay, credit metrics, finite risk fitting, and confidence intervals |
| `state_conditioned.py` | Conditional running-service and pending-work curves using allowed gate observations |
| `spatial_contract.py` | Exact task destination/start decisions, full reservation occupancy, transmission constraints, original false-credit disjunctions, and same-profile network rows |
| `optimization.py` | Shared DC dispatch and complete finite non-islanding N−1 factors |
| `revision_release.py` | Current saved-evidence/code/documentation audit; scientific results have separate status fields |
| `data.py` | Historical aggregate preprocessing plus corrected minute conversion and default rejection of incompatible cached schemas |

The spatial optimizer uses one integer destination/start choice per task. Its
resource reservation can cover the complete declared allocation, independently
of the finite runtime/power scenarios used for credit. The fixed baseline's
accuracy is checked separately from event execution. Experiment 33's drivers
freeze plans before opening measurement labels, and its settlement audit
preserves all original uncapped metrics.

## Current checks

From the project root:

```bash
python -m pip install -r requirements.txt pytest
PYTHONPATH=code/src:vendor python -m aicdr.revision_release --root .
python code/scripts/run_revision_checks.py
```

The helper resolves the repository from its own location, uses the invoking
Python interpreter for both `pytest` and the audit, and clamps numerical
backends to one thread. It runs `tests/` and `code/tests/`, not the vendored
package test suites. It does not reconstruct experiments. The audit's
`--strict` mode fails on code/data/documentation-integrity failures while
preserving separate scientific outcome reporting.

`code/scripts/download_public_inputs.py` restores public CSVs and verifies
their recorded transport hashes. See `DATA.md` before interpreting raw DCGM
counters or running a data reconstruction.

## Historical code boundary

Existing runtime, coupling, risk, and aggregate experiment modules remain
available for their original protocols. Historical commands and numerical
certificates retain their original evidence scope. The normal workload loader
requires the corrected schema and minute-unit marker; explicitly labeled
archive checks can opt in with the Python keyword `allow_legacy=True`.
Changing that opt-in does not update the underlying historical quantities.

Generated scientific output belongs to experiment result directories, not to
`code/`. Core tests are under `code/tests/`; additional independent formulation,
settlement, unit, and archive-invariant tests are under `tests/`.

### Compact artifact restoration

Large generated CSVs are stored losslessly as `.csv.gz` with both byte hashes
in `artifacts/compact_results.json`. From the project root, run
`python code/scripts/restore_compact_artifacts.py` before direct readers.
The combined revision-check helper and CI restore and verify these files
automatically; all experiment paths and original file contents stay unchanged.
