# Current regression and release checks

The maintained roots are `tests/` and `code/tests/`. Run from the project root:

```bash
python code/scripts/run_revision_checks.py
```

The helper restores and verifies compact generated inputs, runs both maintained suites with one numerical thread, and invokes the current `aicdr.nov29_release` auditor. `--tests-only` and `--audit-only` select the two stages independently. Test counts and source hashes belong to the actual saved run record rather than a fixed README total.

## Coverage

Current checks cover source-unit conversion and legacy-cache rejection, causal feature and label availability, declaration canonicalization, paired task replay, exact original-credit metrics, integer task/network formulations and independent enumeration, runtime and transfer reservations, procurement ceilings and full-recovery accounting.

The November 29 additions cover negative-release FIFO order, active-task resource release, conditional survival and task-age curve integration, common-meter cancellation, exact fractional-credit optimization against enumeration, zero-service denominators, maximum-quantity witnesses, baseline-independent accuracy exclusions and the release auditor's current-source/manuscript bindings.

`test_nov29_value_contract.py` checks the native-cost quantity formulation with an independent integer example and quadratic-envelope bounds. `test_compact_artifact_restore.py` checks legacy compatibility, byte-exact restoration, refusal to overwrite changed results and rejection of unsafe or altered bundles. The Exp40 release checks reconcile all 48 quotations, 24 strict admissions, one independent accepted condition and every planned/actual fixed-topology result. Scientific targets, including aggregate F1 > 0.9 and all-metric superiority, retain their measured status after an integrity pass.

Independent reconstruction checks have different costs and write timestamped
records. Run them in a reconstruction copy:

```bash
python experiments/exp36_current_ac/verify.py
python experiments/exp39_full_horizon_ac/run.py --stage verify
python experiments/exp37_capacity_quotation/audit.py
python reports/reproducibility/audit_exp40_native_value.py
python reports/reproducibility/audit_exp40_scoring.py
```

The AC verifiers inspect stored electrical inputs and witnesses. The capacity auditor also reruns its maximum-quantity optimization. Exp40's independent AC audit reconstructs nodal/branch equations and native costs from its frozen inputs. Use the release helper's `--audit-only` option for the published saved-evidence check; this preserves scientific freeze records.

## Historical tests

`tests/run_tests.py` remains the deterministic entry point for the older aggregate/declaration study. Historical cache tests explicitly request `allow_legacy=True`; their results retain the archive's input semantics. Current evidence and scientific-performance conclusions come from the scoped Exp33–40 records described in the [result index](../results/README.md).
