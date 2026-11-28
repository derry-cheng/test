# AI data-center demand-response verification

A retrospective public-trace study of workload verification, executable demand-response contracts, and power-system feasibility. The project is in [`ai_dc_dr_verification_tsg_complete/`](ai_dc_dr_verification_tsg_complete/).

| Entry | Contents |
|---|---|
| [Manuscript PDF](ai_dc_dr_verification_tsg_complete/paper/main.pdf) | Current IEEE journal manuscript |
| [November 29 review](ai_dc_dr_verification_tsg_complete/reports/review/tsg_review_20261129.md) | Critical review and corresponding revision advice |
| [Review-resolution record](ai_dc_dr_verification_tsg_complete/reports/review/tsg_resolution.md) | C1–C5 and editorial-item status with evidence |
| [Project overview](ai_dc_dr_verification_tsg_complete/README.md) | Current results, information domains, and verification commands |
| [Project structure](ai_dc_dr_verification_tsg_complete/PROJECT_STRUCTURE.md) | Authoritative files and directory roles |

Current evidence spans Experiments 33–40. The November 29 additions cover conditional queue prediction, common-meter settlement, capacity quotation with native quadratic generation costs, and complete-horizon AC verification of the new dispatch. Exp40 retains 48 quotations with 24 strict admissions on one independent day/network condition. Its predeclared 50% quotation raises purchased service by 70.4% to 0.786334 MWh with a minimum native-AC margin of USD 1.634202. The earlier Exp37 111.9% quantity increase belongs to its original piecewise-linear cost model. Aggregate settlement F1 is 0.620294; the requested F1 > 0.9 and all-metric superiority remain unachieved.

Source code, experiments, result records, reports, and manuscript assets have separate directories. Numerical work is limited to 20 CPU cores; current drivers use one to four single-thread workers. Hash-verified lossless restoration preserves all original result and witness bytes.
