# Data provenance, units, and evidence roles

## Current source reconstruction

The current Exp33–36 chain uses the public MIT SuperCloud HPCA scheduler and
GPU telemetry release. The source authors' repository is
[HPCA22_SuperCloud](https://github.com/lbaolin/HPCA22_SuperCloud). The restored
inputs used by the current calibration driver are:

| Input | Local path | SHA-256 |
|---|---|---|
| Scheduler | `data/raw/mit_supercloud/scheduler_data.csv` | `80c0b5bbe1c99b3920aa088bbc583fab01379d948c3ad7bcfa9ce524b0e9c092` |
| DCGM | `data/raw/mit_supercloud/dcgm_verified_full.csv` | `1b0a31722ef297745d9741ec0e68eeda8e40e2e3838fefaf61f1cac792c509c4` |

The corrected manifest retains 75,326 eligible GPU declarations. Measurement
quality and coverage yield 72,827 scorable jobs and 2,499 unavailable or invalid
labels. Later telemetry quality does not select the submission manifest.
Detailed joins, counter diagnostics, fields, and assumptions are recorded in
Exp34's `unit_and_source_audit.json` files and protocol README.

### Slurm runtime limits

The raw `timelimit`/TimelimitRaw declaration is interpreted in **minutes**.
Conversion to seconds precedes conversion to 15-minute resource intervals.
Allocation runtime and submission-to-completion deadline have separate roles:
the latter includes an explicitly declared queue allowance. Unlimited
sentinels remain identifiable; they are excluded from Exp33's finite firm
cohorts rather than assigned an outcome-derived runtime.

Exp33 retains the original zero-closing-allowance results. Its later contract
explicitly adds a 60-second benchmark shutdown allowance and computes

\[
U_j^{\mathrm{alloc}}=\left\lceil\frac{60L_j+60}{900}\right\rceil,
\]

using the raw minute limit \(L_j\). Its accepted deadline includes this
allocation interval. The independent audit also requires actual scheduler
duration to be at most \(60L_j+60\) seconds; a rounded interval cannot hide a
longer overrun. Historical MIT termination settings are unknown. The new
allowance is a stated contract parameter, not a retrospective reinterpretation
of every historical job.

### GPU energy and power

For long telemetry records, the ratio of the raw energy counter to reported
mean power is concentrated around one hour despite much longer scheduler
durations. Exp34 retains those counters for audit and uses the explicitly
reconstructed quantity

\[
E_j^{\mathrm{rec}}=
\frac{\overline P_j\,(t_j^{\mathrm{end}}-t_j^{\mathrm{start}})}{3.6\times10^9}
\quad\mathrm{MWh},
\]

where \(\overline P_j\) is the sum of reported per-GPU average watts. This
assumes the recorded average power represents the job over its scheduler
duration. The result is reconstructed GPU energy, excluding CPU power,
cooling, and facility power usage effectiveness. It is not a full-facility
meter reading. The source-unit audit reports approximately 45.0570 MWh of
reconstructed energy versus 2.64537 MWh in raw retained counters for the valid
population; these quantities are kept separate.

The current task contracts use a declared 300 W/GPU envelope. Runtime and
power predictions are planning quantities; actual durations and reconstructed
measurement power are stored separately for scoring. Conditional expected
eight-slot curves are verification references and never replace completed
task work in the integer scheduler.

## Temporal availability and evaluation

The fixed scheduler origin is 21,193,772 seconds. Days 0–39 provide initial
history, days 40–55 validation, days 56–120 the **65-day main retrospective
evaluation**, and days 121–124 a separate four-day extension. Day 125 is
incomplete. Weekly forecast updates include labels only after their recorded
completion times. The corrected model/window selection uses 6,413 validation
jobs available by the day-56 freeze. The earlier `online_v2` diagnostic, which
included 176 later-completing validation labels, remains archived.

Submission features include user identity, requested resources, runtime limit,
partition, job type, constraints, and calendar features. Actual future
completion, realized remaining duration, future event power, and future
no-event power do not enter the forecast feature matrix. The `online_v3`
manifest and scoring-label CSV are separate files with separate roles.

The `state_v4` comparison additionally supplies every baseline with the same
gate-time active/pending/completed status, elapsed running time, and simulated
instantaneous GPU power. Under the constant-power replay, that simulated
measurement equals reconstructed job mean power. It is not an independently
downloaded pre-event sensor stream. Conditional service-survival and pending-
work curves are fitted using completed historical jobs. Exp34's core/Joint
job-curve exports retain the exact mixture used in the main comparison.

## Counterfactual and executable workload roles

The public release contains no observed utility DR treatment and no observed
no-treatment outcome for the same intervention. Exp34 constructs paired
no-event/event schedules from shared exogenous tasks and separately recorded
power/duration labels. Both arms use a common nonpreemptive policy and finish
the same work; the event arm pauses new starts during its declared event.
This is a controlled trace-driven replay.

Exp33 instead chooses a discrete start and destination for each admitted task.
Cohort membership uses submission declarations and a frozen order-statistic
rule. The estimator, no-event scenarios, returned event schedule, and later
measured-label replay remain distinct. All scheduling decisions are saved and
hashed before the held-out-label scoring stage. Missing labels produce
coverage gaps, not substitute jobs or fabricated full-cohort F1 values.

Current region assignment is a deterministic hash-based benchmark placement;
it does not describe physical facility geography. Transferring a replayed job
to another modeled site assumes its recorded power/duration is applicable to
the common hardware envelope. The source provides no measurement of that
actual cross-site intervention.

## Native scale, replication, and electrical benchmarks

Exp33's primary network study uses 10,000 synchronized replicas of each selected
task group. Its normalized 32/64-task variants use \(K=80000/n\), fixing the
public replicated task population without selecting a factor from test power
peaks. Native MWh and benchmark MWh are both reported. The 200 scheduling cells
include protocol and estimator variants, not 200 independent task populations.

Exp33's case9, Exp35's RTS-24 transfer, and Exp36's AC cases use published
network models with explicitly frozen background demand, site mappings, and
nominal/congested rating factors. Factors are benchmark assumptions. Within
each frozen AC case, reactive correction preserves the declared voltage,
generator, and branch limits and the non-reference active dispatch. Financial
valuation includes all saved event and recovery intervals. Payments use
frozen references and meters; actual no-event truth is used only to score
credit error. The complete declared contingency domains retain missing
parents and numerical outcome categories.

## Historical inputs and caches

BurstGPT request traces, their token-to-energy transforms, the older MIT
counter-based joins, and `data/processed/workload_15min.npz` belong to the
historical aggregate study in Experiments 1–32. Their original hashes and row
counts remain in `data/processed/data_manifest.json` and related audits. The
older 71,128/68,662 join counts describe those earlier constructions and are
not the current Exp34 labeled population.

`load_workload(path)` now rejects an archive without the corrected
preprocessing schema and minute-unit marker. Only explicitly labeled
archive checks may use `load_workload(path, allow_legacy=True)`. The historical
data rebuild command is `./run_all.sh --stage data --force-preprocess`; it
requires its own raw files and does not create the current independent
calibration, paired outcomes, or execution certificates. Current reconstruction
commands are listed individually in `experiments/README.md`.

### Compact artifact restoration

Large generated CSVs are stored losslessly as `.csv.gz` with both byte hashes
in `artifacts/compact_results.json`. From the project root, run
`python code/scripts/restore_compact_artifacts.py` before direct readers.
The combined revision-check helper and CI restore and verify these files
automatically; all experiment paths and original file contents stay unchanged.
