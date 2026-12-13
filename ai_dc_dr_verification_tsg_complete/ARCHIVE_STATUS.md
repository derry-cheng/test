# Active and historical evidence — R7

The active manuscript is `paper/main.pdf`, R7, December 12, 2026. Its build manifest binds the PDF to current source and tables. Earlier manuscripts and reports are historical snapshots; their status does not override R7.

The fresh R7 regression passes 285 tests with five retained warnings. New work includes 42 observation designs, 168 continuous-box conditions, 12 integer solves, 138 forecast fits and 84 measured-profile electrical replays. New algebraic certificates and complete populations pass `code/scripts/verify_r7.py`. The release contains the exact at-run integer solver snapshot and the documented post-run unresolved-policy guard.

The inherited binary inventory still has 706 present and 60 absent original objects: 18 market task plans, 14 heavy conic arrays and 28 measured-network arrays. R7 freshly reruns the 28 measured-network jobs, saving replacement functional evidence under `results/revision_r7/measured_replay/`; absent historical byte identities are not declared restored. The inventory explicitly records this distinction.

Historical controls and unique outcomes remain available for comparison. Cleanup removes only caches and redundant compilation intermediates; active build logs are preserved under the R7 report. Legacy result payloads live under `results/legacy`, and `code/scripts/restore_legacy_links.py` recreates compatibility aliases.

No remote branch was changed by this local revision. No downloaded wheel archive, virtual environment, Git history or font binary is included in the project distribution.
