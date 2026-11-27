# Independent calibration and paired verification

This experiment reconstructs GPU power, completion duration, and counterfactual verification from the public MIT SuperCloud HPCA release. The numerical experiments are retrospective. Earlier revisions examined the same public source, so chronological availability in this experiment is a deployment-information boundary, not a claim of a previously untouched prospective test set.

## Source units and the observation boundary

The two public source files have SHA-256 values `80c0b5bbe1c99b3920aa088bbc583fab01379d948c3ad7bcfa9ce524b0e9c092` for the scheduler and `1b0a31722ef297745d9741ec0e68eeda8e40e2e3838fefaf61f1cac792c509c4` for DCGM. The [source authors' repository](https://github.com/lbaolin/HPCA22_SuperCloud) identifies the release and its GPU-level scope. The scheduler field `timelimit` is interpreted as integer minutes, consistent with [Slurm TimelimitRaw](https://slurm.schedmd.com/sacct.html). Among the selected GPU submissions, interpreting it as seconds produces 10,307 runtime violations beyond a 60-second tolerance; the minute interpretation produces zero in that subset. This count concerns the selected GPU population, not every CPU and cancelled record in the original scheduler table.

For long DCGM records, energy divided by reported mean power has median 3,596.51 seconds despite much longer execution durations. The 10th and 90th percentiles are 3,584.84 and 3,611.09 seconds. This behavior is consistent with retained-window counters. [Current NVIDIA documentation](https://docs.nvidia.com/datacenter/dcgm/latest/reference/command-line-reference/dcgmi/dcgmi-stats.html) gives a default 3,600-second retention period; the historical MIT watch configuration is unavailable. The raw counter is therefore retained for audit and is not treated as a full-job electricity total.

The replay uses the explicitly reconstructed GPU quantity

\[
 E_j^{\mathrm{rec}}=\bar P_j(t_j^{\mathrm{end}}-t_j^{\mathrm{start}})/3.6\times10^9\quad\text{MWh},
\]

where power is the sum of the reported per-GPU average watts. This assumes that the recorded mean power represents the job over its scheduler duration. The reconstruction excludes CPU electricity, cooling, and facility power usage effectiveness. Raw counters sum to only 5.871% of this reconstructed energy in the valid matched population. This discrepancy is reported rather than fitted away.

The submission manifest contains all 75,326 admissible GPU declarations. Outcome-quality and telemetry-coverage checks identify 72,827 scorable jobs and 2,499 unavailable or invalid labels. Metadata prediction does not filter admission on a later energy measurement. Paired scoring uses an explicitly reported matched labeled cohort; its coverage is recorded for every day. Each source job appears once.

## Calibration, causal updates, and revision history

The origin is scheduler time 21,193,772 seconds. Source days 0–39 supply the initial training history, days 40–55 supply validation, days 56–120 supply 65 retrospective evaluation days, and days 121–124 supply a four-day retrospective extension. Day 125 is incomplete and is excluded from daily scoring. Labels enter a fit only after the recorded completion time. Model features are submission-time user identity, requested GPUs, runtime limit, CPU count, requested memory, partition, constraints, job type, and cyclic submission time. Actual start/end, allocations, completion state, GPU utilization, and energy are excluded from the forecast feature matrix.

The static first revision is retained under `results/final`. It contains the first physics-bounded conditional-mean forecast, a declaration ridge baseline, and strictly historical prequential residuals. The strong temporal drift in this source motivates the causal online revision. Online models update every seven days and use a trailing window selected from 14, 28, and 40 days by validation energy error. The HGB and ExtraTrees hyperparameters are fixed. Completed labels available before each update are identical in scope across the baselines.

The `online_v2` window-selection diagnostic included 176 validation jobs completing after the day-56 freeze. Its results and runner snapshot are retained with that limitation. `online_v3` excludes those labels from model/window selection and risk calibration, leaving 6,413 eligible validation jobs. The corrected validation selects a 14-day history for ridge, ExtraTrees, and physical HGB, and selects physical HGB as the conditional-mean forecast core. Identical earlier causal fits are reused only when the corrected window choice matches, with source fit records and input hashes retained. No evaluation score enters this cache rule.

The first comparison uses submission-only forecasts (`paired_v3`). The state-conditioned revision (`state_v4`) uses exactly the same source jobs, paired outcomes, capacity, event, and scoring definition. Its additional observations are simulated active/pending/completed status, elapsed running time, and instantaneous power at the gate. In this constant-power replay, the simulated instantaneous power equals the reconstructed job mean. It is not presented as an independently downloaded pre-event DCGM sensor stream.

For a job submitted with metadata \(z_j\), the pending-work curve estimates

\[
q_{jk}=\mathbb E\!\left[\frac{P_j}{G_j}
\operatorname{clip}\!\left(\frac{T_j-k\Delta}{\Delta},0,1\right)\,\middle|\,z_j\right].
\]

For a job observed active at elapsed time \(a_j\), the remaining-service curve estimates

\[
s_{jk}=\mathbb E\!\left[
\operatorname{clip}\!\left(\frac{T_j-a_j-k\Delta}{\Delta},0,1\right)
\,\middle|\,T_j>a_j,z_j,a_j,P_j^{\mathrm{obs}}\right].
\]

The eight 15-minute bins correspond to the two-hour event. Multi-output tree leaves average historical nonnegative, nonincreasing trajectories. Their convex averaging preserves these shape restrictions, and the independent nameplate/runtime bounds cap the predictions. Active-job reference load is \(P_j^{\mathrm{obs}}s_{jk}\). Pending-job load is \(G_jq_{jk}\), shifted by its reference start. A running job's realized future completion time and future meter trace do not enter either predictor. Historical and regression baselines receive the same gate observation and use empirical conditional-duration distributions; meter persistence is also included as a strong simple comparator.

## Fixed work, paired outcomes, and risk calibration

Each source-day cohort is known at a synthetic admission gate; the original within-day submission offsets become its predeclared release times. Job durations and mean powers are fixed from the independent scoring labels. Four hash-assigned pools each have 224 GPUs. The same exact event-driven nonpreemptive FIFO policy runs in the no-event and event arms. In the event arm, new job starts pause from 16:00 to 18:00; already-running jobs continue. Both arms finish the same jobs and total work. Per-job replay records, full-horizon energy-conservation errors, and maximum concurrent GPU occupancy are retained.

This is a controlled semi-synthetic replay with shared exogenous work. It provides an independent scoring reference for the forecast module. The public trace contains no observed utility-event counterfactual and no actual geographical transfers. Neither the synthetic region assignment nor the constant-power assumption supplies evidence of a field deployment.

The reference pool fits simplex weights by calibration mean squared error. Total-only adds a bound on mean positive excess credit. Joint adds an empirical tail bound on the largest 10% of calibration-day losses. If the observed event load is \(m\), the no-event score is \(b^0\), and the estimated reference is \(\widehat b\), false credit has the convex form

\[
\ell(\widehat b;b^0,m)=\Delta\sum_{r,t}
[\widehat b_{rt}-\max\{b^0_{rt},m_{rt}\}]_+.
\]

All risk fits use the same implementation in `verification_rebuild.py`, with finite calibration constraints checked after optimization. The mean/tail budgets are 0.50, 0.75, and 1.00 times the corresponding unconstrained-pool calibration risks; all three policies are reported, and 0.75 is the predeclared main policy. These are finite-scenario constraints, with no automatic probabilistic guarantee for a later day.

The pool includes a zero-reference anchor. Its weight and the associated under-credit are reported. It is a conservative statistical credit-reference choice; it has no completed-work dispatch witness. Executable positive-service guarantees belong to Experiment 33 and must be demonstrated with the same supplied reference if an end-to-end claim is made. A comparison of two distinct estimators is not combined into one operational result.

For paid response \(\widehat r=[\widehat b-m]_+\) and true replay response \(r=[b^0-m]_+\), define \(M=\sum\min\{\widehat r,r\}\). The reported pooled score is \(F_1=2M/(\sum\widehat r+\sum r)\), using response-energy overlap. It is not thresholded classification accuracy and is not an unweighted mean of daily scores. A double-zero denominator is undefined and counted separately. The primary confidence intervals use 2,000 paired seven-day moving-block bootstrap samples, with block length fixed by the update period; iid-day intervals remain a sensitivity analysis.

## Declaration binding and interface

The issuer-owned manifest fixes stable job identities, GPU entitlement, runtime upper limits, release and queue windows, and deadlines. A claimant's submitted fields are validated against that independent object. After validation, `authorize_declaration` returns only a copy of the issuer-owned canonical manifest; claimant-supplied energy, power, runtime predictions, and extra raw metadata never become model or solver inputs. Runtime/GPU/window inflation and duplicate IDs are rejected. Prediction-field injections are ignored through canonicalization. The audit reports additional reserved GPU-hours, unvalidated credit gains, and authorized gains.

This tests post-issuance declaration manipulation. It assumes a separately trusted issuer and genuine job-to-service identity. The trace does not independently establish the business need for a job, prove a new submitted workload is genuine, or enforce the admission authority's real-world integrity. These are explicit deployment requirements rather than claims supplied by hashing the participant's own declaration.

`state_v4/pending_job_curves.csv` exports eight job-total MW bins for the conditional-work core and for the exact job-level joint mixture. `calibration_pending_job_curves.csv` contains only validation IDs whose labels were available before the day-56 freeze. The common reference placement makes the per-job mixture linear and consistent with the aggregate reference. These are expected load curves for verification. They do not replace the independent executable task workload or a realized duration. An eight-bin export covers the full nominal declared runtime only when `covers_declared_runtime` is true.

## Reproduction and audit

Run `calibrate.py`, `online_calibration.py`, `paired_replay.py`, and `state_conditioned_replay.py` in that order from the project root after the two hash-verified raw inputs are available. Every runner limits BLAS and estimator parallelism to one CPU thread. The scripts preserve static and superseded diagnostics, source and protocol hashes, per-fit label-availability records, all baselines, all risk factors, cohort coverage, and the four-day extension.

The dedicated unittest suite checks integer-minute conversion, exclusion of outcome fields from prediction features, canonicalization and duplicate protection, partial-slot energy conservation, nonpreemptive capacity, paired-outcome independence, continuous-overlap F1, undefined double-zero pairs, finite calibration budgets, future-suffix invariance of gate observations, conditional-survival arithmetic, shape restrictions, and rejection of labels unavailable at a gate.
