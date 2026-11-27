# Experiment inventory and actual runner interfaces

Experiments **33–36** are the current evidence chain. Experiments **1–32** are
historical protocols and results. The older `run_all.py --stage all` interface
only orchestrates the historical aggregate study; it is not a reconstruction
command for the current manuscript.

## Check saved evidence without rerunning experiments

From the project root:

```bash
PYTHONPATH=code/src:vendor python -m aicdr.revision_release --root .
python code/scripts/run_revision_checks.py
```

The first command audits saved artifacts. The second runs `tests/` and
`code/tests/` and then the current audit, with one numerical thread. Scientific
outcome status is separate from code, source, and documentation integrity.

## Reconstruction order

The commands below are the actual interfaces implemented by the individual
drivers. They reconstruct models, decisions, or witnesses and are not needed
for a saved-evidence audit. Use a separate reconstruction tree with fresh
generated-output targets and the original published results retained. Some
drivers use protocol-bound output paths and refuse to replace a frozen run;
only the drivers whose help advertises `--output` accept an alternate target.
No undocumented `--force`, experiment selector, or unified current-stage flag
is implied.

### Exp34: corrected sources and independent verification

Restore the two hash-verified MIT CSVs named in `DATA.md`. Run the four
no-argument drivers in dependency order:

```bash
python experiments/exp34_independent_verification/calibrate.py
python experiments/exp34_independent_verification/online_calibration.py
python experiments/exp34_independent_verification/paired_replay.py
python experiments/exp34_independent_verification/state_conditioned_replay.py
```

The current online driver writes `results/online_v3/`; its model/window choice
uses only validation labels available at the freeze. The paired driver writes
`results/paired_v3/`. The state-conditioned driver consumes those identical
scoring outcomes and writes the main **65-day** comparison to
`results/state_v4/`, along with core/Joint per-job eight-slot curves. Earlier
static and `online_v2` outputs remain diagnostics. All four drivers limit their
numerical/model worker counts to one.

### Exp33: executable contracts and strict settlement

With Exp34's corrected forecasts and validation labels available, the original
100-cell protocol uses separate planning and scoring stages:

```bash
python experiments/exp33_spatial_contract/run.py --stage plan
python experiments/exp33_spatial_contract/run.py --stage score
python experiments/exp33_spatial_contract/settlement_admission.py
```

Planning freezes every decision before scoring opens held-out labels. The
settlement audit restores all frozen planning rows, including terminal
infeasible entries, and adds the distinct procurement-cap ledger.

The 24-cell original scale extension uses:

```bash
python experiments/exp33_spatial_contract/run_scale.py --stage plan
python experiments/exp33_spatial_contract/run_scale.py --stage score
python experiments/exp33_spatial_contract/settlement_admission.py --output experiments/exp33_spatial_contract/results/scale
```

After Exp34's state-conditioned core/Joint curves are complete, the declared
60-second closing contracts and common-population 32/64-task variants use:

```bash
python experiments/exp33_spatial_contract/run_variant.py --stage plan
python experiments/exp33_spatial_contract/score_variants.py --stage score
python experiments/exp33_spatial_contract/score_variants.py --stage audit
```

`run_variant.py` supports the named suites printed by `--help`; its default
plans all six suites. `score_variants.py` handles fully infeasible suites and
applies the independent seconds-level limit audit. The complete index and
capacity certificates are generated after all protocol suites exist:

```bash
python experiments/exp33_spatial_contract/capacity_upper_bound.py
python experiments/exp33_spatial_contract/capacity_quote.py
python experiments/exp33_spatial_contract/ledger_stages.py
```

The complete record has **200 scheduling cells, 135 feasible integer optima,
ten strict realized admissions, and eight separate empty-domain quote
certificates**. The 200-row merged index, rather than an older incremental
score CSV, defines the scheduling denominator. The per-protocol results keep
all missing-label, infeasible, and adverse cells. Each MILP uses one solver
thread and a 60-second per-solve limit.

### Exp35: same-profile RTS-24 transfer

After the original Exp33 `results/final/` scoring manifest exists:

```bash
python experiments/exp35_network_transfer/run.py
```

This driver consumes the original 100-cell planning inventory and two frozen
network backgrounds, retaining **200 transfer cells**. **96** have complete
realized profiles and ledgers; the other 104 remain unavailable. Every
evaluable profile includes its full recovery horizon. No workload schedule or
power is reoptimized during transfer. Its earlier partial-domain attempt is
kept in `results/diagnostics/incomplete_domain_v1/`.

### Exp36: current planned and realized AC domains

After the closing core/Joint plans and independent scoring profiles exist,
freeze and solve each native-setpoint layer:

```bash
python experiments/exp36_current_ac/run.py --stage freeze --layer planned
python experiments/exp36_current_ac/run.py --stage solve --layer planned --workers 2
python experiments/exp36_current_ac/run.py --stage freeze --layer realized
python experiments/exp36_current_ac/run.py --stage solve --layer realized --workers 2
```

The separately declared reactive-correction layer and independent verification
use these actual interfaces:

```bash
python experiments/exp36_current_ac/reactive_recourse.py --layer planned --workers 2
python experiments/exp36_current_ac/reactive_recourse.py --layer realized --workers 2
python experiments/exp36_current_ac/verify.py
```

The correction preserves non-reference active dispatch and the case's declared
generator, voltage, and branch limits. Two single-threaded workers are used.
Its planned domain certifies **4,480/5,040** cells; its realized domain certifies
**896/1,008**. The remaining 560/112 entries have unavailable parent
trajectories. Both layers retain their complete denominators and have zero
remaining numerical unknowns or converged limit violations. Native-setpoint
results remain separately available.

## Historical commands

The following interfaces remain associated with Experiments 1–32:

```bash
PYTHONPATH=code/src:vendor python run_all.py --config configs/default.yaml --stage audit
./run_all.sh --stage data --force-preprocess
./run_all.sh --stage all --force-preprocess
```

The normal loader rejects legacy-unit caches. An explicitly labeled
archive-only Python check may use `allow_legacy=True`; this does not turn its
old units or counter interpretation into current evidence. See
`ARCHIVE_STATUS.md` and `DATA.md` before reconstructing historical stages.

### Compact artifact restoration

Large generated CSVs are stored losslessly as `.csv.gz` with both byte hashes
in `artifacts/compact_results.json`. From the project root, run
`python code/scripts/restore_compact_artifacts.py` before direct readers.
The combined revision-check helper and CI restore and verify these files
automatically; all experiment paths and original file contents stay unchanged.
