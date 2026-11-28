# AI Data-Center Demand-Response Verification

This project studies verifiable demand response using public GPU-workload records, exact task scheduling, and electrical-network models. **Experiments 33–40 form the current evidence.** Experiments 1–32 retain the historical aggregate study and its original input semantics.

The current deliverables are the [manuscript PDF](paper/main.pdf), [November 29 review](reports/review/tsg_review_20261129.md), and [C1–C5 revision record](reports/review/tsg_resolution.md). [Project structure](PROJECT_STRUCTURE.md) maps the authoritative files; [experiment instructions](experiments/README.md) contain reconstruction commands.

## Current evidence

| Experiment | Evidence and denominator |
|---|---|
| [33: spatial contracts](experiments/exp33_spatial_contract/README.md) | 200 retained scheduling cells, 135 feasible integer optima, ten strict realized admissions; original credit, full recovery and procurement ledgers |
| [34: independent verification](experiments/exp34_independent_verification/README.md) | Corrected units and causal forecasts; 16 validation days, 65 main evaluation days and a separate four-day extension |
| [35: network transfer](experiments/exp35_network_transfer/README.md) | 200 RTS-24 transfer cells from fixed schedules; 96 evaluable and 104 unavailable |
| [36: peak-snapshot AC](experiments/exp36_current_ac/README.md) | Planned domain: 4,480/5,040 certified; realized peak domain: 896/1,008 certified; unavailable parent trajectories remain explicit |
| [37: original capacity quotation](experiments/exp37_capacity_quotation/README.md) | Original piecewise-linear cost model: 40 capacity cells and 160 paired offers, eight strict admissions; a separate conditional-curve interface has 24 capacity cells, 48 offers and eight strict admissions |
| [38: conditional queue and settlement](experiments/exp38_conditional_queue/README.md) | Four causal distribution models, common absolute-risk-budget comparisons, separate gate/settlement information domains, and all 65 original evaluation days |
| [39: full-horizon AC](experiments/exp39_full_horizon_ac/README.md) | 51,072 realized event/recovery time–contingency cells: 45,276 certified and 5,796 unavailable; 364 distinct electrical inputs independently verified |
| [40: native-cost contracts](experiments/exp40_exact_value_contract/README.md) | Eight economic capacity comparisons with 16 optimal bound solves; 40 original and eight additional quotations, 24 strict admissions; new-native-Pg AC certificates cover every planning and actual slot/topology |

A feasible capacity witness satisfies its specified workload, network, risk and accuracy conditions. A **strict complete contract** additionally passes purchased quantity, independently replayed runtime and credit, and complete-recovery economic settlement. Exp40's 24 admissions share one complete day/network condition. The additional eight largest planning quotations remain in the ledger with zero actual complete admissions.

### Generation cost and accepted service

Exp40 integrates the original quadratic generation costs, resource costs and the unchanged USD 10/MWh price into the integer schedule/quantity problem. Tangent and secant cost bounds certify economic capacity; the resulting native active-generation plans receive new complete-horizon AC verification. The conditional-14-day case's predeclared 50% quotation supplies **0.786334 MWh**, compared with **0.461483 MWh** for the fixed request, a **70.4% increase**. Its worst fixed-topology native-AC margin is **USD 1.634202** after the complete recovery, resource cost and payment. The spatial and fixed-site controls have the same physical schedule in this accepted condition.

The earlier Exp37 quotation of **0.977903 MWh**, **111.9%** quantity increase and **USD 0.368742** margin are retained under its ten-segment piecewise-linear (PWL) generation-cost model. Exp39 supplies that dispatch's physical AC certificates. The current native-cost economic acceptance comes from Exp40's new generation plans and full cost ledger. [Complete results](experiments/exp40_exact_value_contract/final_results/all_contract_results.csv) retain all 48 quantities; [fixed-topology costs](experiments/exp40_exact_value_contract/ac_native/all_offers/all_offer_fixed_topology_values.csv) retain all 336 offer/topology pairs.

### Forecast and settlement performance

Exp38 selects its history window using the 16 validation days, separately for each information policy. Gate forecasting selects 28 days. Its joint calibration at the original absolute risk budgets gives **F1 = 0.408176 and nRMSE = 0.206989**, compared with 0.374603 and 0.220749 for the previous joint reference. False-credit risk increases in that comparison, so the evidence supports improvements in specific metrics.

Common-meter settlement selects 14 days and provides every comparator with the same measured nonresponsive carry-in load. Its joint method gives **F1 = 0.620294 and nRMSE = 0.136779**. The mean-only comparator gives F1 = 0.621344; the paired tail-risk difference has a confidence interval crossing zero. These are settlement scores under the stated meter interface. The broad F1 > 0.9 and all-metric-superiority targets remain open. Complete tables and paired intervals are in [Exp38 results](experiments/exp38_conditional_queue/RESULTS.md).

Exp38's marginal task-age power curves feed the separate Exp37 execution interface and Exp40 native-cost contract experiment. Those curves precede queue waiting and spatial placement. Exp39 retains the complete realized horizons of the original closing schedules; Exp40 independently certifies its new native generation. Its selected task cohort has uncapped F1 = 0.896655, with a separate population and metric scope from the 65-day aggregate comparisons.

## Verify saved evidence

Run from this project directory after installing `requirements.txt` and `pytest`:

```bash
python code/scripts/run_revision_checks.py
```

The helper restores losslessly compressed inputs, runs `tests/` and `code/tests/`, and invokes the current saved-evidence auditor with one numerical thread. To audit existing results without running tests or reconstructing experiments:

```bash
python code/scripts/run_revision_checks.py --audit-only
```

The direct audit interface is:

```bash
PYTHONPATH=code/src:vendor python -m aicdr.nov29_release --root . --strict
```

Current release records are `reports/reproducibility/nov29_revision_audit.json` and `.md`. Evidence/code integrity, manuscript/source integrity, and scientific performance have separate status fields. `--strict` checks integrity; the optional `--require-scientific-targets` also requires the declared performance targets.

## Reconstruct and interpret the data

Use the dependency order and actual commands in [experiments/README.md](experiments/README.md). Retain the committed results and frozen protocols in a separate reconstruction checkout. Drivers that freeze results may reject an existing output domain.

[DATA.md](DATA.md) documents Slurm minute conversion, GPU-only energy reconstruction, label availability, benchmark replication, and the two information policies. The workload release contains scheduler and GPU telemetry records; the utility intervention, geographical mapping, task replication and transmission cases are declared experimental components. Current evaluation is retrospective public-trace replay.

Large generated CSVs and NPZ witnesses are stored losslessly. `artifacts/compact_results.json` records 22 gzip files, three bundles and every original member hash. Direct readers can restore all 532 original files with:

```bash
python code/scripts/restore_compact_artifacts.py
```

The historical `run_all.py`/`run_all.sh` experiment stages remain scoped to Experiments 1–32. See [ARCHIVE_STATUS.md](ARCHIVE_STATUS.md) for their source and unit boundary. Their prior audit totals are retained as historical records.
