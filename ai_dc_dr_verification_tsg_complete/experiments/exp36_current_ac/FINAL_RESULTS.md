# Final results: current-profile AC verification

Completed on 27 November 2026. All quantities below are derived from the frozen Exp36 output ledgers. No workload, baseline, event meter, deadline, nonreference active-generator plan, or electrical limit was changed by this experiment.

## Complete-domain accounting

The comparison covers 36 parent cells, both baseline estimators (`core`, `joint`), dates 61/88/114, nominal/congested case9 ratings, and the joint-spatial, fixed-site, and spatial-cost scheduling methods. Every profile contributes a no-event and an event role. Each role has a peak-event and peak-recovery snapshot. The topology-only outage domain has seven entries: intact operation and six connected single-line outages.

The five planning scenarios and the separate realized paired replay remain different evidence layers. “Realized” refers to the trace-based constant-power GPU-energy reconstruction specified by the source experiment; it is not a measured utility-event intervention.

| Evidence layer and reactive control | Declared AC cells | Certified | Converged limit violation | Numerical unknown | Parent trajectory unavailable |
|---|---:|---:|---:|---:|---:|
| Planning scenarios, native generator voltage setpoints | 5,040 | 4,160 | 320 | 0 | 560 |
| Planning scenarios, bounded corrective Q/V control | 5,040 | 4,480 | 0 | 0 | 560 |
| Realized replay, native generator voltage setpoints | 1,008 | 832 | 64 | 0 | 112 |
| Realized replay, bounded corrective Q/V control | 1,008 | 896 | 0 | 0 | 112 |

The unavailable cells originate from four explicitly retained fixed-site planning cells: congested days 88 and 114, for each estimator. Each has no returned task schedule. They remain in the 36-parent denominator. The corrected-reactive certification fraction on the complete declared AC domain is 88.889% in both layers; all available source trajectories obtain witnesses at every selected snapshot and outage.

The native-setpoint voltage violations occur at event peaks under outage index 8 and appear in both no-event and event roles. The corrective control keeps the original voltage and reactive-power bounds while finding admissible Q/V settings. The native-setpoint table remains available in full, documenting the electrical-control assumption needed by the certificate.

## Matched scheduling comparisons under corrective Q/V control

| Baseline estimator | Scheduling method | Planning certified / declared | Realized certified / declared | Unavailable planning / realized |
|---|---|---:|---:|---:|
| Core conditional work curve | Joint spatial risk | 840 / 840 | 168 / 168 | 0 / 0 |
| Core conditional work curve | Spatial cost | 840 / 840 | 168 / 168 | 0 / 0 |
| Core conditional work curve | Fixed-site risk | 560 / 840 | 112 / 168 | 280 / 56 |
| Joint risk-calibrated curve | Joint spatial risk | 840 / 840 | 168 / 168 | 0 / 0 |
| Joint risk-calibrated curve | Spatial cost | 840 / 840 | 168 / 168 | 0 / 0 |
| Joint risk-calibrated curve | Fixed-site risk | 560 / 840 | 112 / 168 | 280 / 56 |

These counts describe feasible electrical witnesses. The spatial-cost comparator's equal AC count remains visible. The risk, accuracy, positive-service, procurement-quantity, and economic admission checks are reported by the source contract experiment and are not inferred from an AC certificate.

## Residuals and physical limits

| Independent check | Planning layer maximum | Realized layer maximum |
|---|---:|---:|
| Nonreference active-plan deviation, MW | \(1.4211\times10^{-14}\) | \(1.4211\times10^{-14}\) |
| Complex nodal balance residual, MVA | \(1.5280\times10^{-7}\) | \(1.3017\times10^{-7}\) |
| Apparent line loading / declared rating | 0.9981854 | 0.9982106 |
| Voltage-limit violation, p.u. | 0 | 0 |
| Generator active-limit violation, MW | 0 | 0 |
| Generator reactive-limit violation, MVAr | 0 | 0 |
| Reference active-power loss compensation, MW | 8.40085 | 7.82738 |

The reference generator retains its original bounds. Independent checks of the 71 new planning and 13 new realized corrective witnesses found minimum margins to its upper active bound of 172.56065 and 176.24042 MW, respectively. The corresponding minimum lower-bound margins were 52.47698 and 52.51128 MW. All original bus-voltage, generator P/Q, line-rating and outage-status data remain unchanged.

