# Project structure

| Directory | Role |
|---|---|
| `code/src/` | Scientific models, optimization and independent certificate evaluators |
| `code/scripts/` | Scientific verification and compatibility utilities |
| `code/publication/` | Publication-only table/plot/diagram generators and editorial audit |
| `code/publication/templates/r7/` | Retained editable PowerPoint templates used for the R8 diagrams |
| `experiments/` | Versioned research protocols and experiment drivers |
| `configs/` | Declared study settings |
| `data/` | Original data and documented derived inputs |
| `results/` | Immutable scientific results and numerical witnesses |
| `reports/revision_r8/` | Editorial validation, manifests, visual review and change report |
| `paper/` | Active ten-page article, bibliography, tables and vector figures |
| `paper/supplement/` | Mathematical proofs and complete comparison panels |
| `tests/`, `code/tests/` | Scientific regression tests |

Active publication entrypoint: `run_publication.sh`. Retained research entrypoint: `run_revision.sh`. Publication commands do not call experiment drivers. Historical numerical results stay in versioned directories to preserve provenance and reproduction dependencies. Cached bytecode, temporary rendering profiles and TeX intermediates are omitted from the release.
