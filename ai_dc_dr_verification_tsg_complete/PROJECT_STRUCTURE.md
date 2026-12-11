# Project structure

The active publication is the R6 editorial revision of the R5 research results. The existing scientific methods, experiment drivers, frozen data, and historical evidence keep their versioned locations.

| Directory | Responsibility |
|---|---|
| `code/src/aicdr/` | Scientific methods; unchanged in this editorial revision |
| `code/scripts/` | Verification and compatibility utilities |
| `code/publication/` | Current table binding, editable diagrams, result plots, and manuscript audits |
| `experiments/revision_r5/` | Retained research protocols and experiment drivers |
| `results/revision_r5/`, `results/revision_r4/` | Frozen numerical evidence and source results |
| `data/` | Original inputs and data provenance |
| `tests/`, `code/tests/` | Scientific regression checks |
| `paper/` | One active ten-page main manuscript and its five figures/five tables |
| `paper/supplement/` | Proofs, complete protocols, and additional controls |
| `reports/revision_r6/` | Editorial response, source-integrity audit, visual review, and submission checklist |
| `reports/revision_r5/` | Original research acceptance states and inherited-dependency inventory |

`bash run_revision.sh editorial` compiles the current manuscript from reviewed assets. `bash run_revision.sh paper` also rebuilds graphics from frozen records. Numerical modes (`meter`, `native`, `prediction`, `scale`) retain their R5 protocols and should be run on a copy to preserve evidence.

Compilation directories, Python caches, and temporary slide exports are disposable. They are excluded from the publication delta. Historical results, including all comparison methods and unresolved outcomes, remain available; older publication generators are not the active build path. The inherited 60-file availability gap is recorded in the R5 inventory and is unaffected by this writing-only revision.
