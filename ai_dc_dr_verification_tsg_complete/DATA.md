# Data provenance, units, and evidence roles

## Current source reconstruction

The current Exp33–40 evidence chain uses the public MIT SuperCloud HPCA scheduler and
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

## November 29 prediction and settlement interfaces

Exp38 retains the same 16 validation days, 65 evaluation days and paired
outcome arrays. These dates had already been examined in previous project
revisions, so this reconstruction remains retrospective. Its conditional
service laws use only labels completed before each weekly fitting gate.
Submission features and the three previously issued point-forecast vectors
supply a joint duration–power distribution. Static forecast vectors for
source days below 25 were issued on day 25 and may be in-sample; they are
available by the earliest new fitting gate on day 40. Recorded gate audits
retain every training cutoff and task-identity hash.

The gate forecast integrates service scenarios through the shared FCFS queue.
The separate common-meter settlement policy locks the gate-active cohort as
nonresponsive. Under the declared pause of all new starts, that cohort is
identical in the two arms. Every comparator receives its same event-period
meter, and adds only the predicted no-event contribution from pending tasks.
The meter is taken from the explicit constant-power replay; pending future
power, runtime and no-event starts remain confined to independent scoring.
This interface measures settlement accuracy and has its own validation
selection and comparison table.

The gate-domain `QueueCommonMean` and `QueueCommonJoint` retain the original
state-v4 absolute risk budgets. The selected settlement `SettlementMean` and
`SettlementJoint` use 0.75 times their own validation-pool risks: mean
0.00012268791274705403 MWh and tail 0.00038419748051072514 MWh. Their named
`SettlementCommon*` sensitivity instead uses the original mean
0.0006317678702642926 MWh and tail 0.0024622820698500985 MWh. Each domain
retains both its budgets and every evaluated day.

The 14/28-day forest laws export exact expected occupied power in eight
15-minute bins after job start. Each export covers 42,083 unique task IDs,
including incomplete day-125 declarations; the score population remains days
56–120. The 6,413-task validation subset and fitting hashes accompany each
file. These marginal curves precede queue waiting and site assignment.
Their `joint_` columns are compatibility aliases equal to `core_`, not the
aggregate risk-mixed settlement estimate. Exp37's separate queue-interface
protocol consumes these curves while retaining the original accepted task
sets, full runtime/power scenarios and accuracy/risk budget anchors.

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

Exp33's case9, Exp35's RTS-24 transfer, and Exp36/39's AC cases use published
network models with explicitly frozen background demand, site mappings, and
nominal/congested rating factors. Factors are benchmark assumptions. Within
each frozen AC case, reactive correction preserves the declared voltage,
generator, and branch limits and the non-reference active dispatch. Financial
valuation includes all saved event and recovery intervals. Payments use
frozen references and meters; actual no-event truth is used only to score
credit error. The complete declared contingency domains retain missing
parents and numerical outcome categories.

Exp37's capacity witness maximizes the scenario-supported quantity under
its declared ex-ante constraints. Independent measured-label completion,
procurement and full-recovery economic admission remain subsequent checks.
Exp39 evaluates every saved realized event/recovery interval of the original
closing schedules, retaining both roles and the full connected-outage domain.
Its input reuse is exact byte-identity deduplication. The original planned
five-scenario AC evidence remains the peak-snapshot layer in Exp36.

### Generation-cost models and the native-cost reconstruction

The original Exp33/37 dispatch ledger uses ten equal-width piecewise-linear
segments for the public case's quadratic generation costs. Its quantities,
profits and Exp39 electrical witnesses preserve that declared scope. For
example, Exp37's 0.977903 MWh quotation, 111.9% quantity increase and
USD 0.368742 margin come from that earlier ledger. The independent
`reports/reproducibility/nov29_ac_cost_sensitivity.json` evaluates both the
original approximation and native polynomials on the saved DC/AC outputs.
This exposed an economic difference larger than the quotation's margin.

Exp40 adds the original native quadratic generation costs to the discrete
schedule/quantity optimization. Tangent and secant bounds certify economic
quantities, and each new active-generation plan receives its own full
planning and actual-horizon AC check under the original electrical limits.
The native polynomial is then evaluated on the certified feasible AC
generation. Every scenario/outage cost uses one topology throughout all
108 intervals, covering event and complete recovery. The reported difference
is a feasible-dispatch economic value; it has its own scope alongside the
capacity optimization bounds.

The 40 original quantities and eight additional planning-AC quantities
remain in the final ledger. Twenty-four pass complete actual admission on
one independent day/network condition; the additional eight largest planning
quantities have zero actual complete admissions. The accepted conditional-
14-day 50% quantity is 0.786334 MWh, 70.4% above the fixed request, with
USD 1.634202 minimum native-AC margin. Its uncapped cohort F1 is 0.896655.
The aggregate common-meter F1 remains 0.620294 over its original 65 days;
the broader F1 > 0.9 and all-metric targets remain open.

The native-cost refinement is retrospective. Historical day-114 outcomes
were already known, and an independent auditor inspected the original
forty offers' actual DC results before the eight additional quotations
were finalized. The quotation function itself uses only its frozen planning
inputs. `planning_ac_quotation/exposure_scope.json` records this distinction,
and all eight quantities remain fixed for actual scoring. Program-level
`heldout_labels_read` flags are interpreted with the recorded team exposure.
Actual offers share one physical load/generation pair; separate
estimator, method and quotation rows retain their comparison meanings.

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

The storage manifest `artifacts/compact_results.json` maps 22 generated CSVs
to their `.csv.gz` copies. It also lists every member of three deterministic
`artifacts/nov29/*.tar.gz` bundles: 384 frozen Exp37 NPZ files, including the
retained diagnostic and queue-interface witnesses, the two complete
Exp39 input/witness NPZ files, and 124 Exp40 native-dispatch and AC files.
Each archive and each restored file has an
explicit byte count and SHA-256. The original 14 CSV entries retain their
previous format and hashes.

From the project root, run `python code/scripts/restore_compact_artifacts.py`
before direct readers. Restoration checks the complete bundle member set and
all content hashes before publishing its files. It accepts regular files at
the declared relative paths, preserves matching local results, and rejects
altered existing files or unsafe archive members. The combined revision-check
helper and CI perform restoration automatically. Scientific manifests,
experiment paths and uncompressed content remain byte-identical.

The Exp37–39 extension stores 70,704,310 original bytes in 5,238,243 archive
bytes. Its deterministic command is `python code/scripts/package_nov29_artifacts.py`.
The separate `python code/scripts/package_exp40_artifacts.py` extension stores
69,430,650 original bytes in 1,865,505 archive bytes. Earlier entries and
archives remain unchanged; the previous manifest is preserved under
`artifacts/nov29/manifests/`. Local original files remain available. The
current full restoration check verifies all 532 files and 352,536,213 original
bytes in `reports/reproducibility/nov29_exp40_storage_roundtrip.json`.
