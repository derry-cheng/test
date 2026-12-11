# Task-coupled, measurement-conditioned demand-response contracts

## Current revision: R5, December 9, 2026

The active ten-page IEEE manuscript is `paper/main.pdf`; mathematical derivations and complete supplementary controls are in `paper/supplement/supplement.pdf`. The Chinese revision and scientific acceptance report is `reports/revision_r5/revision_response_zh.md`.

R5 adds meter-conditioned task-age support certificates, an observability condition, a source-equation QoS-CVaR control, chronological whole-profile envelope checks, and exact integer-formulation strengthening. New outputs include 525 measurement configurations / 4,725 support optimizations, 120 source-equation checks / 108 native-domain capacity programs, 138 additional rolling forecast fits, and 12 equal-budget actual-task programs. The full regression has 278 passing tests and three warnings.

These outputs do not establish uniform metric dominance, raw forecast F1 above 0.9, prospective risk compliance, or synchronized facility-level envelope coverage. The measured 95% certified-energy fraction uses declared meter bands; the retained original forecast F1 is 0.624124. Read `reports/revision_r5/acceptance.json` for separate scientific acceptance states.

## Reproduction

Install the versions in `requirements-r5.txt` in an isolated environment. TeX and LibreOffice are separate build dependencies. Numerical libraries are constrained to one thread; the scale command uses two workers.

```bash
bash run_revision.sh check
bash run_revision.sh verify
bash run_revision.sh meter
bash run_revision.sh native
bash run_revision.sh prediction
bash run_revision.sh scale
bash run_revision.sh paper
```

The optimizer-free `verify` command re-evaluates all new meter-support duals, complete cohort counts, native-control records and frozen scale-plan hashes. Re-run numerical experiments on a copy to preserve delivery evidence. The paper's tables and new chart are bound to their current result inputs.

## Delivery and inherited availability

The delivery uses separate ZIP packages for the core project, public data, frozen task evidence and historical dependencies. Extract all packages into the same destination; each shares the root `tsg_revision_r5`. These are independent ZIP archives, not binary split volumes. Consult the delivery manifest for file sizes and SHA-256.

All R5 input and output files used by its new experiments are included. The current session recovered the R4 lightweight delivery and retained source/task archives, not the former large R4 package. Of 766 inspected inherited dependencies, 706 are available and 60 are absent: 18 market-control task plans, 14 heavy conic arrays and 28 measured-network arrays. Their numerical summaries retain their R4 provenance. Exact unavailable paths are in `reports/revision_r5/inherited_evidence_availability.csv`; no replacement bytes or newly rerun R4 results are claimed. This R5 delivery was published to GitHub main on December 11, 2026. The publication scope and byte-verification record are in `reports/publication_r5_20261211/publication_scope.md`.

See `PROJECT_STRUCTURE.md` for the directory map and `DATA.md` for original dataset provenance. No font binaries are distributed.
