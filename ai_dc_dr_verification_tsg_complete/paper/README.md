# Active manuscript and supplement

`main.tex` is the only active main-manuscript entrypoint. The R6 editorial build is ten IEEE double-column pages with a 195-word abstract, 34 references, five figures and five tables. The supplement is in `supplement/` and retains complete derivations and additional controls.

From the project root, run `bash run_revision.sh editorial` to bind the frozen numerical tables and compile both PDFs without regenerating graphics. Run `bash run_revision.sh paper` to rebuild the editable PPT diagrams, redraw the three result plots from frozen records, export the diagrams with LibreOffice, and compile both PDFs. Neither command launches research experiments.

Current publication helpers live under `code/publication/`: `update_tables.py`, `create_diagrams.py`, `render_results.py`, and `audit_manuscript.py`. The older generators are retained solely for historical reproducibility and are not called by the current build. The two authoritative editable diagrams are `figures/fig0_framework.pptx` and `figures/fig_method_detail.pptx`. Their PDF exports are the copies included in the paper.

`build_manifest.json` binds source and graphic hashes to the PDF. `results_manifest.json` and `reports/revision_r6/result_figure_manifest.json` identify every frozen numerical input. The final audit checks an exact ten-page main manuscript, abstract/reference counts, every equation/figure/table cross-reference, embedded fonts, and native editable diagram shapes. Build caches may be removed safely; scientific results must be retained.

Author names, affiliations, and final submission disclosures require author confirmation. `reports/revision_r6/submission_checklist.md` records the applicable official requirements and remaining scientific acceptance states.
