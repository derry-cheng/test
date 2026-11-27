# Exact spatial task contracts

This experiment replaces profile rounding by an explicit destination/start
decision for every admitted task. The scheduling code is in
`code/src/aicdr/spatial_contract.py`; the experiment and independent network
audit remain in this directory. The frozen protocol contains every cohort,
stress setting, method, budget rule and admission test before held-out replay.

## Model and evidence roles

For task \(j\), \(z_{jd\theta}=1\) chooses one destination \(d\) and one
integer start \(\theta\). Its admissible start window ends at
\(D_j-U_j\), where \(U_j\) is the submission-time runtime limit in correctly
converted 15-minute intervals. The model reserves \(g_j\) GPUs throughout
\([\theta,\theta+U_j)\). This reservation guarantees GPU capacity and
completion for every realized runtime bounded by the declared limit, including
runtime values absent from the finite power scenarios. The site power limit is
the reserved GPU capacity times the common 300 W per-GPU envelope. Workloads
that exceed their declarations are counted explicitly in the realized audit.

Each frozen scenario \(s\) supplies a runtime \(R_j^s\le U_j\) and a
slot-average power \(P_j^s\). Every scenario replays the same integer decision,
so its electrical profile is

\[
x_{dt}^s=\sum_{j,\theta}P_j^s z_{jd\theta}
\mathbf{1}\{\theta\le t<\theta+R_j^s\}.
\]

Transfers occupy an explicit origin/destination link during the specified
transmission delay before execution. Link volume limits and GPU reservations
apply throughout the complete recovery horizon. The objective is expected
electricity expenditure plus incremental GPU waiting and migration charges.
All candidate methods receive the same admitted tasks, forecast scenarios,
physical capacity, timing, network, service request and prices.

The frozen point baseline \(\widehat b\), the independently replayed no-event
scenario \(b^{0,s}\), and the returned event profile \(x^s\) have separate
roles. Positive service requires
\(\Delta t\sum_{d,t\in\mathcal E}(b^{0,s}_{dt}-x^s_{dt})\ge Q\)
in every retained scenario. The original false-credit quantity remains

\[
F_s=\Delta t\sum_{d,t\in\mathcal E}
\left[[\widehat b_{dt}-x^s_{dt}]_+
      -[b^{0,s}_{dt}-x^s_{dt}]_+\right]_+.
\]

For cells with \(A=\widehat b-b^{0,s}>0\), its exact integrand is
\(\min(A,[\widehat b-x^s]_+)\). Two binary disjunctions per active cell
represent both kinks exactly. Mean loss and the mean of the largest
\(\lceil(1-\beta)S\rceil\) scenario losses have separate constraints.
Accuracy remains an admission condition on the frozen baseline. Its exact
scenario mean squared error must fit a budget equal to 1.10 times the
validation anchor MSE on the identical event/site domain. Event execution is
never forced to imitate the no-event baseline to manufacture accuracy.

## Frozen data protocol

The job manifest contains submission-time declarations and predictions fitted
using already completed historical labels. Experiments use gates on days 61,
88, 114, 121, 122, 123 and 124. These are retrospective dates from the same
public trace. They do not constitute newly collected intervention telemetry.
Within each site, the protocol samples fixed order statistics of eligible
submissions in the preceding six hours. Membership depends on declarations,
submission order and the fixed gate only. No measured runtime, energy or
outcome determines membership. A missing held-out label causes a reported
coverage gap; no replacement task is selected.

The cohort is a declared admission emulator with dedicated reserved capacity.
Its no-event policy starts the selected pending tasks at the gate at their
origin sites. The original-site reservation is checked against the same GPU
capacity. This controlled queue is distinct from the observed production
scheduler state. Actual per-job durations and reconstructed energies are held
in a separate file and opened only in the scoring stage, after all decisions
have been saved and hashed. Replaying those measurements at a new destination
assumes the recorded job power/duration remains applicable to the common
hardware envelope. It supplies an independent-label counterfactual replay,
not an observed intervention at another site.

Mean and tail risk budgets come from positive baseline errors on the identical
validation cohort policy. Their scale factors are frozen from validation days
40--55. All primary cells use those budgets. An additional predeclared
quarter-budget frontier exposes the effect of a tighter external risk policy.
The data generator uses five equally weighted empirical aggregate scenarios;
all scenario guarantees are finite-set statements. No exchangeability or
unseen-scenario probability guarantee is asserted.

