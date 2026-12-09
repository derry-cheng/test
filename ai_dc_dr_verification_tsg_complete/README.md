# Verifiable demand-response contracts for spatially coupled data centers

## Active revision: 2026-12-09

The active manuscript is `paper/main.pdf`; its exact sources, plots, tables and reference list are bound by `paper/build_manifest.json` and `paper/results_manifest.json`. The original IEEE two-column style and editable PowerPoint diagrams are retained. The December 1 paper is archived losslessly under `artifacts/archive/paper_20261201.tar.gz` and is no longer the active manuscript.

This release reconstructs the recovered R2 research sources at commit `37fedbb499c7d79fc86326c2c41a2b064549d008` and adds independent task/electrical/cost validation, physical event-meter credit bounds, dependent-date risk bounds, rolling convex calibration comparisons, complete-job metering reconstruction and strengthened matched DC-market controls. The primary saved optimization is revalidated, while the supplementary 390 DC comparisons and the new calibration/measurement/coverage calculations are executed in this revision. Historical and newly executed quantities are distinguished in the report.

Scientific targets remain explicit: universal metric superiority, forecast overlap above 0.9, prospective forecast-budget compliance, and a measured facility-level counterfactual are not established. Real author names and affiliations must be supplied before submission. Computational integrity and a ten-page PDF do not establish journal acceptance.

## Reproduce

Use Python 3.13 and the pinned numerical dependencies in `requirements-revision.txt`. Build tools require PDFLaTeX, BibTeX, Poppler and LibreOffice. The checked environment is recorded in `reports/revision_20261209/environment.txt`. Font dependencies are identified by name/hash only; no font files are distributed. The frozen optimization drivers retain their vendored PYPOWER 5.1.19, while the new independent checks use installed PYPOWER 5.1.21; exact import paths and versions are recorded in `reports/revision_20261209/runtime_imports.json`.

```bash
python -m pip install -r requirements-revision.txt
bash run_revision.sh check
bash run_revision.sh audit
bash run_revision.sh recompute
bash run_revision.sh market
bash run_revision.sh paper
```

`check` validates the saved release and executes the test suite. `audit` reconstructs full task paths, AC transitions, conic dual bounds and payments without regenerating original integer-search outcomes. `recompute` additionally repeats rolling convex calibration, identity-linked measurements and controlled risk coverage. `market` resumes all predeclared supplementary DC conditions, applies the registered planning-only common-incumbent closure, and scores every frozen decision. Existing conditions are reused only with their saved inputs and recorded source hashes. To conduct a new scientific protocol, use a new revision output directory rather than altering the frozen evaluation set.

All numerical libraries use one thread; the supplementary optimization uses two processes. The tested execution environment has a 4 GiB memory limit. Earlier four-worker memory termination, its recovery and successful completed conditions are preserved in the experiment log; a completed condition is never removed for an unfavorable scientific outcome.

## Layout

| Directory | Role |
|---|---|
| `code/src/aicdr/revision/` | Scientific methods: physical credit, date-block risk, exact scheduling interfaces, chronological AC/DC and dual validation |
| `code/scripts/` | Release and integrity checks |
| `experiments/revision_20261209/` | Active experiment drivers; no model implementation is hidden in a report |
| `results/revision_20261209/` | New fits, measured-job census, complete comparison panels, paired statistics and numerical certificates |
| `results/revision_20261208_r2/contracts/` | Immutable recovered inputs, task plans and electrical witnesses used by the fresh audits |
| `reports/revision_20261209/` | Fresh logs, environment, revision response, visual checks and release verification |
| `paper/` | Active LaTeX manuscript, bibliography, bound tables, PDFs and editable diagrams |
| `tests/` and `code/tests/` | Regression tests; 42 new December-9 cases are in `tests/test_revision_dec09.py` |
| `data/` | Public measured-power shards, scheduler identity source and processed input provenance |
| `artifacts/archive/` | Historical manuscript and superseded entrypoints; retained for traceability |

## Evidence boundaries

The core panel has 3,538 offered rows, 1,110 planning commitments and 671 settlements across its predeclared methods and conditions. It contains correlated method/regime exposures rather than that many independent source dates. The main small-cohort comparison uses 65 source dates and 130 paired date/regime conditions per method and service domain. The strengthened DC comparator contains 520 conditions across four domains; the original raw DC scores remain separately available.

All core AC evidence is independently reconstructed: 45,290 path references represent 11,662 distinct full trajectories, including initial and terminal transitions. The 64,638 stored conic cost duals support independently recalculated conservative reference costs; these are lower bounds, not global nonconvex AC optima. Full job measurements cover 278 node jobs, with 28 GPU jobs as a subset. Job-level task replay and measured facility demand response remain different observation domains.

The complete Chinese response and remaining scientific requirements are in `reports/revision_20261209/revision_response_zh.md`. Machine-readable release status is in `reports/revision_20261209/current_delivery_verification.json`.
