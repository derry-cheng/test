# Implementation and verification interfaces

Reusable modules are in `code/src/aicdr/`; each experiment owns its orchestration and protocols. Current evidence spans Exp33–40. The [experiment guide](../experiments/README.md) holds reconstruction commands, and [project structure](../PROJECT_STRUCTURE.md) identifies authoritative outputs.

| Module | Responsibility |
|---|---|
| `calibration_contract.py` | Source units, causal submission forecasts, authenticated declarations and issuer binding |
| `verification_rebuild.py` | Paired replay, credit metrics, finite validation-risk fitting and paired intervals |
| `state_conditioned.py` | Original conditional workload curves and gate-observation interface |
| `nov29_conditional_queue.py` | Joint duration–power laws, survival conditioning, coupled FCFS prediction and exact marginal service curves |
| `nov29_credit_calibration.py` | Exact positive-part credit graph and fractional overlap objective; records solver certification status |
| `spatial_contract.py` | Integer task destinations/starts, uninterrupted resource occupancy, exact original credit risk, network rows and quantity optimization |
| `nov29_contract.py` | Accuracy-variance exclusion and physical service-capacity bounds under fixed contracts |
| `nov29_value_contract.py` | Native quadratic cost envelopes, exact payout constraints, feasible economic quantities and global quotation upper bounds |
| `optimization.py` | Shared DC dispatch and finite non-islanding N−1 factors |
| `nov29_release.py` | Current saved-evidence, manuscript/source and scientific-outcome audit |
| `revision_release.py` | Retained November 27 audit foundation, imported by the current auditor |
| `data.py` | Historical aggregate loader with corrected minute conversion and explicit legacy-cache handling |

Exp40 owns `native_network.py` for native quadratic preventive dispatch and its primal/dual certificates. Its `ac_native/` adapter consumes the newly frozen generation plans and reuses the unchanged full-horizon physical solver. The original ten-segment dispatcher remains available for the earlier piecewise-linear ledgers. New cost certificates, observed contract margins and aggregate forecast accuracy retain separate output fields.

## Current checks

From the project root:

```bash
python code/scripts/run_revision_checks.py
python code/scripts/run_revision_checks.py --audit-only
```

The helper restores lossless generated inputs, uses the invoking interpreter, limits numerical backends to one thread, and runs the maintained `tests/` and `code/tests/` roots. Its current auditor is `aicdr.nov29_release`. Direct invocation and outcome semantics are described in the [project README](../README.md).

`download_public_inputs.py` restores and hash-verifies source CSVs; `restore_compact_artifacts.py` restores exact result bytes from per-file gzip archives and checked NPZ bundles. `package_nov29_artifacts.py` packages the frozen Exp37–39 storage extension; `package_exp40_artifacts.py` appends its independent native-cost extension while retaining every earlier archive. Their manifests and unit boundaries are documented in [DATA.md](../DATA.md). Experiment-produced metrics and solver witnesses stay outside `code/`.

Historical aggregate modules and `run_all.py` retain their Exp1–32 scope. Tests that intentionally read older workload caches explicitly opt into `allow_legacy=True`. Their checks preserve archive semantics rather than updating the underlying measurements.
