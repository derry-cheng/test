# Verifiable data-center demand-response contracts

## Current checkpoint: recovered December 8 revision

The main branch now preserves 17 recovered December 8 artifacts: four method
modules, eight result tables, two editable figures, one methodology chapter
and two archived test logs. Each original file is stored losslessly and listed
with a SHA-256 digest in the submission manifest.

**This is a partial research checkpoint, not a completed manuscript release.**
The complete experiment drivers, supporting AC modules, frozen inputs,
electrical witnesses, regression-test sources and final manuscript are not
all available. The December 1 manuscript bundle is retained unchanged;
December 8 draft components are separated to avoid mixing versions.

- [December 8 status and remaining C1-C5/M1-M5 work](ai_dc_dr_verification_tsg_complete/reports/revision_20261208/README.md)
- [Verified file manifest](ai_dc_dr_verification_tsg_complete/reports/revision_20261208/submission_manifest.json)
- [Recovered draft components](ai_dc_dr_verification_tsg_complete/paper/revisions/revision_20261208/README.md)

The archived 205-pass and 3-pass test logs are from prior runs; numerical
experiments and the complete test suite were not rerun for this publication.
All-metric superiority, F1 above 0.9 and TSG submission readiness are not claimed.

---

# Verifiable data-center demand-response contracts

## Previous checkpoint: recovered December 3 revision

The main branch preserves ten recoverable revision artifacts: two temporal-AC Python sources, seven numerical result files and one archived test log. The two per-offer score tables are stored losslessly as XZ files; the included script restores their original CSV bytes and checks their SHA-256 digests.

**This is a partial research checkpoint, not a completed manuscript release.** The revised manuscript and several supporting modules, protocols and electrical ledgers were not available for this submission. Their absence is recorded explicitly rather than replaced by older files.

The recovered witness summary reports that all 34 historical admitted spatial schedules have independently validated fixed-site witnesses and no task migration. The December 1 manuscript's 27.9% difference must therefore not be cited as evidence of spatial flexibility. Historical manuscript and result files are retained for traceability.

| Entry | Contents |
|---|---|
| [Chinese revision status](ai_dc_dr_verification_tsg_complete/reports/revision_20261203/README.md) | Submitted artifacts, corrections and remaining gaps |
| [Submission manifest](ai_dc_dr_verification_tsg_complete/reports/revision_20261203/submission_manifest.json) | File hashes, table dimensions and missing dependencies |
| [Project guide](ai_dc_dr_verification_tsg_complete/README.md) | Restore command and directory roles |
| [Historical manuscript status](ai_dc_dr_verification_tsg_complete/paper/README.md) | Scope of the unchanged December 1 PDF/source |

No all-baseline/all-metric superiority, F1 above 0.9 or completed joint temporal-AC validation is claimed by this checkpoint.
