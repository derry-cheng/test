# Experiment38: causal queue reconstruction and settlement conditioning

## Population, selection and information

The study preserves all65 main evaluation days and all original paired no-event/event arrays. The65 dates are retrospective: the repository had already used them in previous revisions. Source-level unit and power reconstruction assumptions are unchanged. Validation uses16 preceding days, and the four-day extension is separate.

The four gate-causal candidates are an empirical service distribution, a duration-residual distribution, and conditional joint duration–power forests using14 or28 days of completed history. Their sampled service times are integrated through a coupled FCFS queue. Signed resource reservation remains a hard execution restriction; a reservation upper bound is no longer interpreted as an expected resource-release time. All methods receive the same observed active status, elapsed service, active power, pending identities, releases and224-GPU regional capacity.

Only validation MSE selects the history window. The gate-domain selection is28 days; the common-meter settlement-domain selection is14 days. These are different forecast targets and distinct information domains. All candidates are reported, including the14-day gate candidate that happens to score better on the65 evaluation dates. It is not substituted for the selected28-day gate model.

## Gate-domain results

The common-budget comparison reuses the exact absolute mean and tail budgets of the original state-v4 Joint0.75 fit. The enlarged-pool factor0.5/0.75/1.0 sensitivity remains in the full result table and is not conflated with the common-budget test.

| method | nrmse | f1 | mean_false_credit_mwh | tail90_false_credit_mwh | mean_under_credit_mwh |
| --- | --- | --- | --- | --- | --- |
| Previous_Joint_0.75 | 0.22074873 | 0.37460331 | 0.00057340 | 0.00411806 | 0.00062598 |
| Previous_TotalOnly_0.75 | 0.20431133 | 0.39477135 | 0.00061199 | 0.00409891 | 0.00059239 |
| Previous_MeterPersistence | 0.23944309 | 0.48047186 | 0.00142977 | 0.00695086 | 0.00022158 |
| ConditionalQueue14 | 0.18872245 | 0.48222676 | 0.00083149 | 0.00482370 | 0.00040799 |
| ConditionalQueue28 | 0.20695176 | 0.46057917 | 0.00086267 | 0.00510996 | 0.00043232 |
| QueueCommonMean | 0.20505687 | 0.40740835 | 0.00064908 | 0.00430614 | 0.00056711 |
| QueueCommonJoint | 0.20698901 | 0.40817635 | 0.00065213 | 0.00434953 | 0.00056534 |

Paired65-day differences for QueueCommonJoint minus the original state-v4 joint method, with2000 seven-day moving-block replicates:

| metric | difference | ci95_low | ci95_high |
| --- | --- | --- | --- |
| false_credit_mwh | 0.00007873 | -0.00004441 | 0.00023739 |
| under_credit_mwh | -0.00006064 | -0.00014309 | 0.00001779 |
| f1 | 0.03357304 | -0.02714129 | 0.10615197 |
| nrmse | -0.01375971 | -0.03599818 | 0.01986581 |
| tail90_false_credit_mwh | 0.00023147 | -0.00065702 | 0.00131073 |

These results improve credit overlap for the selected gate calibration but do not establish simultaneous superiority in false-credit risk. No gate-domain F1 above0.9 is supported.

## Common-meter settlement identity and results

At the event gate, let C be the locked cohort already running and N the tasks whose starts are deferred. The fixed event policy pauses all new starts and leaves C unchanged in both arms. Its measured event power is therefore m=c_met, while the no-event counterfactual is b0=c_met+d0. With a gate-causal prediction d_hat of the pending cohort, use b_hat_settle=c_met+d_hat. Then the original uncapped credit is [b_hat_settle−m]+=[d_hat]+ and its false-credit loss is [[d_hat]+−[d0]+]+. This removes the nonresponsive cohort's prediction error without substituting paired no-event truth into settlement.

All comparators receive the same c_met. Pending future durations, powers and no-event start times remain unavailable to their predictors. Independent execution audit confirms6233 gate-active task starts are identical between arms and4484 pending tasks do not start during the event. The public record is a constant-power workload replay, so the identity establishes this benchmark interface; a field implementation requires a meter and immutable identities for the same nonresponsive cohort.

