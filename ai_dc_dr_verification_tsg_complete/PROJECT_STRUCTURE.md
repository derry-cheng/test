# Project structure

| Directory | Responsibility |
|---|---|
| `code/src/aicdr/` | Reusable methods and mathematical models |
| `code/scripts/`, `code/tests/`, `tests/` | Verification entry points and regression tests |
| `experiments/` | Protocols, runners, frozen configurations and compatibility links |
| `results/exp41_certified_recalibration/` | Certified calibration results and prediction receipts |
| `results/exp42_independent_power/` | Independent measured-power results and retained earlier clock interpretation |
| `results/exp43_multiday_native_value/` | Capacity bounds, all offers, replay outcomes and AC checks |
| `results/legacy/` | 44 losslessly relocated historical result directories |
| `data/external/surf_lisa_sample/` | Public measured-power inputs and exact source metadata |
| `reports/revision_20261130/` | Original review, revision and pre-publication audit records |
| `reports/publication_20261130/` | Transfer manifest and checks from GitHub publication |
| `paper/` | LaTeX, bibliography, figures, editable PPTX diagrams and compiled PDF |
| `artifacts/`, `audit/` | Original compressed evidence and historical run records |

The complete relocation map is `reports/revision_20261130/storage_migration.json`. Relative symlinks preserve old experiment paths. `experiments/exp36_current_ac/results/` retains its original location because it mixes historical scripts and immutable result bytes. Scientific evidence and original protocol denominators remain unchanged.

`paper/build_manifest.json` binds the delivered PDF to its sources and figures. `reports/publication_20261130/source_archive.json` binds the transferred files to the approved ZIP. New overview documents describe the published layout; pre-publication overview copies remain in the original revision report directory.
