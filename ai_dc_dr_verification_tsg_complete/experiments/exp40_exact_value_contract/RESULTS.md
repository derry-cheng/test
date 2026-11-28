# Complete native-cost contract results

## Certified planning quantities

All16 capacity-bound solves reached global MILP optimality. For the core and the two conditional-law interfaces, both the spatial and fixed-site methods have a feasible economic quantity of1.572668153MWh and a global upper bound of1.572762498MWh. The interval width is0.000094344MWh. For the existing Joint estimator, frozen closed-meter payout restricts both methods to1.337321529MWh; the lower and upper quantity bounds agree to solver precision. The spatial and fixed-site solutions are equal in this nominal domain. The independently retained Exp37 day88 spatial comparison concerns a different domain.

The sixteen capacity solves consumed44.06 solver-seconds in aggregate, with a maximum individual duration of5.263 seconds. The original five-scenario task, forecast and budget inputs remain unchanged. Independent replay verified every task assignment, deadline, transfer occupancy, GPU profile, power profile, false-credit value, closed-meter payout and native reference dispatch across all forty original offers.

The complete planning AC calculation retains60,480 estimator/method/scenario/role/slot/outage exposures, corresponding to7,560 canonical scenario-role-slot-outage rows and301 distinct electrical inputs. Every input has a verified feasible AC witness using the new native-cost active-power plan and the original reactive-control policy. The minimum native planning AC saving across every scenario and fixed topology is USD26.88370381. Each quantity is checked against its own full-horizon price and resource ledger.

## Actual full-horizon economics

The actual calculation retains12,096 estimator/method/role/slot/outage exposures, corresponding to1,512 canonical rows and70 distinct electrical inputs. The complete108-slot no-event/event trajectory pair and new generator dispatch are physically identical across the quantity variants. All48 commercial records remain distinct; they describe one independent nominal day114 realization. The minimum native AC saving over the seven fixed topologies is USD19.2975424132 and the unchanged waiting/transfer cost is USD9.8.

The following complete curve uses the ConditionalQueue14 interface and spatial schedule. Its fixed-site control has the same quantities and operating outcomes in this domain. Payments below are actual capped payments, and margins include the full recovery horizon.

| Predeclared quotation | Quantity (MWh) | Payment (USD) | Worst fixed-topology AC margin (USD) | Strict complete admission |
|---|---:|---:|---:|---|
| Original10% reference request | 0.461483016 | 4.614830156 | 4.882712258 | Yes |
| 25% economic-capacity offer | 0.393167038 | 3.931670384 | 5.565872030 | Yes |
| 50% economic-capacity offer | 0.786334077 | 7.863340767 | 1.634201646 | Yes |
| 75% economic-capacity offer | 1.179501115 | 11.795011151 | −2.297468738 | No |
| 100% economic-capacity offer | 1.572668153 | 15.726681535 | −6.229139121 | No |
| Additional planning-AC fixed-schedule quote | 1.572742557 | 15.727425574 | −6.229883161 | No |

The predeclared50% offer increases purchased volume by70.392853% over the unchanged original request, while preserving a USD1.634202 worst-topology realized margin. The existing Joint estimator's50% quantity is0.668660764MWh, with a USD2.810935 realized margin. These are quantity-frontier outcomes on the original task population, price and constraints. The additional planning-AC maximum quantities retain their actual outcomes without re-quotation.

## Denominators and evidence

All48 offers satisfy the planning AC economic and physical conditions. Forty-two satisfy a strictly positive native-DC planning margin; six additional maximum-volume quotations lie at the zero native-DC margin boundary and retain that status separately. Twenty-four of48 pass the complete realized native-DC contract and24 of48 pass the complete realized native-AC contract. All eight additional planning-AC maximum quantities remain in the ledger and none passes the complete realized economic contract. The independent day/regime count is one for every accepted paired quotation.

The original ten-segment PWL result of USD+0.368742 belongs to its original approximate dispatch-cost model. Evaluating the old PWL generator outputs under native quadratic costs exposes a different operating value. Exp40 generates and certifies new native-cost generator outputs for both no-event and event trajectories, for both spatial and fixed-site controls. Its final economic values are tied to those new verified dispatches.

The quotation policies are evaluated retrospectively. `exposure_scope.json` records when the original forty actual results were inspected relative to the additional eight-quotation freeze. All frozen sources, scenarios, generator plans, actual-label inputs, output trajectories and independent audits are separately hash-bound. Scientific performance and evidence integrity remain separate release-audit outcomes.
