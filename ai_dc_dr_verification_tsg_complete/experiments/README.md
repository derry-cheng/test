# Experiment inventory and reconstruction

Experiments **33–40** supply the current manuscript. Experiments **1–32** retain the historical aggregate study. Use the [project overview](../README.md) for headline findings and [result index](../results/README.md) for authoritative tables and denominators.

## Check saved evidence

From the project root:

```bash
python code/scripts/run_revision_checks.py --audit-only
```

Omit `--audit-only` to run both maintained test roots as well. The current auditor is `aicdr.nov29_release`; it reads saved evidence and manuscript sources without retraining, solving experiments or compiling LaTeX.

The helper restores the published storage package automatically. Before running a direct experiment reader or verifier, use `python code/scripts/restore_compact_artifacts.py`. Its manifest covers 22 gzip-compressed CSVs and three deterministic NPZ bundles under `artifacts/nov29/`. All 510 bundled witnesses and every CSV return to their original paths with exact bytes and hashes; existing matching files are reused.

## Dependency order

Exp34 builds corrected declarations and independent paired outcomes. Exp33 constructs and scores executable contracts. Exp35 and Exp36 consume those fixed schedules. Exp38 consumes Exp34's compact records and exports conditional task-age curves; Exp37 uses the original contracts and, in a distinct interface protocol, those new curves. Exp39 extends the original closing schedules to every saved realized event/recovery interval. Exp40 integrates native quadratic economic value into the original task/risk/quantity constraints, then exports new generation plans for independent planning and actual AC certification.

Run reconstruction in an isolated working copy while retaining published evidence. Several drivers reject an existing frozen output domain. Only documented flags are supported; these drivers do not share a universal `--force` or `--output` interface. Set BLAS/OpenMP threads to one and keep total concurrent workers at or below 20.

### Exp38: conditional queues and two information policies

The checked-in Exp34 manifests, gate observations, fitted point forecasts and scoring arrays are sufficient. Raw MIT CSVs are needed only when rebuilding Exp34 itself.

```bash
python experiments/exp38_conditional_queue/run.py
python experiments/exp38_conditional_queue/settlement_conditioned.py
python experiments/exp38_conditional_queue/export_service_curves.py
python experiments/exp38_conditional_queue/summarize.py
python experiments/exp38_conditional_queue/finalize.py
```

The queue runner uses four single-thread workers, the marginal-curve exporter two. The first command retains all gate-domain candidates and chooses the history window from validation MSE. The second evaluates a separate common-meter settlement policy and gives every comparator the same additional meter information. Every result retains the original 65-day evaluation population; the four-day extension remains separate.

The optional `fit_credit.py` performs the additional exact gate-domain fractional-objective attempt. Its recorded time-limited outcomes remain under `diagnostics/gate_credit_optimization/` and supply no selected forecast. `finalize.py` captures current source/input/output hashes after a reconstruction. Use the published finalization record for verification; rewriting it creates a new retrospective record rather than validating the old one.

### Exp37: original piecewise-linear quotation and task-curve interface

The original quotation study retains the previous task identities, five planning scenarios, accuracy budget and mean/tail-risk budgets:

```bash
python experiments/exp37_capacity_quotation/run.py --stage plan
python experiments/exp37_capacity_quotation/run.py --stage score
python experiments/exp37_capacity_quotation/joint_scenario_diagnostic.py
python experiments/exp37_capacity_quotation/audit.py
```

There are 40 capacity cells and 160 offer cells; 16 larger-cohort capacity cells have an analytic accuracy-domain exclusion. The independent audit also repeats capacity solves, so it is a reconstruction check rather than the lightweight release audit.

After the Exp38 service curves exist, the separately frozen execution interface uses:

```bash
python experiments/exp37_capacity_quotation/run_queue_interface.py --stage plan
python experiments/exp37_capacity_quotation/run_queue_interface.py --stage score
```

This interface retains 24 capacity cells and 48 offers. Task-age curves are placed at the contract's stated reference starts; the aggregate FCFS forecast and common-meter settlement output keep their original meanings. Capacity certification and strict complete-contract admission are reported separately. Planners use one solver thread and freeze all decisions before realized-label scoring.

The original 0.977903 MWh, 111.9% quantity increase and USD 0.368742 margin
retain this experiment's ten-segment piecewise-linear generation-cost basis.
Exp40 supplies the current native-cost optimization and economic admission.

### Exp39: complete realized-horizon AC

```bash
python experiments/exp39_full_horizon_ac/run.py --stage freeze
python experiments/exp39_full_horizon_ac/run.py --stage solve --workers 2
python experiments/exp39_full_horizon_ac/run.py --stage verify
```

