# Unified contract theory and implementation alignment

Status: mathematical integration note for the November 2026 revision. This note records required conditions and evidence obligations. It does not declare experimental closure before the new runs finish.

## Central correction

The old execution bridge used a returned execution trajectory as a candidate baseline in `[execution - event_meter]+`. That role is appropriate only if the returned trajectory is explicitly a no-event baseline witness. A schedule executed during the response event must instead enter the consumption side of `[no_event_baseline - execution]+`. New experiments must freeze these roles before optimization and retain both the original false-credit metric and any newly introduced delivery-shortfall metric.

The manuscript integration fragment is `reports/review/source_fragments/contract_theory.tex`. It uses the prefix `uc:` for equation labels and requires no packages beyond the existing mathematical packages. It is an integration draft, not a statement that every optional network epigraph is already implemented.

## Objects and units

| Object | Meaning | Availability | Unit |
|---|---|---|---|
| Independently issued task record | Task identity, admitted work, resource and site eligibility | Before commitment | Mixed task metadata |
| `b0` | No-event reference under an independent paired execution | Scoring only, or declared scenario before commitment | MW |
| `bhat` | Estimated no-event baseline | Before commitment | MW |
| `bcon` | Frozen contractual baseline ceiling | Before commitment | MW |
| `p(z)` | Event consumption from selected task blocks | Planned before commitment; realized afterward | MW |
| `pmet` | Closed event meter | After event | MW |
| `Q` | Committed response energy | Before event | MWh |
| `F` | False credit relative to the independent no-event reference | Scoring or finite-scenario validation | MWh |
| `L` | Commitment shortfall `max(Q - delivered, 0)` | Scoring or scenario optimization | MWh |
| `DeltaV` | Signed complete-cycle network operating-cost savings | Scenario planning and final validation | USD |

`F` and `L` cannot be substituted for one another in comparisons. They correspond to over-crediting and under-delivery, respectively. The same event meter and no-event reference must be used for all estimators being compared.

## C1: Same-profile execution contract

Replace the positive target-load slot-price bridge by an explicit exact optimization model. The return value is the selected start and destination for every task, and all profiles are reconstructed from those selections. Require positive response energy at participating sites and retain recovery and destination rebound for network valuation.

The new code must check task completion, contiguity, resource capacity, electrical capacity, link bandwidth, release/deadline constraints, response service, and risk budgets on that same return value. If the security dispatch is a post-solve admission check, the paper must describe it that way; a check after optimization is not a joint network optimization constraint.

Evidence required: a positive service contract under nontrivial capacity and spatial constraints; fair same-information temporal-only and relaxed/aggregate comparison; solver status and gap; independent reconstruction of the complete profile; all-cell risk and network checks. Global optimality is conditional on certified termination and is separate from an empirical accuracy result.

## C2: Original verification loss retained

The false-credit identity gives a useful meter-independent calibration bound:

`F_h(bhat, meter; b0) <= dt * sum_event positive_part(bhat - b0)`.

The proof is pointwise positive-part monotonicity and 1-Lipschitz continuity. Bounds on the sum and top-k mean of the right side transfer to any matched event meter. This supports a modular design without making a baseline prediction depend on an unseen meter. It also makes the need for an independent no-event reference explicit.

The implemented spatial model additionally enforces the original risk directly. The exact cellwise identity is `F_cell = min(positive_part(bhat - b0), positive_part(bhat - p(z)))`. Because the baseline difference is fixed and the returned event profile is affine in the task decisions, two binary disjunctions per active cell enforce this equality independently of the objective. Mean and worst-k scenario bounds are then exact finite MILP rows. The same task decision and the same scenario profile are used for positive service and false-credit checks.

The proposed method, total-only ablation, tail-only ablation, and matched non-risk predictor must retain the same training information, task population, reference, meter, and scoring horizon. Any new delivery-shortfall risk is an additional metric. Claiming gain from renaming the existing false-credit measure would leave C2 unresolved.

Evidence required: train/validation/evaluation separation; no retuning on the final evaluation segment; positive and negative baseline error; original overlap precision/recall/F1; mean and top-k false credit; under-credit; paired interval estimates. No theorem guarantees simultaneous strict improvement over every baseline on all these objectives.

## C3: Independent reference and declaration deviations

For paired replay, the no-event and event run share tasks and exogenous power realizations, while their scheduling policies differ by the response signal. The no-event execution is independent of the fitted baseline. This is a controlled trace-based simulation, not observed utility-event identification.

A declaration-integrity property is available only if the independently issued service record fixes the accepted task identity and service entitlement. A perturbation to untrusted request fields then leaves the canonical inputs and constraints unchanged; with deterministic tie-breaking and the same meter, the output and payment are unchanged. Hashing the claimant's own inflated record alone does not establish this premise.

