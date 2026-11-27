# Scheduler and GPU measurement unit audit

## Corrected runtime declaration

The public HPCA 2022 release contains `scheduler_data.csv` and per-GPU job summaries in `dcgm.csv`. Its authors identify the former as scheduler-level job information and the latter as GPU utilization and power information. These are the actual sources used by this project, distinct from the separate labeled MIT Supercloud release. Source: [HPCA 2022 author repository](https://github.com/lbaolin/HPCA22_SuperCloud).

Slurm's numeric `TimelimitRaw` is in minutes. Scheduler start/end timestamps are in seconds. The corrected reservation length for interval width `interval_s` is `ceil(60 * timelimit_minutes / interval_s)`. The unsigned unlimited sentinels are handled before conversion and retain the independently configured finite slot reservation. Source: [SchedMD sacct documentation, TimelimitRaw](https://slurm.schedmd.com/sacct.html).

The source check retains rows with positive start, end greater than start, and a positive finite time limit below the unsigned sentinel. There are 143,560 such scheduler records. Interpreting the time limit as seconds gives 47,382 records whose elapsed execution exceeds the declared limit by more than 60 seconds; interpreting it as minutes gives three. The three remaining records are canceled/time-out statuses and are recorded without changing their units or deleting them from the source. Slurm can permit overruns through administrator changes and `OverTimeLimit`. Source: [SchedMD slurm.conf, OverTimeLimit](https://slurm.schedmd.com/slurm.conf.html).

The common raw values 240, 720, and 1440 correspond to four, twelve, and twenty-four hours. At 15-minute resolution, the first two now map to 16 and 48 slots. The previous interpretation gave one slot for either declaration, which materially changes service entitlements, completion windows, capacity loading, and fitted utilization fractions.

Both former conversion sites in `code/src/aicdr/data.py` now call the same `_declared_runtime_slots` helper. The helper checks finite positive values and interval width, converts minutes to seconds once, and handles unlimited requests separately. Both ledger outputs record the source time-limit unit and preprocessing schema in their metadata.

## GPU power and energy boundary

The DCGM source explicitly names `powerusage_watts_avg`, `energyconsumed_joules`, and `totalexecutiontime_sec`. The CSV energy is in joules; the programmatic DCGM API's internal milli-watt-second representation must not be applied again to this exported joule field. NVIDIA's job-statistics report documents watts for the power summaries and joules in the command-line energy display. Sources: [NVIDIA DCGM feature overview](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/feature-overview.html) and [NVIDIA DCGM structure definitions](https://docs.nvidia.com/datacenter/dcgm/latest/dcgm-api/dcgm-api-structs.html).

For 21,579 positive-power, positive-energy GPU rows with a DCGM execution duration above 7,200 seconds, the ratio `energyconsumed_joules / powerusage_watts_avg` has a median of 3,596.506 seconds; the 10th and 90th percentiles are 3,584.842 and 3,611.088 seconds. This is consistent with a retained observation window. NVIDIA documents a default job-statistics retention of 3,600 seconds and requires collection before the job and sufficient retention for its duration. The historical deployment's actual retention setting is unavailable, so the default does not establish its precise configuration. Source: [NVIDIA DCGM process and job statistics](https://docs.nvidia.com/datacenter/dcgm/latest/learn/core-services/process-and-job-statistics.html).

The revised replay uses three separately named quantities:

| Quantity | Definition | Interpretation |
|---|---|---|
| Retained GPU counter energy | Sum of exported joule counters divided by `3.6e9` | Energy reported over the available retained window |
| Average allocated-GPU power | Sum of per-device average power in watts, with device/node identity checked | Average power summary of the allocated GPUs |
| Reconstructed complete-duration GPU energy | Average allocated-GPU power multiplied by scheduler execution seconds, divided by `3.6e9` | A constant-average reconstruction over the complete execution duration |

The reconstructed quantity assumes that the observed average GPU power represents the full execution. It is not an observed whole-job energy integral. It covers GPUs; CPU, networking, cooling, and other facility demand require separately declared models. The new paired replay holds this metering boundary and the exogenous task realization fixed between no-event and event schedules. Power/runtime prediction is fitted on earlier records, and evaluated execution fields are retained for independent scoring.

## Cache and historical-result boundary

Current aggregate workload archives carry `preprocessing_schema_version = 2026-11-slurm-minutes` and `slurm_timelimit_unit = minutes`. `preprocess_all` accepts a cache only when these fields match. `load_workload` rejects a unitless, old-version, or non-minute archive by default. Serialized utilization-fraction models must carry matching metadata, preventing coefficients fitted on the old one-slot features from being silently applied to corrected runtime features.

`load_workload(..., allow_legacy=True)` is restricted to explicitly historical artifact checks. The archive audit and three tests in `tests/test_core.py` use this argument to verify the unchanged historical data dimensions, locked-day coverage, and workload-LP conservation. The current experiment paths retain the default rejection. New experiments 33 and 34 use independent versioned inputs and the corrected physical definitions.

The old experiment 19–32 results are preserved as historical evidence. Their declared runtime, service entitlement, load scale, capacity utilization, and downstream calibrated results do not constitute evidence for the corrected minute-unit model. Reusing their stored task populations, optimized profiles, or fraction models in a new run requires an explicit historical protocol or recomputation from corrected inputs. The legacy network panel may be retained as a separately identified network-algorithm audit on its frozen synthetic loading; it does not validate the revised task-power scale.

The default loader error directs the user to the canonical Exp34/Exp33 runners. If the historical aggregate data stage itself is needed, `./run_all.sh --stage data --force-preprocess` rebuilds only that stage after its raw inputs are restored. This instruction does not launch all 32 historical experiments. The aggregate pipeline still describes its DCGM labels as retained-window counters; the full-duration energy reconstruction belongs to the new canonical experiments.

## Focused regression scope

The new `tests/test_data_units.py` covers 240/720-minute reservations, sub-interval rounding, both unlimited sentinels, rejection of unitless and incorrectly labeled caches, explicit historical loading, and rejection of old serialized fraction coefficients. The two existing deadline-ledger fixtures now declare 15 minutes when testing a one-slot allocation; they continue to verify that observed completion cannot enlarge a submitted window and that queue allowance is separate from runtime.

The focused validation also includes the three historical archive checks listed above. Existing result-number assertions were not rewritten to match a new run. The version boundary preserves their historical meaning while preventing those results from being presented as new-model evidence.

Validation completed: four unit/schema tests, two deadline-ledger tests, and three historical fixture checks passed on one CPU. They were invoked directly through Python's `runpy` because the active runtime has no `pytest` package. No expensive historical experiment was rerun.

## Runtime limit, termination, and allocation release

The [official Slurm `sbatch` manual](https://slurm.schedmd.com/sbatch.html) distinguishes the requested allocation time limit from the termination sequence: at the limit, tasks receive SIGTERM, followed by SIGKILL after the configured `KillWait` interval. The [official `slurm.conf` manual](https://slurm.schedmd.com/slurm.conf.html) specifies a default `KillWait` of 30 seconds and a default `OverTimeLimit` of zero minutes. It also states that a node running its Epilog remains in the COMPLETING state and accepts another allocation after the Epilog finishes. These are separate mechanisms. The one-minute input resolution of `--time` describes parsing and rounding of the requested limit; it supplies no 60-second upper bound on termination or resource release.

The public MIT trace contains no historical `KillWait`, `OverTimeLimit`, or Epilog configuration in the files used here. Thus an additional 60-second shutdown allowance is an explicit new benchmark service-contract assumption. It cannot be attributed to an observed MIT scheduler setting. The zero-allowance experiment remains a separate preserved protocol.

For a finite declared limit \(L_j\) in minutes and a predeclared shutdown allowance \(\delta_{\mathrm{stop}}\) in seconds, define an allocation reservation

\[
U_j^{\mathrm{alloc}}=\left\lceil\frac{60L_j+\delta_{\mathrm{stop}}}{900}\right\rceil.
\]

The reservation must enter candidate completion windows and GPU-capacity occupancy before optimization. A revised contract needs a new solve, with the same assumption available to every comparator. The replay continues to integrate its original reconstructed power over its recorded duration; adding a reserved slot does not add 900 seconds to the observed service or energy. The realized duration check must retain seconds: \(D_j\le60L_j+\delta_{\mathrm{stop}}\). Checking only \(\lceil D_j/900\rceil\le U_j^{\mathrm{alloc}}\) would allow nearly another full slot beyond the stated shutdown allowance.

The original complete-contract failure caused by small duration overruns can be resolved only within this explicitly revised allocation contract. The revision does not add evidence about successful application completion for TIMEOUT/CANCELLED jobs; the replay conserves the recorded GPU service amount.
