# R7 executable research protocols

Run from the project root through `run_revision.sh`. Existing frozen results must be preserved when reproducing: extract a second project copy. BLAS/OpenMP/HiGHS are single-threaded and at most two numerical workers are used.

| Command | New work | Frozen output |
|---|---|---|
| `meter` | 42 minimum-cost observation designs; all seven mixed four-job cohorts | `results/revision_r7/meter_design/` |
| `joint` | 168 scenario/topology/radius conditions, 336 trajectories; independent primal/dual checks | `robust_reserve/`, `joint_verification/` |
| `prediction` | 138 rolling constrained fractional fits on 69 dates | `fractional_forecast/` |
| `accounting` | All commitment ledgers, unresolved completion bounds, incremental prepositioning costs | `accounting/` |
| `scale` | Nine matched 60-second master variants and three time-sliced variants | `scaling/`, `scaling_slice/` |
| `measured` | 28 jobs times three power representations, with fresh point-AC trajectories | `measured_replay/` |

`scale` resumes an existing JSON case and `measured` resumes an existing per-job electrical result. For fresh scale work in the reproduction copy, remove only the `scaling` and `scaling_slice` output directories before invoking `scale`. For fresh measured work, retain its frozen job protocol but remove only its `electrical` subdirectory before invoking `measured`. Other commands regenerate their own outputs. None of these cleanup steps should be applied to the original release evidence.

`verify_joint.py` solves and saves reference relaxation duals as part of the independent research check. In contrast, `code/scripts/verify_r7.py` invokes no optimizer and re-evaluates the saved meter, fixed-point and conic inequalities. Use the latter for release verification.

The integer solver has one post-run safety correction: unresolved policy evaluations retain their assignment and upper bound in verified enumeration. All 12 recorded runs had zero such unresolved assignments. The exact at-run solver source is retained under `reports/revision_r7/source_snapshots/`; its hash matches the frozen protocols. New runs use the guarded source.

Metric names remain separate: chronological credit overlap F1, meter-certified physical energy fraction, policy-domain feasible value, and risk upper bounds refer to different targets. Final result tables retain the earlier separated formulation and all new controls; no measured condition is removed based on its outcome.