Evidence required: the actual independent fields and their provenance; task joins; fixed-work deviations in requested runtime, requested GPUs and windows; rejected/invariant fields and changed accepted fields distinguished; comparison of payment and the cost of the deviation. The property is limited to the declared attack set and does not establish general incentive compatibility.

## C4: Common spatial and power semantics

Use destination-and-start binary variables `z[j,d,start]`, site eligibility, transfer delays and bandwidth. Fixed carry-in tasks preserve their already executed start and site. Both aggregate controls and the integer model must use the same destinations and migration assumptions when being compared.

Resource reservation (GPU count and runtime upper bound), calibrated expected power, and realized power remain distinct quantities. A native electrical nameplate upper bound may constrain feasible operation; it should not be treated as measured fixed task power. A coarse power lattice is valid only if inputs are actually quantized to that lattice and the approximation error is measured. Continuous empirical power coefficients remain exact in a MILP with linear objectives and constraints; a quadratic accuracy constraint needs an exact compatible solver or an explicitly bounded formulation.

The November source audit confirms a minute/second mismatch in the historical loader: Slurm numeric `timelimit` is in minutes. Both conversion sites now use one minute-aware helper. New workload archives and serialized fraction models carry schema `2026-11-slurm-minutes`; default reads reject historical unitless archives. The retained DCGM energy counter is also separated from `mean_GPU_power × scheduler_duration`, which is reconstructed complete-duration GPU energy under a representative-average assumption. Full source checks, unit evidence, regression scope, and historical-result implications are recorded in `reports/review/unit_audit.md`.

Evidence required: fitting-period calibration and independent task-level validation; runtime and energy error distributions; resource/nameplate versus calibrated central scale; complete-cycle energy and task-completion checks; migration paths; same-profile node mapping.

## C5: New business property and scope

The substantive claim should concern the ability to admit a positive response contract whose workload, verification and network conditions hold on the same returned decision. The supporting propositions are (i) original false-credit transport through calibrated baseline error; (ii) declaration-field invariance under an independent canonical service record; (iii) contiguous spatial execution with direct delivery constraints; (iv) complete-cycle value admission on the returned profile.

A security dispatch epigraph can prove a lower bound on signed savings. If baseline cost `C0_s` is finite and an event dispatch `g_s` is feasible with `cost(g_s) <= C0_s - Vmin_s`, then optimal event cost is at most `cost(g_s)` and savings are at least `Vmin_s`. Each scenario's baseline must be security-feasible. The existence of a workload-feasible profile alone cannot establish this.

Fixed-site scheduling is a restricted subset of spatial scheduling. At the same task data, service commitment, risk and network limits, a globally optimized spatial solution weakly improves the identical cost objective. This does not imply strict empirical dominance in unrelated error, runtime and risk metrics; those remain experimental questions.

## Manuscript details to reconcile

1. Replace the undefined `qobs` with the properly defined gross meter-backed response or define it once and use it consistently.
2. Name the MWh product response energy. If a capacity product is retained, introduce a MW commitment and capacity price separately.
3. Reserve one symbol per role: use a bold PTDF matrix instead of reusing the day-count `H`, a bold bus incidence instead of overlap `M`, and separate the meter symbol from the tail count.
4. Add security-feasibility of the cap/reference across every claimed conversion scenario to the nonemptiness premise.
5. Keep total and top-k false credit in energy units. Clearly state whether the tail samples are operating days or uncertainty scenarios and use distinct notation for the two.
6. Retain the original field-level metrics and matched baseline semantics when adding new contract delivery results.
7. Replace the old method's development history by the final algorithm and move diagnostic lineage into the review record. This does not authorize suppressing adverse completed runs.
8. Update the first-phase minimum MSE from `1.98e-7` to `1.796875e-7` (or rounded `1.80e-7`) wherever the old experiment is still cited.

## Integration audit of the rewritten model and method

The rewritten `system_model.tex` and `methodology.tex` were checked against the active calibration and spatial-contract modules. The exact nested-loss identity, the two-binary equality formulation, the mean/top-k epigraph, the direction of the convex nodal-price bound, and the feasible-dispatch value certificate are mathematically consistent. Fixed-site feasible-set inclusion proves weak improvement of the same globally optimized cost objective under identical constraints.

The following integration requirements were sent to the manuscript owner. They are stated separately from experimental outcomes.

