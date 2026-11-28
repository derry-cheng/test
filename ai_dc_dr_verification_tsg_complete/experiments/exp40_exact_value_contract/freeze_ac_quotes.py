#!/usr/bin/env python3
"""Freeze every additional quote from the predeclared planning AC rule."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    out = HERE / "planning_ac_quotation"
    target = out / "quotes_frozen.json"
    if target.exists():
        raise FileExistsError("Additional AC quotations are already frozen")
    interface = json.loads((out / "dispatch_inputs_frozen.json").read_text())
    protocol = json.loads((out / "protocol.json").read_text())
    base = HERE / "ac_native/planned/results"
    valuation = json.loads((base / "valuation_summary.json").read_text())
    bounds = pd.read_csv(base / "quotation_bounds.csv").set_index("quotation_key")
    topology = pd.read_csv(base / "fixed_topology_values.csv")
    sources = {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), out / "dispatch_inputs_frozen.json",
        out / "protocol.json", out / "exposure_scope.json", base / "valuation_summary.json",
        base / "quotation_bounds.csv", base / "fixed_topology_values.csv"]}
    for name, expected in valuation["output_sha256"].items():
        assert sha(base / name) == expected
    rows = []
    for entry in interface["entries"]:
        key = entry["key"]
        case = topology[topology.quotation_key.eq(key)]
        assert len(case) == 35 and case.all_slots_certified.eq(True).all()
        assert len(set(zip(case.scenario, case.outage))) == 35
        resource, price = entry["resource_cost_usd"], entry["price_per_mwh_usd"]
        cap = min(entry["physical_quantity_mwh"], entry["closed_payable_quantity_mwh"],
                  entry["native_dc_fixed_schedule_capacity_mwh"])
        economic_maximum = (float(case.native_ac_saving_usd.min()) - resource) / price
        unguarded = max(0., min(cap, economic_maximum))
        quantity = max(0., min(cap, economic_maximum - protocol["strict_margin_usd"] / price))
        assert abs(quantity - bounds.loc[key, "verified_ac_quotation_mwh"]) <= 1e-12
        assert -1e-12 <= unguarded - quantity <= .001 + 1e-12
        plans = pd.read_csv(HERE / "results" / entry["suite"] / "planning_results.csv")
        row = plans[plans.cell.eq(entry["cell"])].iloc[0].to_dict()
        row.update(cell=f"day114_nominal_{entry['method']}_planning_ac_quantity", offer="planning_ac_quantity",
            quantity_mwh=quantity, service_commitment_mwh=quantity, source_cell=entry["cell"],
            source_trajectory_path=entry["source_trajectory"], source_trajectory_sha256=entry["source_trajectory_sha256"],
            fixed_schedule_zero_margin_quantity_mwh=unguarded, strict_margin_usd=.01,
            maximum_quantity_reserve_mwh=unguarded-quantity,
            minimum_planning_ac_margin_usd=float(case.native_ac_saving_usd.min())-resource-price*quantity,
            fixed_schedule_quotation_certified=quantity>0, actual_outcomes_already_inspected=True,
            heldout_labels_read_by_quotation_function=False,
            minimum_native_margin_lower_usd=10*(entry["native_dc_fixed_schedule_capacity_mwh"]-quantity),
            feasible=quantity>0, optimal=None, status="fixed_schedule_ac_quote_certified" if quantity>0 else "no_positive_fixed_schedule_ac_quote")
        rows.append(row)
        for name in [entry["source_trajectory"], entry["protocol_freeze"], entry["path"]]:
            sources[name] = sha(ROOT / name)
    pd.DataFrame(rows).to_csv(out / "quotation_results.csv", index=False)
    frozen = dict(frozen_at_utc=datetime.now(timezone.utc).isoformat(), cells=len(rows),
        scope="Retrospective fixed-schedule refinement. The original forty offers' actual outcomes were independently inspected; the quotation function reads only frozen planning inputs and all planning AC witnesses.",
        heldout_labels_read_by_quotation_function=False, actual_outcomes_already_inspected=True,
        rule_changed_after_actual_inspection=False, original_forty_decisions_unchanged=True,
        source_sha256=sources, quotation_results_sha256=sha(out / "quotation_results.csv"),
        price_per_mwh_usd=10., strict_margin_usd=.01,
        maximum_quantity_reserve_mwh=max(r["maximum_quantity_reserve_mwh"] for r in rows))
    target.write_text(json.dumps(frozen, indent=2, allow_nan=False)+"\n")
    print(json.dumps(dict(cells=len(rows), frozen=str(target), quantities=[r["quantity_mwh"] for r in rows])))


if __name__ == "__main__":
    main()