The network benchmark uses 10,000 synchronized replicas of each selected task
group. The factor is fixed across all methods and cells. Native workload MWh
and benchmark MWh are stored separately; this replication does not describe
measured data-center electricity consumption. Power scenarios are capped by
the declared envelope, and resource occupancy is recorded in native task-group
units with the corresponding replication interpretation.

## Matched comparisons and network valuation

The joint method solves the complete spatial integer contract. The temporal
method fixes destinations while retaining all other constraints. The cost
ablation permits spatial decisions and the same positive service, capacity
and network constraints, but omits verification risk. The relax/project
comparator solves a fractional task assignment with exact risk cells, then
solves an integer minimum-L1 projection with the same service and physical
constraints. Projection is an exact optimization problem with a positive
absolute-error objective; its resulting risk is independently recomputed.
Mean-only and tail-only risk ablations are also run on all three original
dates under both network conditions.

The normal and congested PYPOWER case9 conditions use frozen branch ratings.
Every finite non-islanding line outage participates in the network rows. The
integer model uses an explicit affine generation participation policy based
on the background dispatch and generator headroom. The saved event profile
then passes to a separate optimal N-1 economic dispatch for valuation. The
audit never solves another workload problem. Both event and rebound slots are
included through the latest declared deadline; realized overruns extend the
scoring horizon and remain marked as contract violations. Islanding outages
are counted and excluded from this connected-network DC model.

The output separates signed generation savings, non-electric waiting and
migration cost, payment, payer net value, operator net value, and social
surplus. The conservative contract margin subtracts both non-electric cost
and payment from signed generation savings; it is not labeled social welfare.
Operator electricity-bill savings use the same frozen locational prices.
No positive economic admission is inferred from event-only savings.

## Reproduction

The calibration export in Experiment 34 must be complete before planning.
Use a fresh output directory for every change to code or protocol. Existing
frozen decisions are never silently overwritten.

```bash
env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  python experiments/exp33_spatial_contract/run.py --stage plan
env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  python experiments/exp33_spatial_contract/run.py --stage score
env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  PYTHONPATH=code/src:vendor python -m pytest -q tests/test_spatial_contract.py
```

The planner prints completed-cell percentages and saves the scalar table after
each solve. Every MILP uses one solver thread and a 60-second limit. Scoring
reuses exact dispatch solutions for repeated load vectors. Saved trajectories
carry the discrete destination/start decisions, both reference profiles,
scenario inputs and resource envelopes. All infeasible cells, timeouts,
accuracy rejections, missing labels and adverse network values remain in the
tables. The tests compare the integer optimum with independent complete
enumeration, cover both verification-loss kinks, and check transfer, network,
runtime reservation, carry-in occupancy and energy-conservation failures.

## Completed extensions and authoritative tables

The complete run now contains 200 retained cells: the original 100-cell
protocol, a 24-cell declared-size extension, 60 common-estimator closing
contracts, and 16 common-population 32/64-task cells. The closing contract
uses a declared 60-second shutdown allowance, computed from raw minute limits
before rounding, and includes a separate strict seconds-level measurement
check. Both v4 estimators share the core validation accuracy/risk anchor.
These amendments retain every earlier result and do not modify its decisions.

`results/all_contract_cells.csv` is the complete cross-protocol cell index.
`results/settlement_three_stage_cells.csv` and the corresponding scenario table
separate uncapped payment, frozen-reference intersection, and the procured
quantity cap. They retain all original uncapped errors and use no true
counterfactual in payment. The exact service upper bound and the fixed-accuracy
empty-domain certificates are in `results/service_capacity_upper_bound.*` and
`results/capacity_quote/`. Runtime logs are under `results/logs/`.

The original incremental scorer omitted final infeasible rows when its last
loop iterations had no trajectory. The independent settlement audit restores
those rows by a left join to the immutable planning table and records their
provenance. Existing hashed scoring artifacts remain unchanged. The complete
tables, rather than the older incremental files, define all denominators.

`reports/reconstruction_findings.md` explains the mathematical contracts,
strict closure counts, measured results, scale limits, and remaining evidence
gaps. In particular, the 200-cell index is not a sample of 200 independent
dates, and solver feasibility alone is not reported as full contract admission.
