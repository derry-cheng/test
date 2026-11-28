# Project structure and authoritative outputs

The project separates implementation, experiment evidence, reports and manuscript assets. Experiments 33–36 provide the corrected reconstruction and original contract/network foundation. Experiments 37–39 add capacity quotation, conditional queue/settlement models and complete realized-horizon AC verification. Exp40 integrates native quadratic generation cost with quantity optimization and independently certifies the resulting new active-generation plans.

| Directory | Responsibility |
|---|---|
| `code/src/aicdr/` | Reusable forecasting, credit calibration, exact task/network optimization and audits |
| `code/scripts/` | Input restoration and current test/release checks |
| `tests/`, `code/tests/` | Maintained regression tests, including explicit historical invariants |
| `experiments/` | Each experiment's protocol, runner, frozen inputs, outputs and labeled diagnostics |
| `results/` | Cross-experiment index; authoritative numerical files stay with their experiments |
| `reports/review/` | Current review, C1–C5 resolution and independent technical assessments |
| `reports/reproducibility/` | Current release audit, numerical/visual checks and source snapshots |
| `paper/` | IEEE LaTeX, bibliography, tables, editable diagrams and compiled PDF |
| `data/raw/` | Public network cases, source notices and optional restored workload CSVs |
| `data/processed/`, `configs/` | Historical aggregate inputs and configuration for Experiments 1–32 |
| `audit/`, `artifacts/` | Historical audit/stage records, lossless-storage manifest and deterministic NPZ bundles |

## Current entry points

The final document is [paper/main.pdf](paper/main.pdf). Its [build manifest](paper/build_manifest.json) binds the compiled PDF to manuscript sources and included graphics. Read the [November 29 review](reports/review/tsg_review_20261129.md) with the [resolution record](reports/review/tsg_resolution.md).

| Evidence | Authoritative path |
|---|---|
| Original contract inventory | `experiments/exp33_spatial_contract/results/all_contract_cells.csv` |
| Original strict admissions | Exp33 `results/strict_admission_method_summary.csv` and `strict_admitted_contract_metrics.csv` |
| Corrected causal declarations and labels | `experiments/exp34_independent_verification/results/online_v3/` |
| Original matched gate-state comparison | Exp34 `results/state_v4/summary_metrics.csv` and paired intervals |
| Same-profile RTS-24 transfer | `experiments/exp35_network_transfer/results/final/transfer_results.csv` |
| Planned peak AC witnesses | `experiments/exp36_current_ac/results/planned_reactive/` |
| Original piecewise-linear (PWL) capacity and admission | `experiments/exp37_capacity_quotation/results/capacity_results.csv`, `all_offer_results.csv` and `summary.json` |
| New task-curve execution interface | Exp37 `queue_interface/results/`, including `interface_identity_audit.csv` |
| New gate forecasts | `experiments/exp38_conditional_queue/results/summary_metrics.csv` and `common_budget_paired_intervals.csv` |
| Common-meter settlement | Exp38 `results/settlement_conditioned/` |
| Task-age curve exports | Exp38 `results/service_curves/window14/` and `window28/` |
| Exp38 input/code/output binding | Exp38 `retrospective_finalization.json` |
| Full realized-horizon AC | `experiments/exp39_full_horizon_ac/results/ac_cell_results.csv` and `independent_verification.json` |
| Native-cost capacity certificates | `experiments/exp40_exact_value_contract/final_results/capacity_bounds.csv` |
| Current native-cost contract admission | Exp40 `final_results/all_contract_results.csv` and `summary.json` |
| New dispatch complete-horizon AC | Exp40 `ac_native/planned/results/` and `ac_native/realized/results/` |
| All-quotation fixed-topology values | Exp40 `ac_native/all_offers/all_offer_fixed_topology_values.csv` and identity bridge |
| Manuscript cost case and 108-slot curves | Exp40 `ac_native/all_offers/paper_queue14_fixed_and_half.csv` and `paper_queue14_worst_topology_slots.csv` |
| Current release audit | `reports/reproducibility/nov29_revision_audit.json` and `.md` |

## Evidence boundaries and storage

A task-age curve, an integrated gate forecast, a common-meter settlement reference and an executed task trajectory have distinct meanings. Each result retains its original information policy, units, source hashes and population. Missing schedules remain in network denominators. Repeated methods, offers, time slots and outages are counted as their respective experimental cells.

The Exp37 0.977903 MWh quotation and 111.9% increase retain their original PWL cost basis. Current native-cost admission uses Exp40: 48 quotations, 24 strict admissions on one independent day/network condition, and zero actual admissions for the eight additional largest planning quotations. The main accepted example is its predeclared 50% quantity, with a 70.4% increase and USD 1.634202 worst-topology native-AC margin.

Superseded outputs remain under explicit `diagnostics/` or `archive/` directories. They support traceability; the current manuscript uses the authoritative files above. Bytecode, temporary renderings and TeX intermediates are reproducible caches. The storage manifest maps 22 CSV archives and three NPZ bundles to their original paths. Its 510 bundled files include the retained Exp37 diagnostics, complete Exp39 electrical witnesses and native-dispatch Exp40 evidence. Run `python code/scripts/restore_compact_artifacts.py` before direct experiment readers; the revision-check helper performs the same step automatically. The current `nov29_exp40_storage_roundtrip.json` audit verifies all 532 restored files against the local originals and existing scientific hashes.

For commands, use [experiments/README.md](experiments/README.md); for cross-domain result interpretation, use [results/README.md](results/README.md). The repository overview holds the current headline metrics, avoiding separate inconsistent copies in each directory.
