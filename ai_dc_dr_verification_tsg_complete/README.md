# Task-coupled, measurement-conditioned demand-response contracts

## Current revision: R6 editorial and visual revision, December 11, 2026

The active manuscript is `paper/main.pdf`: ten IEEE pages, a 195-word abstract, 34 references, five figures and five tables. The mathematical and reproducibility supplement is `paper/supplement/supplement.pdf`. The Chinese editorial response is `reports/revision_r6/revision_response_zh.md`; its audit and publication checklist are in the same directory.

R6 rewrites the article around the measurement-conditioned contract (MCC), aligns notation and contribution-to-evidence links, redraws two editable vector PowerPoint method figures, and redraws three result figures from frozen records. It retains all primary dates, measurement cohorts, comparison methods, uncertainty intervals, and original scientific results. No new numerical optimization or training experiment is claimed in R6. The 278-pass, three-warning regression remains the archived R5 result, not a fresh R6 run.

The original scientific acceptance states remain in `reports/revision_r5/acceptance.json`. Uniform metric dominance, raw forecast F1 above 0.9, prospective risk certification, synchronized facility envelopes and tight large-instance gaps remain open. The 95% measurement-conditioned energy fraction and raw forecast F1 of 0.624124 retain distinct definitions.

## Reproduction

Install the versions in `requirements-r5.txt` in an isolated environment. TeX and LibreOffice are separate build dependencies. Numerical libraries are constrained to one thread; the scale command uses two workers.

```bash
bash run_revision.sh check
bash run_revision.sh verify
bash run_revision.sh meter
bash run_revision.sh native
bash run_revision.sh prediction
bash run_revision.sh scale
bash run_revision.sh editorial # compile reviewed assets without experiments
bash run_revision.sh paper     # also regenerate graphics from frozen records
```

The optimizer-free `verify` command re-evaluates all new meter-support duals, complete cohort counts, native-control records and frozen scale-plan hashes. Re-run numerical experiments on a copy to preserve delivery evidence. The paper's five tables and three numerical figures are bound to frozen inputs by the R6 manifests.

## Delivery and inherited availability

The delivery uses separate ZIP packages for the core project, public data, frozen task evidence and historical dependencies. Extract all packages into the same destination; each shares the root `tsg_revision_r5`. These are independent ZIP archives, not binary split volumes. Consult the delivery manifest for file sizes and SHA-256.

All R5 input and output files used by its new experiments are included. The current session recovered the R4 lightweight delivery and retained source/task archives, not the former large R4 package. Of 766 inspected inherited dependencies, 706 are available and 60 are absent: 18 market-control task plans, 14 heavy conic arrays and 28 measured-network arrays. Their numerical summaries retain their R4 provenance. Exact unavailable paths are in `reports/revision_r5/inherited_evidence_availability.csv`; no replacement bytes or newly rerun R4 results are claimed. The R5 delivery was published to main as `3bb6fa9f0069aa55beff01adeb834cadfce9d38e`; the R6 delta preserves its numerical evidence.

See `PROJECT_STRUCTURE.md` for the directory map and `DATA.md` for original dataset provenance. No font binaries are distributed.
