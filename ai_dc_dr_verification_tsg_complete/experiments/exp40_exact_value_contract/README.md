# Native generation-cost-certified contracts

This experiment integrates full-horizon native quadratic generation cost, task resource cost and the unchanged procurement price into the discrete schedule/quantity problem. It addresses the difference between the earlier ten-segment SCED accounting model and the original MATPOWER cost polynomials. Every existing Exp33, Exp37 and Exp39 result remains unchanged; their previously reported economic quantities retain their original model scope.

## Model and information domain

The declared population is the original five-task, 108-slot nominal day114 cohort, four frozen estimators and two scheduling methods. The four estimators are the existing core, existing Joint, and the 14/28-day conditional service-law interfaces. The spatial and fixed-site controls use identical task identities, signed runtime allowances, deadlines, power and GPU limits, transfer rules, five stress scenarios, accuracy budgets, mean/tail false-credit budgets and price of USD10/MWh. The source programs and task inputs are hashed in each suite's `protocol_freeze.json`.

The native-cost optimizer compiles all original spatial-contract constraints through the original solver interface, then appends exact closed-meter payout rows and certified generation-cost rows. Unconstrained quadratic economic dispatch has an affine generator allocation and a scalar quadratic total-demand cost. Tangents provide event-cost lower bounds for a global quotation upper bound. Secants provide event-cost upper bounds for a feasible quotation, together with the affine dispatch's generator and N−1 constraints. The upper-bound optimization keeps the original schedule domain and omits the additional affine-dispatch restrictions. Reference costs use independently reconstructable primal/dual bounds. In this observed nominal domain, all reference dispatches satisfy the unconstrained KKT allocation and every connected-contingency constraint.

The 24-segment cost representation has a full-horizon uniform error bound of USD0.00484093 per scenario. An independent hand-derived integer example and a dense uniform envelope check test the model. The additional eight AC-valued quotations follow the fixed-schedule formula in `planning_ac_quotation/protocol.json`; the USD0.01 strict AC margin changes the largest fixed-schedule quantity by at most0.001MWh. The generation costs used for AC valuation are the native operating costs of the certified feasible witnesses.

## Execution and chronology

`run.py --stage plan --suite SUITE` produces each suite's upper/lower capacity solves and ten declared offer decisions. `run.py --stage freeze` binds all forty decisions. `export_planning_ac.py` freezes the five-scenario new-native-Pg interface, after which `ac_native/run.py` evaluates all planning AC inputs. `freeze_ac_quotes.py` applies the already declared formula to all eight estimator/method candidates. `score.py` reads the actual ledger only after those eight quantities are frozen and retains all48 quotations. The actual new-native-Pg interface is separately frozen for complete-horizon AC evaluation. `finalize_score.py` joins the resulting certificates to each quotation after checking exact physical-load and generator-input identities.

This is a retrospective refinement. The original day114 outcomes had been examined in previous revisions. An independent auditor also inspected the newly frozen original forty offers' actual DC results before the eight additional AC-valued quantities were finalized. `planning_ac_quotation/exposure_scope.json` records that fact. The eight-quantity function uses only the frozen planning scenarios, native planning dispatch, complete planning AC witnesses and the fixed quotation rule. All original forty and additional eight quantities remain in the final ledger.

The final scientific ledger is `final_results/all_contract_results.csv`; capacity certificates are in `final_results/capacity_bounds.csv`. Complete per-topology costs for all48 quantities appear in `ac_native/all_offers/all_offer_fixed_topology_values.csv`. The original raw scoring ledger remains in `scoring/`. The experiments, mathematical implementation, frozen evidence, reporting code and paper-facing numerical extracts are separately identifiable by their paths and source hashes.

## Reproduction

The stored suite freezes deliberately prevent overwriting a completed experiment. Reproduction should use a fresh output directory or checkout. Planning uses one solver thread per process and at most four concurrent processes. The all-slot AC solves use two single-thread processes. No training or multi-day solve is required.

The independent mathematical and planning audit is `reports/reproducibility/audit_exp40_native_value.py`. AC feasibility is independently rechecked by `ac_native/run.py --stage verify`, and the separate `ac_native/extend_offer_values.py` reconstructs all48 quotation-to-certificate mappings and all336 fixed-topology economic margins.
