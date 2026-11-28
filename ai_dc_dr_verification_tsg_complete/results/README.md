# Current result index

Authoritative numerical files remain inside their experiments. This directory provides navigation without copying raw inputs or complete result bundles. The [project overview](../README.md) gives current headline metrics; [PROJECT_STRUCTURE.md](../PROJECT_STRUCTURE.md) maps paths and [experiment instructions](../experiments/README.md) contain commands.

| Evidence | Authoritative location | Population or interpretation |
|---|---|---|
| New gate forecasts | Exp38 `results/summary_metrics.csv`, `common_budget_paired_intervals.csv` | All 65 days; common original absolute-risk budgets are explicitly named |
| Common-meter settlement | Exp38 `results/settlement_conditioned/summary_metrics.csv` and paired intervals | Same 65 days, a distinct measurement policy shared by all comparators |
| Conditional task-age curves | Exp38 `results/service_curves/window14/` and `window28/` | Each has 42,083 task IDs and a 6,413-task validation subset; MW bins precede queue/placement |
| Original piecewise-linear (PWL) quotation | Exp37 `results/capacity_results.csv`, `all_offer_results.csv` | 40 capacity cells and 160 offers under the original cost model; analytic exclusions stay in the denominator |
| New curve-to-contract interface | Exp37 `queue_interface/results/` | 24 capacity cells and 48 offers; independent interface identity checks |
| Complete realized-horizon AC | Exp39 `results/ac_cell_results.csv`, `summary_by_domain.csv` | 45,276 certificates in 51,072 declared occurrences; 5,796 unavailable parents |
| Independent AC witnesses | Exp39 `results/independent_verification.json` | All 364 distinct electrical inputs and their saved witnesses |
| Native economic capacity | Exp40 `final_results/capacity_bounds.csv` | Eight method/estimator comparisons, 16 optimal upper/feasible bound solves |
| Current complete-contract admission | Exp40 `final_results/all_contract_results.csv` | 48 quotations; 24 actual strict admissions on one independent day/network condition |
| New-native-Pg AC witnesses | Exp40 `ac_native/planned/results/` and `realized/results/` | 301 unique planning and 70 unique actual inputs, with all declared slot/topology occurrences retained |
| All-offer economic topology table | Exp40 `ac_native/all_offers/all_offer_fixed_topology_values.csv` | 48 × 7 rows and an exact actual-load/Pg identity bridge |
| Current paper cost case | Exp40 `ac_native/all_offers/paper_queue14_fixed_and_half.csv` and slot series | Fixed and predeclared 50% quotation at the same actual worst fixed topology |
| Original matched verification | Exp34 `results/state_v4/` | Original 65-day comparison; validation/extension splits remain explicit |
| Original strict contract population | Exp33 `results/all_contract_cells.csv`, `strict_admission_method_summary.csv` | 200 scheduling cells, with ten strict realized admissions |
| Fixed-profile RTS-24 transfer | Exp35 `results/final/transfer_results.csv` | 200 declared cells; 96 evaluable |
| Planned peak-snapshot AC | Exp36 `results/planned_reactive/` | 4,480/5,040 certified; separate from full realized-horizon AC |

Here `ExpNN` identifies the unique `experiments/expNN_*` directory. The current publication tables are generated from these experiment-owned files and bound by `paper/figures/revision_artifact_sources.json`.

## Read the status fields together

A positive optimized quantity, a feasible integer schedule, accuracy/risk admission, strict measured-label contract admission, and an AC witness answer different questions. Exp37's `admitted_capacity_mwh` concerns its specified ex-ante capacity screens; `strict_complete_contract_admitted` also requires the independent completion, quantity and full-recovery settlement checks. A zero-service outcome supplies no positive demand-response contract.

Exp40's `strict_native_ac_admitted` intersects all source workload, verification, settlement and operator conditions with the complete fixed-topology native-AC economic margin. Its predeclared 50% conditional-14-day quotation reaches 0.786334 MWh, 70.4% above the fixed request, with minimum margin USD 1.634202. All eight additional largest planning quotations remain as actual nonadmissions. Exp37's older 0.977903 MWh, 111.9% increase and USD 0.368742 margin stay attached to the earlier PWL cost ledger.

Compare prediction methods inside the same information policy and report the actual absolute risk budgets. The selected `SettlementMean`/`SettlementJoint` use 0.75 times the new settlement-pool validation risks; the explicitly named `SettlementCommon*` sensitivity uses the old absolute budgets. Closed-meter nRMSE and F1 describe settlement accuracy. Native GPU MWh, replicated benchmark MWh and currency stay in separate columns.

The common-meter joint F1 is 0.620294. Its 65-day comparison and the executed-cohort F1 of 0.896655 have different populations. F1 > 0.9 and superiority on every comparison metric remain open targets.

Repeated task cohorts, offers, methods, time slots and outages are not independent observed days. Full planning inventories define the denominators, including missing schedules and labels. Earlier numerical records remain under their original result or diagnostic directories; [ARCHIVE_STATUS.md](../ARCHIVE_STATUS.md) identifies the historical Exp1–32 scope.
