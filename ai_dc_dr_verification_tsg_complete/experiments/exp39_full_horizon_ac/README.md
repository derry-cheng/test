# Full-horizon AC verification

This experiment extends the current two-peak AC audit to **every saved event and recovery interval**, using the same returned task trajectories. It retains the same four-site mapping, native nine-bus network, 0.95 lagging data-center power factor, preventive N−1 DC active plan, native physical bounds, and bounded reactive correction policy.

The domain contains the same 36 parent cells: two reference estimators, three days, two network regimes, and three scheduling methods. Each parent retains both the no-event and event role, its complete 97/99/108-slot horizon, intact operation, and all six connected single-line outages. The complete denominator is **51,072 slot–outage cells**. **45,276 cells** have returned trajectories and all pass the independent AC checks. The remaining **5,796 cells** inherit missing parent schedules and remain in the denominator. These repeated time/method/outage cells are not independent observed days.

There are **364 byte-distinct electrical inputs**. Hash-based reuse solves each exact input once and maps its result to every declared occurrence. All 364 saved AC witnesses were independently rechecked for unchanged demands and original limits, nonreference active-power equality, apparent-power limits, and nodal balances. Maximum apparent loading is 0.9982435; maximum nodal-balance residual is 1.302×10⁻⁷ MVA; maximum nonreference active-power deviation is 1.421×10⁻¹⁴ MW. No available input remains numerically unknown or violates a physical bound. Two single-thread workers took approximately 5.46 seconds for the AC solve and result aggregation on the recorded runtime; input construction and independent verification are separate stages.

The check certifies the complete **realized** horizon of these fixed schedules. The existing five-scenario planning audit remains a peak-snapshot check. Economic values remain those of the preventive DC dispatch ledger; the AC witnesses supply feasibility, not a new claim of globally optimal AC economics.

## Reproduction

Run from the project root in a fresh output directory for freezing. Existing frozen results can be verified directly.

```bash
python experiments/exp39_full_horizon_ac/run.py --stage freeze
python experiments/exp39_full_horizon_ac/run.py --stage solve --workers 2
python experiments/exp39_full_horizon_ac/run.py --stage verify
```

`protocol.json` is the pre-solve domain. `results/input_freeze.json` binds every source trajectory and the exact numerical inputs. The complete results are in `results/ac_cell_results.csv`; unique solver results and saved voltage/generation/flow witnesses are stored separately. `results/independent_verification.json` records the exact-domain and physical checks. Source and output hashes are verified before either solving or verification.
