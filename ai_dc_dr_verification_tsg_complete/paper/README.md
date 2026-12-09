# Active IEEE TSG manuscript

`main.tex` is the unique current entrypoint and `main.pdf` its compiled output. The manuscript uses IEEEtran journal 10 pt, an abstract of 238 words, 34 references, five figures and five tables. `authors.tex` deliberately requires real names and affiliations from the authors before submission.

Build from the project root with `bash run_revision.sh paper`. Alternatively run `python paper/generate_revision_assets.py --export-diagrams` followed by `bash paper/build.sh`. The two PPTX files in `figures` are the canonical editable framework/detail diagrams. The three quantitative figures are rebuilt from complete result tables and original physical arrays. No diagram source is regenerated from scratch during normal builds.

`bind_revision_results.py` checks complete panel sizes before populating comparison tables. `results_manifest.json` records every bound numerical source. `record_build.py` records the PDF, LaTeX, bibliography, diagrams, font dependency hashes and build versions. The verifier rejects missing object references, more than ten pages, unembedded fonts, superseded spatial claims, changed source hashes and project size of 4 GB or more.

The historical manuscript is preserved outside the active build under `artifacts/archive/paper_20261201.tar.gz`. Submission readiness is kept false while actual author information and the outstanding scientific requirements in the Chinese revision response remain unresolved.
