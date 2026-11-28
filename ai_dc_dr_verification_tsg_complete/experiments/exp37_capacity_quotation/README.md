# Exact capacity quotation and accuracy-domain certificates

The experiment makes the procured quantity a decision subject to the existing
workload contract. All task identities, deadlines, runtime reservations,
original mean/tail credit limits, accuracy budgets, network rows, reference
estimators and five power scenarios are inherited unchanged. It adds a
max–min quantity problem and a closed-form accuracy screen. The current
protocol is version 2; version 1 is retained only under `diagnostics/` because
the independent review requested frozen capacity trajectories and a distinct
`proven_infeasible` solver-status label.

## Capacity and admission have separate meanings

For a fixed accepted task set and baseline, the quantity problem is

\[
q^\star=\max_{z,q\ge0}q,\qquad Q^\omega(z)\ge q\quad\forall\omega,
\]

with the original assignment, uninterrupted-runtime, resource, transfer,
network and exact false-credit rows. The returned binary trajectory and
solver upper bound form a capacity certificate. A second cost minimization
uses a committed fraction of the same spatial capacity, so fixed-site and
spatial methods face identical offered quantities. The 25%, 50% and 75%
points are a declared experimental frontier; they are not fitted to the
realized ledger. The original request of 10% of the smallest scenario's
reference energy remains a matched control.

The scalar `admitted_capacity_mwh` applies the frozen-baseline accuracy and
workload/risk screens only. Full economic and meter settlement are subsequent
requirements, captured by `strict_complete_contract_admitted`. In particular,
an optimal physical capacity with an inaccurate frozen reference still has
zero `admitted_capacity_mwh`. A zero quantity supplies no positive-service
contract.

## A baseline-independent accuracy screen

Let \(\bar b=S^{-1}\sum_s b^s\), and average over the fixed event cells
\(\mathcal A\). For every common reference \(\widehat b\),

\[
\frac{1}{S|\mathcal A|}\sum_{s,a}(\widehat b_a-b_a^s)^2
=\frac{1}{|\mathcal A|}\sum_a(\widehat b_a-\bar b_a)^2
+\frac{1}{S|\mathcal A|}\sum_{s,a}(b_a^s-\bar b_a)^2.
\]

The last term is the minimum possible scenario MSE. If it exceeds the
original accuracy budget, all common baselines and all service quotations
are excluded. The centroid attains this statistical minimum; it is not an
executable task profile or a guarantee of future measurement accuracy.
This screen prevents unsuccessful mixed-integer searches whose cause is a
fixed statistical contract conflict.

## Evidence and reproduction

`results/capacity_results.csv` retains all 40 capacity cells. Twenty-four
invoke the solver; 16 larger-cohort cells receive an all-baseline empty-domain
certificate. `results/all_offer_results.csv` retains all 160 paired offers,
including 64 screened larger-cohort offers. Each suite freezes the full
discrete maximum-capacity witness under `capacity_trajectories/`, the offered
schedules under `trajectories/`, their hashes and the exact planning table
before any realized scoring label is read.

The scorer then replays the unchanged schedule on the separate task labels,
checks original uncapped credit and accuracy, evaluates complete-cycle N–1
dispatch, applies the previously declared payment ceiling, and checks raw
runtime plus the original 60-second closing allowance. `audit.py` independently
reconstructs saved trajectories and repeats the capacity solve against its
recorded optimum and dual bound. It also verifies that all 6,413 calibration
labels completed before the day-56 freeze.

The paired-scenario diagnostic preserves all 16 actual same-day energy/runtime
residual pairs. It tests the original five marginal-quantile construction
without assuming independent task errors or choosing favorable residuals.
Its leave-one-day-out coverage is a diagnostic with 16 observations, not an
out-of-sample coverage guarantee. The unchanged 32/64-task accuracy budgets
remain binding under that alternative, so it launches no unnecessary MILP.

Run from the project root in a fresh output location:

```bash
python experiments/exp37_capacity_quotation/run.py --stage plan
python experiments/exp37_capacity_quotation/run.py --stage score
python experiments/exp37_capacity_quotation/joint_scenario_diagnostic.py
python experiments/exp37_capacity_quotation/audit.py
PYTHONPATH=code/src:vendor python -m pytest -q tests/test_nov29_contract.py tests/test_spatial_contract.py
```

The planners use one solver thread. No source-budget value, original result,
scoring label or accepted task identity is changed by this experiment.
