# Conditional queue prediction and common-meter settlement

This experiment retains the original public-trace paired outcomes, 16 validation days (40–55), all 65 main evaluation days (56–120), and the separate four-day extension (121–124). The evaluation dates have already appeared in earlier project revisions. Every result is therefore a retrospective comparison.

Two information domains have independent selections and tables. In the **gate domain**, the predictor receives authenticated submission information, forecasts available at that weekly fitting gate, completed historical labels, and currently observed active/pending status, elapsed service and simulated active power. The conditional joint duration–power law is integrated through the complete FCFS queue, so resource release and new admissions are jointly uncertain. In the **settlement domain**, every comparator additionally receives the same measured power of the cohort that was active and locked as nonresponsive at the event gate. This extra information is legitimate only under the explicitly audited admission-pause protocol and is never described as a gate forecast.

The forest models use 64 trees, depth at most 16, minimum leaf size 10, and 128 jointly integrated service scenarios. The 14/28-day history choice uses validation MSE, separately for the two domains. Gate selection is 28 days; settlement selection is 14 days. Both alternatives, the empirical and residual queue baselines, and the original state-v4 results are retained. `QueueCommonMean` and `QueueCommonJoint` use exactly the original state-v4 primary absolute risk budgets. Within the settlement domain, `SettlementCommonMean` and `SettlementCommonJoint` give the analogous common-budget comparison.

## Reproduction

From the project root, with one BLAS/OpenMP thread per process:

```bash
python experiments/exp38_conditional_queue/run.py
python experiments/exp38_conditional_queue/settlement_conditioned.py
python experiments/exp38_conditional_queue/export_service_curves.py
python experiments/exp38_conditional_queue/finalize.py
```

The queue runner uses at most four worker processes; the service-curve exporter uses two. Prediction files and all metrics are in `results/`; source, selection and result hashes are bound by `retrospective_finalization.json`. The finalization is a reproducibility record created after execution. It is not an independent preregistration.

`fit_credit.py` retains an additional exact positive-part MILP/Dinkelbach attempt in `diagnostics/gate_credit_optimization/`. All three gate-domain attempts reached an inner-solve time limit before global fractional convergence; their solver traces are retained and no incumbent is promoted to a selected method. In the settlement domain the same fractional objective becomes an LP because all pending-load candidates are nonnegative. These fits converge globally within the recorded tolerances and remain in the comparison table.

## Marginal execution interface

`results/service_curves/window14/` and `window28/` each contain 42,083 distinct task IDs, eight MW bins indexed by age after job start, a 6,413-task validation subset, fitting-cutoff audits and hashes. The curves integrate each forest leaf's joint duration–power law exactly and obey nonnegativity, monotonicity and the 300 W/GPU bound. These are marginal service curves before queue waiting or destination selection. They are different objects from an already integrated aggregate queue forecast and from a settlement estimate containing measured carry-in power.

The `core_power_mw_0` through `core_power_mw_7` columns are authoritative. The corresponding `joint_` columns are compatibility aliases with identical values; they do not denote risk-mixed `SettlementJoint` outputs. All histories admit labels only after completion and before the weekly fitting gate. Source-day records below 25 may use in-sample static predictions issued on day 25, which remain causally available at the first new fitting gate, day 40.

## Known implementation history

An initial development run clipped negative relative submission times before FIFO sorting. The corrected scheduler preserves submission order and clips execution start times only. Independent inspection found no already-pending negative-release job in this specific 85-day population, so the correction has no numerical effect here. The diagnostic tables are retained in `diagnostics/submission_order_v1/`; a reversed-ID backlog regression test covers the previously untested case. Early protocol text was edited during implementation and was not preserved as a complete byte-for-byte preregistration archive. Current protocols, actual inputs, source code and outputs are bound in the final retrospective manifest.
