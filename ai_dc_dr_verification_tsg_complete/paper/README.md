# Active manuscript and supplement

`main.tex` is the only active manuscript entrypoint. `main.pdf` is the reviewed R4 output: 10 IEEE double-column pages, 193-word abstract, 34 references, five figures and five tables. `supplement/supplement.pdf` contains five pages of derivations and reproducibility details.

Run `bash run_revision.sh paper` from the project root. Numerical tables come from `bind_revision_results.py`; result plots come from `generate_revision_assets.py`. Their manifests bind the current CSV/NPZ inputs and one shared date-block bootstrap array. The two PPTX files in `figures/` preserve the reviewed editable templates; export them to their corresponding PDF files after further edits.

The main paper remains conditional on its declared task and measurement envelopes. See the Chinese revision report for open scientific acceptance items. Actual author names, affiliations and contact details must be supplied by the authors before submission.
