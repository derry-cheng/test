# Same-profile transfer to RTS-24

This stage revalues every complete realized task trajectory saved by Experiment 33 on the 24-bus IEEE Reliability Test System. It never changes the submitted baseline, task start, destination, power, duration, contract budget, or event selection.

The protocol contains two fixed background-load patterns. The thermal-rating factor follows the original nominal/congested case. Every connected finite single-line outage and every interval through complete task recovery is included. The 100 source cells remain in the denominator even when no executable plan or complete scoring ledger exists.

Run after Experiment 33 has written its scoring manifest:

```bash
python experiments/exp35_network_transfer/run.py
```

`results/final/frozen_inputs.json` binds source decisions, realized profiles, and implementation hashes. `transfer_results.csv` reports signed dispatch savings, recovery cost, payment, non-energy operating cost, and the separate economic ledgers. The network result applies to the declared replicated GPU scenario; it is not a measurement of a physical 24-bus utility event.
