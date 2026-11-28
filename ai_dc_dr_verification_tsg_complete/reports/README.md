# Review and reproducibility records

The current review is [review/tsg_review_20261129.md](review/tsg_review_20261129.md), paired with the [C1–C5 resolution record](review/tsg_resolution.md). The [manuscript PDF](../paper/main.pdf) and [project overview](../README.md) are the publication and experiment entry points.

| Location | Purpose |
|---|---|
| `review/tsg_review_20261129.md` | Current critical review and item-matched revision advice |
| `review/tsg_resolution.md` | Current evidence and status for all review items |
| `review/nov29_independent_experiment_audit.md` | Independent capacity, queue and network assessment |
| `review/nov29_literature_and_visual_review.md` | Literature and manuscript-visual checks |
| `reproducibility/nov29_revision_audit.json` and `.md` | Current release audit with separate evidence, manuscript and scientific status fields |
| `reproducibility/nov29_external_capacity_queue_audit.json` | Independent recomputation of capacity/forecast results and final hash binding |
| `reproducibility/nov29_external_ac_audit.json` | Independent complete-horizon electrical-domain and witness checks |
| `reproducibility/nov29_ac_cost_sensitivity.md` and `.json` | Original piecewise-linear (PWL) versus native quadratic accounting on unchanged DC and AC feasible dispatches |
| `reproducibility/nov29_exp40_independent_planning.json` | Native-cost optimization, cost envelopes, capacity bounds and frozen planning interfaces |
| `reproducibility/nov29_exp40_independent_planned_ac.json` and `nov29_exp40_independent_realized_ac.json` | Independent nodal/branch equations and native-cost checks for new generation plans |
| `reproducibility/nov29_exp40_independent_scoring.json` | Independent all-offer measured-label scoring and exposure chronology |
| `reproducibility/nov29_exp40_storage_roundtrip.json` | All 532 restored files checked byte-for-byte, with prior archives unchanged |
| `reproducibility/source_snapshots/` | Exact historical source bytes used to verify retained scientific outputs |
| `review/archive/`, `archive/` | Superseded reviews and formulation notes with explicit historical scope |

Detailed protocols, solver traces and numerical result files stay with their experiments. The project-level `../audit/` directory retains historical generated audit records. Current test/audit commands are centralized in [tests/README.md](../tests/README.md); a successful integrity check and a scientific performance conclusion remain separate results.

The current Exp33–40 evidence includes Exp40's 48 quantities and 24 strict
admissions on one independent day/network condition. The eight additional
largest planning quantities retain zero actual complete admissions. The
accepted 50% conditional-14-day quotation yields a 70.4% quantity increase
and USD 1.634202 minimum native-AC margin; the earlier 111.9% and USD 0.368742
figures remain within the original Exp37 PWL model. The 65-day common-meter
F1 of 0.620294 and outstanding F1/all-metric goals remain visible in the
current review and resolution record.
