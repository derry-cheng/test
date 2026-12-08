> Current checkpoint: see [December 8 publication status](reports/revision_20261208/README.md). This is a partial recovered checkpoint; see its manifest before rerunning.

# Verifiable data-center demand response

## December 3 recovered checkpoint

This submission preserves the ten revision artifacts that remained available: temporal AC model and driver, five compact result files, two complete score tables, and the archived 206-test log. Read [the revision status](reports/revision_20261203/README.md) and [the submission manifest](reports/revision_20261203/submission_manifest.json) for the precise boundary of this checkpoint.

The earlier 27.9% spatial-gain attribution is superseded by the recovered fixed-site witness summary. All 34 historical admitted spatial schedules have a verified fixed-site witness and no migration. The December 1 manuscript and original result files remain unchanged as historical evidence; they are not the revised manuscript described in the prior working session.

## Restore and check preserved outputs

Run from this project directory with Python 3.10 or newer:

```bash
python code/scripts/restore_revision_20261203.py
python code/scripts/restore_revision_20261203.py --check-only
```

The first command validates the preserved source/result hashes and restores both score tables byte-for-byte. The second checks the saved files and archives without writing. Existing conflicting CSV files are never overwritten. No training or numerical optimization is performed by these commands.

| Directory | Role in this checkpoint |
|---|---|
| `code/src/aicdr/revision/` | Preserved horizon-wide AC witness model |
| `code/scripts/` | Checksum validation and lossless score-table restoration |
| `experiments/revision_20261203/` | Preserved temporal AC orchestration |
| `results/revision_20261203/` | Saved score tables, calibration, metering and witness summaries |
| `reports/revision_20261203/` | Submission scope, checksum manifest and archived test log |
| `paper/` | Unchanged historical manuscript and its build inputs |

## Reproduction boundary

The temporal AC driver requires an `external_ac` electrical ledger, frozen input descriptors and parent-offer table that were not recovered. New solver/calibration/metering generators and latest temporal AC regression tests are also incomplete in this checkpoint. The preserved score rows and summaries are reviewable, but their complete experimental reproduction is not provided by this partial snapshot.

The log under `reports/revision_20261203/revision_tests.log` records an earlier run of 206 tests. It is not a new test run of this submitted snapshot and does not establish that the latest temporal AC module passes its additional tests. All-metric superiority, credit F1 above 0.9 and final temporal AC admission remain open.

Earlier December 1 protocols, numerical bindings and reproduction instructions remain in `reports/revision_20261201/`, `paper/build_manifest.json`, `paper/results_manifest.json`, and each historical experiment directory. See `PROJECT_STRUCTURE.md` and `DATA.md` for the original directory and measurement conventions.
