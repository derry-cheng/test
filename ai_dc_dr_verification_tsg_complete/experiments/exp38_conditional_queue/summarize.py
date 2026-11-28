#!/usr/bin/env python3
from pathlib import Path
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import sys,json
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'code/src'))
from aicdr.verification_rebuild import paired_bootstrap_intervals
EXP=Path(__file__).resolve().parent;R=EXP/'results'
gate=pd.read_csv(R/'summary_metrics.csv');closed=pd.read_csv(R/'settlement_conditioned/summary_metrics.csv')
daily=pd.read_csv(R/'daily_metrics.csv')
ci=paired_bootstrap_intervals(daily,'QueueCommonJoint',['QueueCommonMean','Previous_Joint_0.75','Previous_TotalOnly_0.75','Previous_MeterPersistence','ConditionalQueue28']);ci.to_csv(R/'common_budget_paired_intervals.csv',index=False)
cci=pd.read_csv(R/'settlement_conditioned/SettlementJoint_paired_intervals.csv')
def markdown(df):
 lines=['| '+' | '.join(df.columns)+' |','| '+' | '.join(['---']*len(df.columns))+' |']
 for row in df.itertuples(index=False,name=None):
  values=[str(v) if isinstance(v,str) else format(v,'.8f') for v in row]
  lines.append('| '+' | '.join(values)+' |')
 return '\n'.join(lines)

def table(df,names):
 d=df[(df.split=='evaluation_retrospective')&df.method.isin(names)].set_index('method').loc[names].reset_index()
 d=d[['method','nrmse','f1','mean_false_credit_mwh','tail90_false_credit_mwh','mean_under_credit_mwh']]
 return markdown(d)
def intervals(df,comparator):
 d=df[(df.comparator==comparator)&df.bootstrap_scheme.str.startswith('moving')][['metric','difference','ci95_low','ci95_high']]
 return markdown(d)
text=r'''# Experiment38: causal queue reconstruction and settlement conditioning

## Population, selection and information

The study preserves all65 main evaluation days and all original paired no-event/event arrays. The65 dates are retrospective: the repository had already used them in previous revisions. Source-level unit and power reconstruction assumptions are unchanged. Validation uses16 preceding days, and the four-day extension is separate.

The four gate-causal candidates are an empirical service distribution, a duration-residual distribution, and conditional joint duration–power forests using14 or28 days of completed history. Their sampled service times are integrated through a coupled FCFS queue. Signed resource reservation remains a hard execution restriction; a reservation upper bound is no longer interpreted as an expected resource-release time. All methods receive the same observed active status, elapsed service, active power, pending identities, releases and224-GPU regional capacity.

Only validation MSE selects the history window. The gate-domain selection is28 days; the common-meter settlement-domain selection is14 days. These are different forecast targets and distinct information domains. All candidates are reported, including the14-day gate candidate that happens to score better on the65 evaluation dates. It is not substituted for the selected28-day gate model.

## Gate-domain results

The common-budget comparison reuses the exact absolute mean and tail budgets of the original state-v4 Joint0.75 fit. The enlarged-pool factor0.5/0.75/1.0 sensitivity remains in the full result table and is not conflated with the common-budget test.

GATE_TABLE

Paired65-day differences for QueueCommonJoint minus the original state-v4 joint method, with2000 seven-day moving-block replicates:

GATE_INTERVALS

These results improve credit overlap for the selected gate calibration but do not establish simultaneous superiority in false-credit risk. No gate-domain F1 above0.9 is supported.

## Common-meter settlement identity and results

At the event gate, let C be the locked cohort already running and N the tasks whose starts are deferred. The fixed event policy pauses all new starts and leaves C unchanged in both arms. Its measured event power is therefore m=c_met, while the no-event counterfactual is b0=c_met+d0. With a gate-causal prediction d_hat of the pending cohort, use b_hat_settle=c_met+d_hat. Then the original uncapped credit is [b_hat_settle−m]+=[d_hat]+ and its false-credit loss is [[d_hat]+−[d0]+]+. This removes the nonresponsive cohort's prediction error without substituting paired no-event truth into settlement.

All comparators receive the same c_met. Pending future durations, powers and no-event start times remain unavailable to their predictors. Independent execution audit confirms6233 gate-active task starts are identical between arms and4484 pending tasks do not start during the event. The public record is a constant-power workload replay, so the identity establishes this benchmark interface; a field implementation requires a meter and immutable identities for the same nonresponsive cohort.

CLOSED_TABLE

SettlementJoint minus SettlementMean, using the same uncertainty calculation:

CLOSED_INTERVALS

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
'''
text=text.replace('GATE_TABLE',table(gate,['Previous_Joint_0.75','Previous_TotalOnly_0.75','Previous_MeterPersistence','ConditionalQueue14','ConditionalQueue28','QueueCommonMean','QueueCommonJoint']))
text=text.replace('GATE_INTERVALS',intervals(ci,'Previous_Joint_0.75'))
text=text.replace('CLOSED_TABLE',table(closed,['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28','SettlementProjection','SettlementMean','SettlementJoint','SettlementF1Joint']))
text=text.replace('CLOSED_INTERVALS',intervals(cci,'SettlementMean'))
(EXP/'RESULTS.md').write_text(text)
print('Wrote complete experiment report and primary common-budget intervals.')