The domain retains both roles, every saved event/recovery slot, intact operation and all six connected line outages for the original 36 parent cells. Exact input hashing reduces 51,072 declared occurrences to 364 distinct electrical inputs. The verifier checks saved voltages, generation, original limits, fixed non-reference active dispatch and nodal balances. The five-scenario planned AC layer remains the Exp36 peak-snapshot domain.

### Exp40: native-cost quantity and new generation plans

The [experiment README](exp40_exact_value_contract/README.md) describes the
cost certificates and information chronology. Its [AC guide](exp40_exact_value_contract/ac_native/README.md)
defines the complete physical and economic domain. In an isolated
reconstruction checkout, plan the four suites and bind all forty decisions:

```bash
python experiments/exp40_exact_value_contract/run.py --stage plan --suite closing_core
python experiments/exp40_exact_value_contract/run.py --stage plan --suite closing_joint
python experiments/exp40_exact_value_contract/run.py --stage plan --suite closing_queue14
python experiments/exp40_exact_value_contract/run.py --stage plan --suite closing_queue28
python experiments/exp40_exact_value_contract/run.py --stage freeze
python experiments/exp40_exact_value_contract/export_planning_ac.py
```

Run `ac_native/run.py` with `--layer planned` in the order `freeze`, `solve`,
`verify`, `value`. The freeze command requires
`--source-manifest experiments/exp40_exact_value_contract/planning_ac_quotation/dispatch_inputs_frozen.json`.
Then `freeze_ac_quotes.py` freezes all eight additional quantities, and
`score.py` evaluates all 48 using the separately recorded actual ledger.
Repeat the AC stages with `--layer realized` and
`--source-manifest experiments/exp40_exact_value_contract/scoring/actual_dispatch_inputs_frozen.json`.
Finally run `finalize_score.py`, followed by `ac_native/extend_offer_values.py`.
All named scripts are under `experiments/exp40_exact_value_contract/`.
Planning uses one solver thread per process; AC solving permits at most
two single-thread workers. Generated verification records belong to the
new reconstruction, preserving the published freeze.

All 16 capacity-bound solves across eight comparisons are retained. Of the
48 quantities, 24 pass complete actual admission on one independent
day/network condition; the eight additional largest planning quotations
have zero actual complete admissions. The predeclared 50% conditional-
14-day quotation increases purchased service to 0.786334 MWh, 70.4% above
the fixed request, at a USD 1.634202 minimum native-AC margin. The same
condition yields uncapped executed-cohort F1 of 0.896655. Aggregate
common-meter F1 remains 0.620294, and its broader performance targets
retain the status in Exp38.

## Foundation experiments 33–36

Restore and hash-check public source CSVs with `python code/scripts/download_public_inputs.py` before rebuilding calibration. Exp34's no-argument drivers run in this order:

```bash
python experiments/exp34_independent_verification/calibrate.py
python experiments/exp34_independent_verification/online_calibration.py
python experiments/exp34_independent_verification/paired_replay.py
python experiments/exp34_independent_verification/state_conditioned_replay.py
```

Exp33's original contract uses `run.py --stage plan`, then `--stage score`, then `settlement_admission.py`. Its scale extension uses `run_scale.py` with the same two stages and the settlement audit's documented `--output`. The closing core/joint variants use `run_variant.py --stage plan`, `score_variants.py --stage score`, then `--stage audit`. `capacity_upper_bound.py`, `capacity_quote.py` and `ledger_stages.py` create the complete original indexes. All paths are under `experiments/exp33_spatial_contract/`.

Exp35's fixed-profile transfer is `python experiments/exp35_network_transfer/run.py`.

Exp36 uses `run.py --stage freeze --layer planned`, then `run.py --stage solve --layer planned --workers 2`; repeat both for `--layer realized`. Run `reactive_recourse.py --layer planned --workers 2` and the corresponding realized layer, followed by `verify.py`. All three drivers are under `experiments/exp36_current_ac/`. Their [experiment README](exp36_current_ac/README.md) defines the physical and information boundaries.

## Historical and storage boundaries

`run_all.py`/`run_all.sh` numerical stages reproduce Experiments 1–32. Their older aggregate caches and risk certificates retain their original scope. `artifacts/compact_results.json` preserves the complete storage mapping, including the original 14 CSV entries, four Exp38/39 CSVs, four Exp40 CSVs and every bundled NPZ. Packaging changes file transport only; all declared method, cohort, diagnostic and contingency rows remain available. The current byte-for-byte restoration audit is `reports/reproducibility/nov29_exp40_storage_roundtrip.json`.
