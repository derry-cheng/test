# Current IEEE TSG manuscript

`main.tex` and its inputs under `sections/` are the current manuscript.
`main.pdf` is the compiled anonymous review copy. `build_manifest.json`
binds the PDF to its actual TeX, bibliography, official IEEE class/style,
and included figure bytes. The date on a copied file is not used as a
substitute for source identity.

## Build

Install a normal TeX Live distribution with `pdflatex`, `bibtex`, IEEE-compatible
fonts, `microtype`, `mathtools`, `booktabs`, and the standard packages named in
`main.tex`; install Python dependencies from the project `requirements.txt`. The build helper uses ripgrep (`rg`)
to inspect its compiler log.
The official `IEEEtran.cls` and `IEEEtran.bst` are included with their licenses.
From the project root:

```bash
bash paper/build.sh
```

The script makes the bibliography and reference passes, checks unresolved
citations and overfull boxes, copies the final PDF to `paper/main.pdf`, and
writes its content-based build manifest. `PAPER_PYTHON` can select a particular
Python interpreter. Temporary TeX products and page renders stay under the
ignored `build_revision/` directory.

## Figures and tables

The overall framework and destination/start illustration are available as
native editable PowerPoint files, vector PDFs and PNG previews in `figures/`.
The diagrams use editable shapes and text; the PDFs are exported through
LibreOffice with embedded serif fonts. Their builder is
`figures/build_contract_diagrams.mjs`, which uses the installed
`@oai/artifact-tool` runtime selected by `CODEX_PRIMARY_RUNTIME_NODE_MODULES`,
plus `soffice` and `pdftoppm`. Rebuilding the manuscript uses the committed
vector PDFs and does not require that diagram runtime.

The statistical and contract-execution plots, and Tables II–V, are generated
from the actual current experiment outputs:

```bash
python paper/figures/build_revision_results.py
bash paper/build.sh
```

`figures/revision_artifact_sources.json` records the generator, exact input
files, output hashes, filters and units. Table I is bound to the current
source-unit audit and initial fitting metadata. The release auditor
independently recomputes the main verification table.

The manuscript uses the original 10pt IEEE journal class, a 150–200-word
abstract, 35 references, five tables and four figures. Figure 1 and Figure 2
are method diagrams; the remaining figures display calculated experimental
results. The reference-column break uses the official IEEEtran mechanism.
The draft contains no author affiliations or identities because those
submission details have not been supplied.

Current issue resolution is in `../reports/review/tsg_resolution.md`.
Superseded formulation notes have moved to
`../reports/archive/manuscript_before_unit_rebuild/`; they are historical
material. Scientific performance targets remain distinct from formatting
and reproducibility acceptance.
