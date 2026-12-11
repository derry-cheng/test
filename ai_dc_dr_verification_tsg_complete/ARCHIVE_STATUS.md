# Active and historical evidence

The active manuscript is `paper/main.pdf`, revision R5 dated December 9, 2026. Its build manifest binds the PDF to the current source and numerical tables. The R4 snapshot is retained under `paper/revisions/r4`; earlier reports describe their own execution versions. Historical claims and historical test totals do not override R5.

The fresh release check passed 278 tests with three warnings. Its log is `reports/revision_r5/release_check.log`. R5 meter supports, native controls, additional forecasts and matched solver records were executed in this revision. Their saved evidence and frozen protocols are retained, including development variants that did not improve the main metric.

The inherited R4 evidence inventory checks 766 referenced binary dependencies: 706 available and 60 missing (18 task plans, 14 cost arrays, 28 measured-network arrays). The current release does not claim to have restored or rerun those missing R4 heavy arrays. See `reports/revision_r5/inherited_evidence_availability.csv`. All new R5 evidence needed for the minimal verifier is present.

Cleanup removes caches and duplicate build products. Frozen inputs and complete outcome denominators are retained. Legacy result payloads live under `results/legacy`; `code/scripts/restore_legacy_links.py` restores their read-only driver aliases without copying the data.

No GitHub branch was modified by this local revision.
