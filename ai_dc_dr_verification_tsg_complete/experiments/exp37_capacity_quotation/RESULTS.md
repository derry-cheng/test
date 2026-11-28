# Exact quantity quotation: verified results

Date: 29 November 2026. Protocol: `exact-capacity-quotation-20261129-v2`.
The complete numerical tables and frozen witnesses are under `results/`.

## Scope and denominators

The capacity panel has 40 cells. Twenty-four small-cohort cells invoke the
exact max–min MILP: 20 reach proven optima and four are proven infeasible.
The remaining 16 method/network/estimator cells for 32 and 64 tasks are
excluded by a baseline-independent accuracy certificate before a solver is
called. Of the 20 optimal capacities, four use the day-61 joint reference
whose fixed MSE exceeds its unchanged budget; their accuracy-admitted
capacity is zero.

The offer panel retains 160 cells. Ninety-six cross two estimators, three
dates, two network regimes, two scheduling methods and four procurement
rules. Sixty-four retain the corresponding larger-cohort screened cells.
Sixty-four offered schedules are feasible integer solutions. Eight offers
pass the complete original planning and realized contract, including raw
seconds-level resource closure, uncapped credit, exact accuracy, all-outage
DC dispatch, full-cycle economics and capped-meter procurement. Those eight
offers share **one independent day/network condition: nominal day 114**.
Their multiplicity comes from estimator, scheduling method and procurement
rule, which remain paired comparisons.

## Quantitative findings

| Quantity | Matched comparison | Result |
|---|---|---:|
| Maximum robust service, joint reference, nominal day 88 | Spatial / fixed site | 0.588411 / 0.441308 MWh |
| Spatial capacity increase in that comparison | Same workload, scenarios, risk and network constraints | 33.33% |
| Strictly admitted procurement, nominal day 114 | Fixed 10%-reference / 25%-capacity rule | 0.461483 / 0.977903 MWh |
| Admitted procurement increase | Same returned workload execution | 111.90% |
| Realized delivered response in that admitted comparison | Both procurement rules | 2.789898 MWh |
| Realized energy payment | Fixed request / capacity rule | 4.614830 / 9.779030 USD |
| Realized conservative contract margin | Fixed request / capacity rule | 5.532941 / 0.368742 USD |
| Capacity MILP time | All 24 invoked cells | 9.552 s total; 1.271 s maximum |
| Cost-minimization time | All invoked offer cells | 29.519 s total; 1.170 s maximum |

The capacity optimum and its dual bound agree in all 20 optimal cells. The
independent reconstruction of the frozen capacity witnesses has maximum
certificate residual \(1.78\times10^{-15}\) MWh. Capacity identifies the
service domain under the workload and planning constraints; complete
economic admission is established by the separate eight-offer count above.

The nominal day-88 spatial capacity exceeds the fixed-site optimum through
the permitted destination decisions under the same original credit limits.
On congested days 88 and 114, the spatial program returns a positive
capacity and the fixed-site program is infeasible. The nominal day-114
procurement comparison demonstrates that a fixed percentage of baseline
energy can underuse an executable contract's payable service. The larger
payment consumes part of the payer's conservative margin, which remains
positive in the independently replayed event.

## Baseline-independent accuracy certificates

For a common event reference, the exact scenario MSE decomposes into the
squared distance from the scenario centroid plus scenario variance. This
gives a stronger certificate than checking one proposed predictor.

| Native tasks | Original five-scenario minimum MSE | Unchanged budget | Floor / budget |
|---:|---:|---:|---:|
| 32 | 0.846753 MW² | 0.186004 MW² | 4.55 |
| 64 | 0.889052 MW² | 0.070330 MW² | 12.64 |

Every common baseline exceeds these original budgets, including a freely
selected statistical reference. The certificate applies to both existing
estimators and both network regimes. Scheduling, a smaller procurement
quantity or additional runtime cannot remove this fixed accuracy conflict.
The quoted larger-cohort capacity is therefore zero after contract screening;
the separate relaxed physical service bounds remain available as diagnostics.

## Same-day paired-scenario diagnostic

The original five scenarios pair marginal energy and runtime quantiles.
The underlying 16 validation days have empirical energy/runtime correlation
0.787474. The diagnostic instead retains all 16 observed **same-day pairs**,
which preserves this observed relationship and the common daily shock. It
uses the same predictions, tasks, nameplate bounds and original accuracy
budgets, with no independent-task sampling or favorable scenario selection.

| Native tasks | Sixteen-pair minimum MSE | Unchanged budget | Floor / budget |
|---:|---:|---:|---:|
| 32 | 1.161450 MW² | 0.186004 MW² | 6.24 |
| 64 | 1.238741 MW² | 0.070330 MW² | 17.61 |

The paired data preserve the empty accuracy domain. The obstruction therefore
persists beyond the original five-point marginal construction, and the
diagnostic launches no further mixed-integer solve.

Leave-one-day-out central 90% intervals cover 13/16 energy ratios and 12/16
runtime ratios; their joint rectangular region covers 11/16 pairs. These
small-sample diagnostics do not provide a later-day probability guarantee.
In the matching six-hour admission window, only four validation days contain
at least 32 complete task records and one contains at least 64. This source
therefore provides limited direct evidence for a learned large-cohort
task-dependence structure. A new, narrower scene generator would require
its own validated dependence model and preserved coverage before execution
claims could be extended.

## Independent numerical audit

The audit verifies all frozen table and trajectory hashes, reconstructs
64 offered schedules directly from their saved task destinations, starts,
runtime and power, and reruns all 24 capacity cells. It verifies 20 frozen
maximum-capacity witnesses against their reported service and solver bounds.
The maximum profile residual is zero, full-workload energy residual is
\(1.42\times10^{-14}\) MWh, original false-credit residual is
\(2.22\times10^{-16}\) MWh, and resource-capacity violation is zero.

All 6,413 calibration labels finish before the day-56 freeze: the latest
completion is 26,031,456 seconds and the gate is 26,032,172 seconds.
Reaggregating those labels reproduces the daily residual inputs within
floating-point tolerance. The new algebra and independent-enumeration tests,
together with the existing spatial-contract tests, pass 16/16.

The version-1 diagnostic is retained with its original freezes. Version 2
adds capacity witnesses to the planning freeze and replaces the ambiguous
infeasibility label with the solver's proven status. Budgets, task population,
scenarios, procurement rules and scientific conclusions are unchanged.

Primary numerical records are `capacity_results.csv`,
`all_offer_results.csv`, `accuracy_domain_certificates.csv`,
`joint_scenario_diagnostic/paired_scenario_accuracy_certificates.csv`, and
`independent_audit/summary.json` within `results/`.
