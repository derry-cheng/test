# Verifiable demand-response contracts for spatially coupled data centers

## Active manuscript: R8 editorial and visualization revision

The current article is `paper/main.pdf` (10 IEEE pages, 10 pt body, 246-word abstract, 35 references, five figures and five tables). `paper/supplement/supplement.pdf` contains the mathematical and experimental supplement (15 pages). Editable native PowerPoint sources are in `paper/figures/`.

This revision changes writing, notation, visual communication and publication organization. It performs **no new scientific experiment**, training or optimization. All 29,409 files in the frozen R7 scientific snapshot retain their SHA-256 values. R7's 285-test / five-warning regression is an inherited result, not a new R8 test run.

## Publication

```bash
bash run_publication.sh build    # regenerate tables and compile the PDFs
bash run_publication.sh figures  # redraw figures from frozen observations
bash run_publication.sh all      # figures, PDF compilation and editorial audit
bash run_publication.sh audit    # structure, cross-references, PPT and integrity checks
```

Python publication dependencies are listed in `paper/requirements-publication.txt`. The system additionally requires TeX Live, BibTeX, Times-compatible URW fonts, and LibreOffice Impress. No font binaries are distributed.

## Research evidence

`run_revision.sh` retains the R7 experiment commands and their original data domains. Those commands were not run for R8. Full source data, frozen experiments and results remain in their respective directories. Each plot and table has a source manifest. The prior scientific acceptance record remains in `reports/revision_r7/acceptance.json`; editorial validation does not close the unresolved prospective-risk, facility-envelope or external-comparison questions.

## Organization and checks

`PROJECT_STRUCTURE.md` describes the directory roles. `reports/revision_r8/revision_report_zh.md` maps the requested editorial changes to the implementation. `reports/revision_r8/editorial_audit.json` records page counts, references, figure/table checks and scientific integrity. `reports/revision_r8/visual_review.md` documents rendered-page inspection.

Author names and affiliations require the authors' real information before submission. The anonymous author placeholder has not been replaced with invented identities. Historical scientific evidence is preserved; disposable caches and compiler intermediates are removed from the delivery.
