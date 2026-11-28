# Conditional workload law linked to executable contracts

This extension carries the Experiment 38 conditional job law into the exact
spatial contract. It keeps the original three dates, both network regimes,
accepted task identities, five full-horizon power/runtime scenarios, resource
reservations, deadline rules, risk-energy anchor, risk budgets and accuracy
budget. The only changed prediction input is the estimated event baseline.
The original 160-offer quotation experiment remains unchanged.

The 14- and 28-day conditional forests export exact expected occupied power
for each task at eight ages after execution starts. Placing these curves at
the original gate-time reference starts gives the event baseline. The same
forest law generates the aggregate queue forecast in Experiment 38, while
that forecast also simulates queue waiting and carry-in state. These two
placement rules are recorded as different scheduling domains. The exported
`joint` columns are a compatibility alias for the marginal law and do not
import aggregate settlement-mixture weights.

The eight-bin curve is used only for event-time baseline MSE, original
false credit and settlement. Every accepted task remains in the model,
including tasks whose full declared runtime exceeds two hours. Their full
execution energy, runtime, resource reservation and recovery come from the
original full-horizon scenarios and the independent realized ledger.

## Frozen evaluation

The extension contains 24 maximum-capacity cells and 48 offered-contract
cells: two history windows, three dates, two network regimes, two scheduling
methods and the original fixed quantity or 25% of spatial capacity. The two
methods face the same offered quantity. All decisions and capacity witnesses
are saved and hashed before realized scoring.

| Result | 14-day law | 28-day law |
|---|---:|---:|
| Offered-contract cells | 24 | 24 |
| Strict complete-contract admissions | 4 | 4 |
| Independent admitted day/network condition | Nominal day 114 | Nominal day 114 |
| Fixed-request procured quantity | 0.461483 MWh | 0.461483 MWh |
| Capacity-based procured quantity | 0.977903 MWh | 0.977903 MWh |
| Realized uncapped credit overlap F1 on that execution | 0.896655 | 0.849033 |
| Realized baseline MSE on that execution | 0.012966 MW² | 0.030602 MW² |
| Realized conservative margin at the capacity-based quantity | 0.368742 USD | 0.368742 USD |

Across both candidates, 20 of 48 offers return feasible integer schedules;
eight pass the original complete scenario and realized acceptance rule.
The eight admissions represent one independent day/network condition with
paired estimators, scheduling methods and procurement rules. The two law
forecasts retain the old risk limits, under which day 88 has no feasible
spatial or fixed-site execution. The 14-day law also exceeds the unchanged
planning-accuracy budget on day 61. These cells remain in all denominators.

The capacity solves take 8.391 seconds in total; offered cost minimizations
take 12.579 seconds, with a maximum of 1.182 seconds. The contract results
demonstrate the forecast-to-execution-to-settlement interface on its retained
domain. They are separate from the 65-day aggregate forecast and settlement
scores.

## Independent checks

`results/interface_limit_audit.json` verifies all eight conditional-input
hashes, matches every offered cell to its unchanged original risk/accuracy
limits, and reconstructs the task-to-event-reference interface. The largest
interface residual is \(2.22\times10^{-16}\) MW; every original budget and
population-scale difference is zero. The independent numeric audit also
reconstructs every saved offer, verifies frozen capacity witnesses and reruns
all 24 capacity cells.

Run the extension and its checks from the project root:

```bash
python experiments/exp37_capacity_quotation/run_queue_interface.py --stage plan
python experiments/exp37_capacity_quotation/run_queue_interface.py --stage score
python experiments/exp37_capacity_quotation/audit_queue_interface.py
```

The runners reject an already frozen planning destination. Current source
hashes and both execution domains are recorded in `protocol.json` and the
per-suite freezes.
