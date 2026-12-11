# R5 main-branch publication — December 11, 2026

The complete delivered R5 file set is now published under the existing repository root `ai_dc_dr_verification_tsg_complete`. All 29,570 entries of the R5 project manifest plus the manifest itself were byte-verified before publication. The process imported 1,604 changed/new files and reused 27,966 byte-identical file contents from main, including the documented legacy-path reorganization. No delivered R5 file is missing. The verified delivery occupies 1,612,050,972 bytes (approximately 1.61 GB), below 4 GB.

Scientific code, frozen experiment results, both PDFs and editable diagrams are unchanged from the delivered R5 package. The project README alone was updated to reflect publication; its original version is preserved alongside this record. This publication and its two source patches introduce no new experiment or claimed performance improvement.

The archived regression record is 278 passed with three warnings. Publication freshly checks archive CRC, SHA-256 for all delivered files, Python source syntax and staged Git blob identities. It does not rerun the full regression or optimization experiments.

The 60 inherited R4 binary dependencies already absent from the R5 delivery remain absent; their exact scope is in `../revision_r5/inherited_evidence_availability.csv`. Completion of the delivered-file inventory does not close those inherited research dependencies. The scientific acceptance states in `../revision_r5/acceptance.json` remain unchanged, including `scientific_submission_ready=false`.

The source main commit is `114b722e4b493c62c32e3d2e2797e4923ec06235`. The publication uses a normal fast-forward push and preserves the prior Git history. The root README points to the current manuscript, supplement, revision report and acceptance record.
