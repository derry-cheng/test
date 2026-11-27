# AI Data-Center Demand-Response Verification

This repository contains a retrospective public-trace study of demand-response
verification, executable GPU-task contracts, and power-system validation.
**Experiments 33–36 are the current evidence chain. Experiments 1–32 are
historical records.** The current revision corrects Slurm runtime units and
the interpretation of retained-window DCGM counters, rebuilds the forecasting
comparison, and checks saved execution profiles through settlement and network
validation.

## Current evidence

| Stage | Current evidence | Scope and denominator |
|---|---|---|
| [Exp34: independent verification](experiments/exp34_independent_verification/README.md) | State-conditioned work curves, matched-information baselines, declaration validation, and independent paired replay | 16 validation days, **65 main evaluation days**, and a separate four-day retrospective extension; primary results are under `results/state_v4/` |
| [Exp33: spatial contracts](experiments/exp33_spatial_contract/README.md) | Exact destination/start MILP, original false-credit risk, MSE admission, resource reservations, and full-recovery settlement | **200 retained scheduling cells; 135 feasible integer optima; 10 strict realized admissions**; eight additional exact quote-domain infeasibility certificates |
| [Exp35: network transfer](experiments/exp35_network_transfer/README.md) | Same saved realized profiles revalued on RTS-24, without rescheduling | **200 declared transfer cells** from the original 100-cell Exp33 protocol and two background patterns; **96 evaluable**, with 104 unavailable cells retained |
| [Exp36: current AC audit](experiments/exp36_current_ac/protocol.json) | Fixed non-reference active dispatch, explicit loss balancing, and constrained reactive correction | Planned: **4,480/5,040 certified**, 560 unavailable parent trajectories; realized: **896/1,008 certified**, 112 unavailable; zero remaining numerical unknowns or limit violations in the corrective layers |

The scheduling cells include repeated cohorts, estimators, requests, and
network conditions; they are not 200 independent observation days. Exp33's ten
strict realized admissions satisfy the declared workload, risk, accuracy,
quantity, seconds-level runtime, N−1 DC, and complete-recovery economic
conditions. Exp36 adds a separately scoped AC check. Missing parent
trajectories remain in the network denominators.

The current comparisons do not establish universal superiority over every
baseline or F1 above 0.9 across the evaluation population. Detailed findings
and review-item status are recorded in
[`reports/review/tsg_resolution.md`](reports/review/tsg_resolution.md),
[`Exp34/RESULTS.md`](experiments/exp34_independent_verification/RESULTS.md), and
[`Exp33/reports/reconstruction_findings.md`](experiments/exp33_spatial_contract/reports/reconstruction_findings.md).

## Verify the checked-in revision

Run from this directory. Prepare a Python environment with:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
```

The current release audit reads saved evidence and writes the revision audit;
it does not train models or rerun experiments:

```bash
PYTHONPATH=code/src:vendor .venv/bin/python -m aicdr.revision_release --root .
```

The combined check runs both maintained test directories and then the current
release audit with a single numerical thread:

```bash
.venv/bin/python code/scripts/run_revision_checks.py
```

Current audit outputs are
`reports/reproducibility/nov27_revision_audit.json` and the corresponding
Markdown report. Code/data/documentation integrity and scientific outcomes
have distinct status fields. No fixed historical check count or PDF page
count is used as a release certificate.

## Reconstruct experiments

The current reconstruction has separate runner interfaces. Its dependency
order and actual commands are listed in
[`experiments/README.md`](experiments/README.md). Exp34 creates the corrected
manifests and state-conditioned curves; Exp33 freezes decisions before
independent scoring; Exp35 and Exp36 consume saved profiles. Use a separate
reconstruction workspace and fresh generated-output locations, retaining the
committed protocols and hashes. Several drivers intentionally reject changes
to an existing frozen run.

The MIT source files must be restored and hash-verified before calibration.
The existing download utility also supports the older BurstGPT inputs:

```bash
.venv/bin/python code/scripts/download_public_inputs.py
```

See [`DATA.md`](DATA.md) for runtime units, reconstructed telemetry, temporal
availability, and native-versus-benchmark power scales.

## Repository layout

Core implementation is in `code/src/aicdr/`; checks and input utilities are in
`code/scripts/`. Each current experiment owns its protocol, driver, frozen
inputs, results, and diagnostics. `results/` is a cross-experiment index;
`reports/` contains review and reproducibility records; `paper/` contains
LaTeX, figures, and the compiled manuscript. Tests are in `tests/` and
`code/tests/`. [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md) maps the
authoritative artifacts.

Large raw CSVs are excluded from Git. Compact manifests, forecasts, decision
witnesses, and results remain with the source. Region assignment, task
replication, admission gates, and transmission networks are declared
benchmark components. The public inputs contain no observed utility
intervention, actual cross-site migrations, or facility-wide electricity
measurements.

## Historical pipeline

`run_all.py`, `run_all.sh`, `configs/default.yaml`, and Experiments 1–32 retain
the older aggregate-study interfaces. Their commands remain available for
historical reconstruction:

```bash
PYTHONPATH=code/src:vendor python run_all.py --config configs/default.yaml --stage audit
./run_all.sh --stage data --force-preprocess
./run_all.sh --stage all --force-preprocess
```

These commands do not regenerate Exp33–36. The normal workload loader rejects
caches lacking the corrected schema and minute-unit marker. Explicit
archive-only code can request `load_workload(..., allow_legacy=True)`; that
opt-in does not promote historical quantities to current evidence. Rebuilding
the older aggregate stage requires its raw inputs and does not reproduce the
new telemetry semantics. See [`ARCHIVE_STATUS.md`](ARCHIVE_STATUS.md).

## Lossless storage of large generated results

Generated CSVs larger than 10 MiB are tracked as deterministic gzip archives.
`artifacts/compact_results.json` records the compressed and original hashes,
byte counts, and exact destination paths. Restore them before standalone
experiments or the read-only release audit:

```bash
python code/scripts/restore_compact_artifacts.py
```

The helper verifies every original byte hash and refuses to overwrite an
existing modified result. `code/scripts/run_revision_checks.py` and CI perform
this step automatically. Scientific source code, frozen input identities,
original metrics and result denominators are unchanged by this storage step.
The uncompressed copies stay outside Git; the tracked compressed files retain
the complete results, including earlier diagnostic versions.
