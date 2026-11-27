# Final manuscript visual and source review

The final `paper/main.pdf` was rendered page by page at 1.6× scale and visually
reviewed after the current diagrams, tables and prose were integrated.
The content hash of the reviewed PDF is
`5d36b86ad332d75576c9bd541e2d794503b5a6ec7b7f7159a339317455101048`.
Its authoritative build inputs and toolchain are in `paper/build_manifest.json`.
The final sentence-level citation check split two three-reference sentences;
pages 1 and 6 were rendered again and checked after those wording changes.

| Pages | Reviewed content | Result |
|---|---|---|
| 1–2 | Title, 191-word abstract, contribution sequence, first-use terms, modeling equations | Two-column IEEE journal geometry preserved; no clipped text or equation collisions observed |
| 3–5 | Conditional curves, exact loss and MILP, allocation semantics, framework and execution diagrams | Equation numbers readable; framework and one-task diagrams match the modeled order and are editable in PPTX |
| 6–7 | Physical units, dataset boundaries, chronological information, statistical and execution results | Table I follows its introductory text; full-work and synthetic-admission assumptions remain in the body |
| 8 | Verification table and frontier, paired intervals, execution/AC comparison tables | Five metric columns reproduce the CSV; labels, markers and intervals are separated; complete denominators are visible |
| 9 | Full-horizon case, economics, integrity table and conclusion | Figure values match the same admitted trajectory and three-stage accounting; captions and axes are readable |
| 10 | References and column balance | 35 references, standard IEEE bibliography font, official column-break mechanism; no unresolved citations |

The PDF contains **10 letter-size pages**, **26 numbered equations**,
**4 figures** and **5 tables**. Every numbered equation, figure and table is
referenced by the recursively expanded source. The compiler's final pass has
no overfull boxes or undefined references. Page-render checks found no
text/line overlap, lost captions, clipped table columns, or unexpected blank
pages. Mathematical text and icons remain vector output in the PDF.

Two native PowerPoint method diagrams use editable shape/text objects, an
embedded serif font, a consistent blue/teal/gold module palette, and no shadows.
The statistical and economic plots use standard scientific plotting code;
they are generated from the exact saved experiment rows and units. Their
source hashes are checked independently of the PDF build.

These checks assess rendering, numerical consistency and source provenance.
Scientific performance is recorded separately in the current release audit
and the C1–C5/M1–M5 report.