The fixed nonreference generation is implemented through exact user linear equalities in the AC program, using the standard per-unit \(P_g\) variable block. No tolerance band is used to enlarge its feasible set. The reported \(10^{-14}\)-MW deviation is floating-point solution residual.

## Computation

Electrical cases with identical frozen arrays share a hash-bound result while every declared comparison row remains present. The planning layer contains 903 unique electrical inputs; the realized layer contains 175. The corrective layers retain 832 and 162 already valid native-setpoint witnesses, and solve only the remaining 71 and 13 unique inputs. All corrective solves converged under the first declared algorithm, MIPS 560, in at most 12 iterations. The second predeclared algorithm was unused.

| Suite | Unique electrical inputs | Additional nonlinear corrective solves | Measured execution time, s | CPU budget |
|---|---:|---:|---:|---|
| Native-setpoint planning PF | 903 | — | 9.2296 | 2 workers × 1 thread |
| Native-setpoint realized PF | 175 | — | 1.0103 | 2 workers × 1 thread |
| Planning corrective Q/V | 903 | 71 | 6.6710 | 2 workers × 1 thread |
| Realized corrective Q/V | 175 | 13 | 1.6537 | 2 workers × 1 thread |

Times include each suite's result assembly and checkpoint writing after its electrical inputs have been frozen. They exclude source-experiment training/scheduling and the one-time input-freezing stage. The four recorded suite times total 18.5646 seconds. The maximum measured corrective-solve attempt took 0.2903 seconds, below the predeclared 15-second budget.

## Source and protocol integrity

The primary files for citation and reanalysis are:

- `results/planned_reactive/ac_cell_results.csv` and `results/realized_reactive/ac_cell_results.csv`: complete corrected-control domains.
- `results/planned_reactive/summary.csv` and `results/realized_reactive/summary.csv`: estimator, scheduling, regime, and role summaries.
- `results/planned/ac_cell_results.csv` and `results/realized/ac_cell_results.csv`: unchanged native-setpoint results.
- `results/planned/input_freeze.json` and `results/realized/input_freeze.json`: all source-profile/code hashes, electrical-array hashes, and topology domains.
- `results/planned_reactive/protocol_freeze.json` and `results/realized_reactive/protocol_freeze.json`: corrective policy and source-result hashes.
- `results/independent_verification.json`: successful source/output integrity, full-denominator, input-preservation, generator-bound, and saved-witness checks.

| File | SHA-256 |
|---|---|
| `protocol.json` | `7bf683084dec5cdd43bd9f737e922b7de1b51c008a87e72c17e77de80433e5b4` |
| `reactive_protocol.json` | `20923dba453fa3777d460bbb4e206140e6d5a79308f1873bf6fe27505ae4cbf7` |
| `run.py` | `51ed129367d33065915cf798cf91b348e7eaa7b32792090fffaf3e37d50093ba` |
| `reactive_recourse.py` | `03c78214a87532a63a7d530c0df64e946d5eb17115f012f368657f5a8c6133b4` |
| `verify.py` | `ba6453dac7beac59317b3a0de8f0c7d2068d2cef48121430b1ae5117f00bbac5` |
| Planning corrected cell CSV | `7b503de67da3ca0ee1a04f46d542e415b58293047a4ba453e7784604e6e0aeee` |
| Realized corrected cell CSV | `d371330f645a9b49d1b5ab6dde3229e6b79108fb3f4726b260640cc4d3ad26ec` |

The source and protocol hashes in the frozen JSON files also cover the exact returned task NPZ files, source planning/scoring tables, DC network implementation, and saved native-setpoint outputs. The independent verifier checked 1,078 frozen electrical cases and all 84 newly solved corrective witnesses. The no-event and event roles each retain exactly half of their layer's declared domain.

## Supported manuscript statement

For each baseline estimator, the joint spatial scheduling method supplies AC witnesses for all 840 planning and 168 realized snapshot-contingency cells under the declared corrective reactive capability, with the nonreference active dispatch preserved to \(1.42\times10^{-14}\) MW. The full matched domain retains all 5,040 planning and 1,008 realized cells, including missing fixed-site schedules. The statement applies to peak-event and peak-recovery snapshots; the complete-cycle all-slot guarantee remains the separate DC security calculation.
