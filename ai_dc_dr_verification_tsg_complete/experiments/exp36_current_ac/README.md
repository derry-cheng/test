# Current-profile AC verification

This experiment evaluates the **new November task schedules** from the frozen `closing_core` and `closing_joint` spatial-contract runs. It retains the complete comparison domain and verifies both the no-event reference and the returned event schedule. It is independent of the historical 10,332-cell AC archive.

The source workload and DC scheduling decisions are read without modification. The `core` and `joint` labels identify two frozen baseline estimators; `joint_spatial_risk`, `temporal_risk`, and `spatial_cost` identify scheduling methods. They are separate comparison axes.

## Domain and physical assumptions

The declared domain contains 36 parent cells: two estimators, three dates (61, 88, 114), two case9 rating regimes, and three scheduling methods. Each parent contributes five planning scenarios and one separate realized replay. Both the no-event and event roles are retained.

For each complete profile and role, the earliest maximum-total-load event slot and the earliest maximum-total-load recovery slot are selected before AC solving. The same selected slot is used for intact operation and all six topology-connected single-line outages. Internal zero-based outage indices are 1, 2, 4, 5, 7, and 8; `-1` denotes the intact network. Generator-isolating outages remain outside the connected-network model according to the frozen topology rule.

Native active and reactive demand use the source experiment's event/recovery multipliers. Data-center active demand is the already-scaled source profile; the adapter applies no further replication. The additional reactive demand assumes a lagging power factor of 0.95, shared by every method. This is a declared electrical benchmark assumption.

The planning layer has 5,040 declared AC cells; the realized layer has 1,008. Four fixed-site parent cells have no returned trajectory: days 88 and 114 under congested ratings, for each estimator. Their 560 planning and 112 realized AC cells remain explicit `trajectory_unavailable` rows. They are neither deleted nor counted as numerical AC failures.

## Active plan and two reactive-control settings

Every snapshot obtains one preventive DC security-constrained generation vector using the intact network and all connected line outages. Each nonreference generator retains this active-power value across contingencies. The original reference generator supplies AC loss compensation within its native active and reactive limits.

The native-setpoint layer solves Newton AC power flow with the public case's generator voltage setpoints. It checks generator P/Q limits, both-end line apparent power, all bus-voltage bounds, nonreference active-power preservation, and the independent complex nodal balance residual. These results are preserved in `results/planned` and `results/realized`.

The corrective-reactive layer admits contingency-specific generator reactive power and voltage-setpoint adjustment within the same native bounds. It does not change any task, active load, reactive load, line rating, shunt, transformer, or nonreference generator active power. Exact linear equality rows fix each nonreference \(P_g\) to its preventive DC value. AC optimal power flow supplies a feasible nonlinear witness; its native cost only chooses among the allowed reference-loss and reactive solutions. A successfully checked solution is a feasibility certificate, with no claim of global nonlinear optimality.

An already certified native-setpoint point also satisfies the broader corrective-reactive constraints, so its certificate is retained by electrical-input hash. The remaining inputs receive the same bounded nonlinear solve chain. This reduces duplicate computation while preserving every declared row. Corrective results are in `results/planned_reactive` and `results/realized_reactive`.

## Frozen evidence and numerical checks

`protocol.json` freezes the native-setpoint domain, assumptions, and Newton budgets. `reactive_protocol.json` freezes the additional reactive-control policy after the native-setpoint results were known. The latter is recorded as a retrospective control-policy amendment.

Each native layer's `input_freeze.json` binds all source trajectories, source code, protocol, manifests, and electrical arrays by SHA-256 before its AC solve. Each corrective layer's `protocol_freeze.json` binds the unchanged inputs, source certificates, and corrective solver. `summary.json` records all final output hashes, counts, and run time.

The upstream case9 generator array has integer dtype. The adapter converts all electrical matrices to float64 before assigning fractional preventive generation and before solving the AC equations. The first implementation attempt exposed this issue through its independent balance check. Its exact original runner, protocol, inputs, and diagnostics are retained under `results/intermediate/integer_dtype_attempt`; none of those attempted results is used as physical evidence.

`verify.py` is a read-only release check of source/output hashes, full-domain identity, both roles, unchanged original electrical bounds and inputs, and every newly saved nonlinear witness. It reconstructs complex AC balance independently from the witness arrays. It also checks the reference generator against its original P limits.

## Reproduction

From the project root, verify the released evidence with:

```bash
python experiments/exp36_current_ac/verify.py
```

The clean-output execution sequence is:

```bash
python experiments/exp36_current_ac/run.py --stage freeze --layer planned
python experiments/exp36_current_ac/run.py --stage freeze --layer realized
python experiments/exp36_current_ac/run.py --stage solve --layer planned --workers 2
python experiments/exp36_current_ac/run.py --stage solve --layer realized --workers 2
python experiments/exp36_current_ac/reactive_recourse.py --layer planned --workers 2
python experiments/exp36_current_ac/reactive_recourse.py --layer realized --workers 2
python experiments/exp36_current_ac/verify.py
```

Freeze commands refuse to overwrite an existing frozen layer. Solve commands resume only within the identical saved input and source hashes. All workers restrict numerical libraries to one thread, and the experiment uses at most two workers.

## Interpretation

The final counts and numerical extrema are recorded in [FINAL_RESULTS.md](FINAL_RESULTS.md). The panel certifies the specified peak-event and peak-recovery snapshots for the returned profiles and connected outages under the declared reactive-control capability. The complete-cycle DC ledger covers every saved time interval. The AC panel's two snapshot rules do not certify every interval of that horizon.
