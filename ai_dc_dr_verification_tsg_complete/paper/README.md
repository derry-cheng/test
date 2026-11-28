# Current IEEE journal manuscript

[main.pdf](main.pdf) is the current anonymous review manuscript. `main.tex`, `sections/`, `tables/` and `references.bib` are its editable sources. [build_manifest.json](build_manifest.json) binds the compiled PDF to the exact LaTeX, bibliography, IEEE class/style and included graphics.

Read the [November 29 review](../reports/review/tsg_review_20261129.md) and [C1–C5 resolution record](../reports/review/tsg_resolution.md) alongside the paper. Current evidence spans Exp33–40. Gate forecasting, common-meter settlement, task-level execution and full-horizon electrical validation retain their distinct information and cohort scopes. The main economic case uses Exp40's native quadratic generation costs and new active-generation plans: the predeclared 50% quotation gains 70.4% in purchased quantity with a USD 1.634202 minimum fixed-topology AC margin. Earlier Exp37 piecewise-linear results retain their original cost scope.

## Build

Use a standard complete TeX Live installation with pdfLaTeX, BibTeX, PGF/TikZ, PSNFSS and the URW/PostScript font maps. Poppler's `pdftoppm` and `pdffonts` provide plot previews and font inspection. The official `IEEEtran.cls` and `IEEEtran.bst` are included with their licenses. Configure the normal TeX environment so the figure generator and manuscript build resolve the same installation and font maps. From the project root, restore the evidence and regenerate the numerical assets before compiling:

```bash
python code/scripts/restore_compact_artifacts.py
python paper/figures/build_nov29_results.py
bash paper/build.sh
```

The plot exporter uses PGF/pdfLaTeX to embed the same Times family as the manuscript. The build helper makes the bibliography/reference passes, checks unresolved citations and overfull boxes, writes `paper/main.pdf` and records the build manifest. With the committed figures already present, `bash paper/build.sh` rebuilds the document directly. `PAPER_PYTHON` selects the Python interpreter used by the manifest writer. Temporary TeX outputs and page renders belong under the ignored `paper/build_revision/` directory. The manuscript retains the original 10pt IEEE journal class. The editorial targets are ten pages and a 200-word abstract; the final build and review records establish the actual counts.

## Figures and tables

The two method diagrams have editable native PowerPoint sources, vector PDFs and previews under `figures/`. Their builder is `figures/build_contract_diagrams.mjs`; runtime requirements are recorded in that source. The committed vector PDFs are sufficient for a normal manuscript build.

The numerical generator shown above imports shared drawing and TeX-export routines from `build_revision_results.py`. Running that older generator by itself produces the previous experiment selection. `figures/revision_artifact_sources.json` binds every current artifact to its exact result files, filters, units and generator. The release auditor independently recomputes the published verification rows from their declared sources.

The native-cost quantity table retains all six conditional-14-day quotations.
Its cost figure uses `experiments/exp40_exact_value_contract/ac_native/all_offers/`:
`paper_queue14_fixed_and_half.csv` and `paper_queue14_worst_topology_slots.csv`
keep the quantity comparison, event benefit, recovery cost and final margin
on the same 108-slot intact-topology trajectory. Complete inventories retain
48 quantities, 24 strict admissions and the common-meter F1 of 0.620294;
the review records the remaining scientific targets.

Author identities and affiliations remain placeholders for anonymous review. Earlier formulation notes are retained in `../reports/archive/manuscript_before_unit_rebuild/` with their historical scope.