| method | nrmse | f1 | mean_false_credit_mwh | tail90_false_credit_mwh | mean_under_credit_mwh |
| --- | --- | --- | --- | --- | --- |
| EmpiricalQueue14 | 0.14597292 | 0.56356319 | 0.00046714 | 0.00318681 | 0.00041539 |
| ResidualQueue14 | 0.14109448 | 0.58275403 | 0.00046602 | 0.00299438 | 0.00038846 |
| ConditionalQueue14 | 0.13858883 | 0.62872986 | 0.00059437 | 0.00373488 | 0.00026096 |
| ConditionalQueue28 | 0.16559650 | 0.60360048 | 0.00064229 | 0.00415550 | 0.00028170 |
| SettlementProjection | 0.13802988 | 0.62718342 | 0.00058653 | 0.00368919 | 0.00026713 |
| SettlementMean | 0.13686184 | 0.62134441 | 0.00056068 | 0.00353627 | 0.00028848 |
| SettlementJoint | 0.13677908 | 0.62029389 | 0.00055669 | 0.00351215 | 0.00029198 |
| SettlementF1Joint | 0.13677908 | 0.62029389 | 0.00055669 | 0.00351215 | 0.00029198 |

SettlementJoint minus SettlementMean, using the same uncertainty calculation:

| metric | difference | ci95_low | ci95_high |
| --- | --- | --- | --- |
| false_credit_mwh | -0.00000399 | -0.00000836 | 0.00000146 |
| under_credit_mwh | 0.00000350 | 0.00000103 | 0.00000574 |
| f1 | -0.00105053 | -0.00229816 | 0.00027781 |
| nrmse | -0.00008276 | -0.00134130 | 0.00096591 |
| tail90_false_credit_mwh | -0.00002412 | -0.00005677 | 0.00001831 |

The tail difference is small and its interval includes zero. The admission-conditioned measurement interface improves credit estimation, while the additional tail constraint still lacks a demonstrated broad statistical advantage over its mean-only ablation. The original C2 target remains open to that extent. The reported0.6203 F1 belongs to common-meter settlement and must never be presented as a gate-time forecast score.

## Exact credit-objective optimization

A separate globally defined fractional objective maximizes validation energy-overlap F1. Its exact positive-part graph uses binary variables in the gate domain, and Dinkelbach iterations reduce each fractional step to an MILP. Three gate-domain attempts reached the45-second inner-solve limit before global fractional convergence; solver traces and gaps are retained, and no resulting incumbent appears as a selected method. These attempts consume minutes, not a multiday training budget.

In the common-meter domain, every candidate pending profile is nonnegative. The exact fractional problem consequently has linear inner problems. All three variants converge with recorded zero inner optimality gaps and negligible positive-part/constraint residuals. Under the same mean and joint budgets, they return the same feasible solution as the MSE calibration, so no additional F1 advantage is claimed for changing the objective.

## Task-level execution interface

Each of the14/28-day conditional service laws also has an exact, non-Monte-Carlo marginal export. Within every forest leaf, integrate the product of per-GPU power and occupied fraction in each of eight15-minute bins, average across trees, multiply by requested GPUs, and retain the signed runtime envelope. Each file contains42083 distinct task IDs and a6413-task validation subset. All curves are nonnegative, nonincreasing and within300W/GPU. Thirteen completed-label fitting gates and all byte hashes accompany each export.

These curves are indexed by age after job start. They do not include queue waiting, spatial placement or c_met, and they are not numerically identical to the already integrated QueueCommonJoint or SettlementJoint output. The separate Exp37 queue-interface experiment consumes these marginal laws under a new frozen execution protocol. Its scheduling/settlement metrics retain their own cohort denominator.

## Verification and reproducibility

Nine focused tests cover causal feature whitelisting, survival conditioning, exact marginal integration, pre-gate FIFO order with reversed task IDs, shared GPU release, common-meter cancellation, the fractional solver against exhaustive two-weight search, zero-response denominators and inactive positive-part cells. The current source, actual compact input files, protocols, all forecast/selection/metric files, marginal exports and retained diagnostics are bound in retrospective_finalization.json. Independent audit recomputes all scalar scores from frozen arrays and confirms bitwise preservation of the original truth and meter.

The finite-sample reported tail statistic remains the mean of the largest ceil(0.1N) losses to match the existing comparison. It should be named explicitly in the manuscript; fractional interpolation at exactly90% produces a different statistic when0.1N is nonintegral. All confidence intervals are pointwise paired intervals, and no familywise superiority claim is made.