| Topic | Required mathematical statement | Implementation alignment |
|---|---|---|
| Runtime reservation | `theta + U_j <= deadline_j` and GPU occupation through `theta + U_j`, with every scenario runtime at most `U_j` | The spatial solver now accepts a separate declared reservation; the executable power block still uses scenario runtime |
| Queue allowance | `deadline_j = release_j + U_j + queue_allowance_j` | Queue time cannot enlarge the allocation runtime itself |
| Actual execution | A reservation guarantees resource capacity and completion for a realized runtime at most `U_j`; power/network/risk guarantees retain their specified scenario scope | Independent realized replay must still recompute power-sensitive checks |
| Scenario calibration | Describe the active protocol's pre-evaluation calibration blocks and sample unit | Online calibration uses validation-day aggregate residual ratios; these are not individual-task coverage quantiles |
| Issuer authority | After validation, retrieve all estimator and solver inputs from the issuer-owned canonical record | `authorize_declaration` now returns a canonical copy and discards participant-injected prediction fields |
| Network role | Affine-policy rows constrain the selected schedule; economic N-1 dispatch admits that saved schedule afterward | Do not describe the separate redispatch as jointly optimized task scheduling |
| Positive net value | A gross-value lower bound becomes a net-admission threshold only after subtracting the specified resource costs and payment liability | Retail electricity transfers, waiting/migration resource costs, social surplus, and commercial net value need distinct ledger definitions |
| Credit overlap | The F1 denominator is undefined only when both submitted and reference totals are zero | One-sided zero credit has F1 equal to zero |
| Symbols | Commitment time and generator output require distinct symbols | Use `t_c` for the gate or a separate generator-output symbol |

The source-unit change affects the two deadline-ledger fixtures and the three `load_workload` calls in historical core tests; these have been updated without changing stored result numbers. Saved runtime-witness tests reconstruct immutable arrays directly and remain historical checks. The documented `tests/run_tests.py` suite also passed after the unit correction.

## Checked primary literature

### Direct related work to add

Yujian Ye, Ding Ma, Yizhi Wu, Heng Hu, Xi Zhang, Chuan Liu, and Dezhi Xu, “Harvesting spatial-temporal load migration flexibility of data centers: A chance-constrained bi-level optimization model with endogenously formed risk-reflective locational prices,” Applied Energy, vol. 402, Part B, article 126971, January 2026. DOI: `10.1016/j.apenergy.2025.126971`.

Primary publisher record: https://www.sciencedirect.com/science/article/pii/S0306261925017015?dgcid=rss_sd_all

The publisher record confirms the authors, 2026 issue date, chance-constrained electricity-computation model and risk-reflective prices. This supports a precise distinction between scheduling/price uncertainty and the present verification-loss/execution-identity problem. It does not establish that all details of the new verification contract already exist there.

Suggested BibTeX:

```bibtex
@article{ye2026harvesting,
  author = {Yujian Ye and Ding Ma and Yizhi Wu and Heng Hu and Xi Zhang and Chuan Liu and Dezhi Xu},
  title = {Harvesting Spatial-Temporal Load Migration Flexibility of Data Centers: A Chance-Constrained Bi-Level Optimization Model With Endogenously Formed Risk-Reflective Locational Prices},
  journal = {Applied Energy},
  volume = {402},
  pages = {126971},
  year = {2026},
  doi = {10.1016/j.apenergy.2025.126971}
}
```

### Exact source publication for the HPCA release

The active raw files belong to the 2022 HPCA release. Its primary author repository explicitly identifies both `scheduler_data.csv` and `dcgm.csv` and supplies the publication below. Adding this citation and Ye et al. would bring the existing 32-item bibliography to 34. This source citation is more directly relevant than adding a calibration theorem that is not implemented.

Primary sources: [IEEE publication](https://doi.org/10.1109/HPCA53966.2022.00093) and [authors' dataset/code repository](https://github.com/lbaolin/HPCA22_SuperCloud).

```bibtex
@inproceedings{li2022supercloud,
  author = {Baolin Li and Rohin Arora and Siddharth Samsi and Tirthak Patel and William Arcand and David Bestor and others},
  title = {{AI}-Enabling Workloads on Large-Scale {GPU}-Accelerated System: Characterization, Opportunities, and Implications},
  booktitle = {2022 IEEE International Symposium on High-Performance Computer Architecture (HPCA)},
  pages = {1224--1237},
  year = {2022},
  doi = {10.1109/HPCA53966.2022.00093}
}
```

### Optional reference only if the implemented calibration uses it

Anastasios N. Angelopoulos, Stephen Bates, Adam Fisch, Lihua Lei, and Tal Schuster, “Conformal Risk Control,” International Conference on Learning Representations, 2024.

Primary proceedings: https://proceedings.iclr.cc/paper_files/paper/2024/hash/f3549ef9b5ff520a7e41ff3cc306ab2b-Abstract-Conference.html

Author manuscript: https://arxiv.org/abs/2208.02814

The method controls expected monotone loss under its statistical assumptions. A chronological empirical calibration alone does not meet those assumptions automatically. Do not cite this work as a source of a guarantee unless the implemented procedure and data conditions match it.

```bibtex
@inproceedings{angelopoulos2024conformal,
  author = {Anastasios N. Angelopoulos and Stephen Bates and Adam Fisch and Lihua Lei and Tal Schuster},
  title = {Conformal Risk Control},
  booktitle = {International Conference on Learning Representations},
  year = {2024},
  url = {https://openreview.net/forum?id=33XGfHLtZg}
}
```
