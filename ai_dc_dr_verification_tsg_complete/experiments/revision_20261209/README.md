# Current experiment drivers

| Driver | Operation and output |
|---|---|
| `audit_evidence.py` | Full recovered panel hashes, independent AC paths, fixed/spatial closure, paid-risk and paired source-day denominators |
| `task_binding_audit.py` | Optimizer-free block reconstruction, input/baseline identity, reservations, risk rows, physical loads and realized payment parity |
| `conic_audit.py` | Unique-load SOCP cost calculations with persisted multipliers and independent weak-duality evaluation |
| `reconcile_certified_costs.py` | Fresh dual lower costs versus feasible chronological event costs, resource charge and energy payment |
| `credit_calibration.py` | 260 completed-cohort rolling QP/SOCP fits, MSE and direct-overlap objectives on all 65 dates |
| `measured_jobs.py` | Same-task/node timestamp matching, complete-job power integration, all candidate exclusions, one-sided error |
| `check_grouped_coverage.py` | Controlled dependent-date coverage experiment with fixed physical loss bounds; not field validation |
| `matched_market.py` | 390 supplemental native-DC market controls, two one-thread workers, frozen planning before scoring |
| `close_market_witnesses.py` | Registered planning-only closure with the common fixed-site candidate pool, then exact-plan outcome reuse |
| `audit_market_extension.py` | Independent complete-path and stored-dual validation for all strengthened market controls |
| `paired_statistics.py` | Seven-date circular block intervals with paired methods/regimes and full per-cell runtime inventory |

Historical source dates were already examined during development. A chronological label gate is enforced, but these experiments are not labeled an unseen prospective holdout. Direct-overlap variants and unfavorable trade-offs are preserved. The field-study measurement boundary is node/GPU power; the facility rectangle theorem requires externally established component bounds.
