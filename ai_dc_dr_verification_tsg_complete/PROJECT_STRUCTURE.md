# R5 project structure

`code/src/aicdr` contains scientific methods, `code/scripts` contains verification and path utilities, and `tests`/`code/tests` contain regression checks. `experiments/revision_r5` contains the current experiment drivers and declared protocols. `results/revision_r5` contains new measured profiles grouped by boundary/node, meter certificates grouped by cohort, native controls, and the complete equal-budget panel. Frozen earlier data and results retain their versioned paths. `results/legacy` centralizes historical output; startup restores relative aliases expected by immutable older drivers without duplicating data.

`paper` is the sole active main-manuscript build; `paper/supplement` holds the mathematical/empirical supplement. The two method diagrams remain editable PPTX. `paper/revisions/r4` stores the previous manuscript sources and diagrams for comparison. `reports/revision_r5` contains the Chinese response, acceptance status, source/output manifests, logs, and inherited-evidence availability. Public inputs and attribution remain under `data`.

Use `bash run_revision.sh check` for current validation. Regenerate experiments on a copy, then run `paper`. The legacy R4 script is retained under `code/scripts/run_r4.sh`, but the inherited-dependency inventory must be checked before claiming a full R4 replay.
