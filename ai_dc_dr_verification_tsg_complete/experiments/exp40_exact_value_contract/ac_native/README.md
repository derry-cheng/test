# Complete-horizon AC verification and native-cost accounting

This layer consumes Exp40's frozen native quadratic dispatch and task
profiles. It uses Exp39's numerical solver and independent physical verifier
with the original bus, generator, branch, power-factor and reactive-recourse
settings. Nonreference active generation is fixed to the new exported plan;
the reference unit balances losses within its original limits. The original
Exp39 PWL generation and witnesses keep their historical role.

## Information order and complete domain

The planned input manifest is
`../planning_ac_quotation/dispatch_inputs_frozen.json`. The eight estimator
and method candidates contain the same physical profiles and native active
plans. Their 60,480 declared contract exposures map to 7,560 canonical
scenario/role/slot/outage cells and 301 unique complete electrical inputs.
All five scenarios, both roles, all 108 quarter-hour intervals, intact
operation and the six connected line outages are retained. Every unique
input is solved and independently checked under the same numerical rules.

The additional eight quotation amounts are frozen before the actual export
is read by this layer. The corresponding actual manifest is
`../scoring/actual_dispatch_inputs_frozen.json`. Its 12,096 declared exposures
map to 1,512 canonical cells and 70 unique electrical inputs. Both layers
have full physical certification. These are repeated contract exposures;
the underlying complete day/regime remains day 114 under nominal ratings.
The retrospective exposure history is retained in
`../planning_ac_quotation/exposure_scope.json`.

## Cost and contract interpretation

For each scenario and one topology held fixed over the full horizon, the
cost calculation uses the frozen native generator polynomials on the saved
feasible AC outputs. A topology's value is the integrated no-event cost
minus event cost. Resource cost and the offer's actual capped payment then
determine its economic margin. Event savings, recovery costs and margins
always refer to that same complete topology. These values describe feasible
dispatch policies; AC optimal savings require a separate optimization and
bound analysis.

`planned/results/fixed_topology_values.csv` retains all 280 scenario/topology
pairs for the eight candidates. The fixed-schedule quotation also respects
the existing physical, payable and native-DC quantity caps and the declared
USD 0.01 AC margin. The largest planning quantities remain visible in the
actual evaluation.

`all_offers/byte_identity_bridge.csv` verifies every original and additional
offer against its canonical actual site profiles, event mask and both
native generator plans. The associated 336-row fixed-topology table retains
all 48 offers and seven topologies. Its intersection with the original
workload, verification, settlement and operator checks yields 24 complete
admissions among the original 40 offers and zero among the additional eight
largest planning quotations. No quantity is revised from the actual result.

## Authoritative manuscript inputs

`all_offers/all_offer_worst_topology_values.csv` supplies all six quantities
per estimator/method. The manuscript case selects the previously declared
50% quotation under `closing_queue14` and `joint_spatial_risk`.
`paper_queue14_fixed_and_half.csv` contains its comparison with the fixed
request; `paper_queue14_worst_topology_slots.csv` contains their common
108-slot task loads, system loads and native AC cost differences at the
binding intact topology. The higher quantity is 0.786334 MWh versus
0.461483 MWh, a 70.3929% increase, with a USD 1.634202 minimum margin.
The case retains its uncapped executed-cohort F1 separately from both
aggregate verification domains.

## Reproduction

Restore compact artifacts and use the read-only release audit for the
published evidence:

```bash
python code/scripts/restore_compact_artifacts.py
python code/scripts/run_revision_checks.py --audit-only
```

Each layer's `input_freeze.json`, AC `summary.json`, independent verification
and valuation summary bind source arrays and output hashes. Full solver
reconstruction belongs in an isolated copy, including the timestamped
verification and all-offer mapping outputs. The stage order is `freeze`,
`solve --workers 2`, `verify`, then `value`; freeze requires the appropriate
`--source-manifest` and refuses an existing frozen layer. Two single-thread
workers are the maximum. After both layers and the independent contract
ledger exist, `extend_offer_values.py` produces the full offer bridge and
manuscript tables. The shared solver's source and original evidence
directories are unchanged.
