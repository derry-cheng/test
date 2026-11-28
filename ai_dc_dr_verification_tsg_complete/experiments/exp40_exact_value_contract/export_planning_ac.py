#!/usr/bin/env python3
"""Freeze eight candidate plans and their new native dispatch before AC work."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "code/src"), str(ROOT / "vendor")]
import run as experiment
import numpy as np
import pandas as pd
from native_network import NativeNetwork
from network import FrozenNetwork


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    out = HERE / "planning_ac_quotation"
    (out / "inputs").mkdir(parents=True, exist_ok=True)
    manifest_path = out / "dispatch_inputs_frozen.json"
    if manifest_path.exists():
        raise FileExistsError("The planning AC interface is already frozen")
    overall = json.loads((HERE / "results/all_decisions_frozen.json").read_text())
    sources = {str(Path(__file__).relative_to(ROOT)): sha(Path(__file__)),
               str((HERE / "native_network.py").relative_to(ROOT)): sha(HERE / "native_network.py"),
               str((HERE / "results/all_decisions_frozen.json").relative_to(ROOT)): sha(HERE / "results/all_decisions_frozen.json")}
    entries = []
    for suite, frozen_hash in overall["suites"].items():
        folder = HERE / "results" / suite
        frozen_path = folder / "decisions_frozen.json"
        assert sha(frozen_path) == frozen_hash
        frozen = json.loads(frozen_path.read_text())
        cfg_path = folder / "protocol_freeze.json"
        cfg = json.loads(cfg_path.read_text())["protocol"]
        plans = pd.read_csv(folder / "planning_results.csv")
        assert sha(folder / "planning_results.csv") == frozen["planning_results_sha256"]
        assert sha(cfg_path) == frozen["protocol_freeze_sha256"]
        for path in [frozen_path, cfg_path, folder / "planning_results.csv"]:
            sources[str(path.relative_to(ROOT))] = sha(path)
        for method in ["joint_spatial_risk", "temporal_risk"]:
            chosen = plans[(plans.method == method) & (plans.offer == "economic_capacity_100pct")].iloc[0]
            path = folder / "trajectories" / f"{chosen.cell}.npz"
            assert sha(path) == frozen["trajectory_hashes"][path.name]
            sources[str(path.relative_to(ROOT))] = sha(path)
            data = dict(np.load(path, allow_pickle=False))
            regime = next(r for r in cfg["regimes"] if r["name"] == chosen.regime)
            network = FrozenNetwork(data["event_mask"], branch_rating_factor=regime["branch_rating_factor"],
                background_event=cfg["network_background_load_event_factor"], background_recovery=cfg["network_background_load_recovery_factor"],
                site_buses=cfg["network_site_bus_internal_indices"])
            native = NativeNetwork(network)
            event_generation = []
            native_savings = []
            for reference, profile in zip(data["baseline_scenarios_mw"], data["returned_profiles_mw"]):
                value, pg = native.value(reference, profile)
                event_generation.append(pg[1]); native_savings.append(value["full_saving_usd"])
            data["event_generation_mw"] = np.asarray(event_generation)
            data["native_dc_scenario_savings_usd"] = np.asarray(native_savings)
            profiles = data["returned_profiles_mw"]
            event = data["event_mask"]
            physical = float(((data["baseline_scenarios_mw"] - profiles)[:, :, event].sum(axis=(1, 2))*.25).min())
            frozen_meter_reference = np.minimum(data["estimated_baseline_mw"], data["baseline_scenarios_mw"].mean(axis=0))
            payable = float((np.maximum(frozen_meter_reference[None]-profiles, 0.)[:, :, event].sum(axis=(1, 2))*.25).min())
            resource = float(data["resource_cost_usd"])
            native_fixed_capacity = max(0., min(physical, payable, (min(native_savings)-resource)/10.))
            key = suite + "__" + method
            target = out / "inputs" / f"{key}.npz"
            np.savez_compressed(target, **data)
            entries.append(dict(key=key, suite=suite, method=method, day=114, regime="nominal", cell=chosen.cell,
                path=str(target.relative_to(ROOT)), sha256=sha(target), source_trajectory=str(path.relative_to(ROOT)),
                source_trajectory_sha256=sha(path), protocol_freeze=str(cfg_path.relative_to(ROOT)),
                source_feasible_quantity_mwh=float(chosen.service_commitment_mwh),
                resource_cost_usd=resource, price_per_mwh_usd=10.,
                physical_quantity_mwh=physical, closed_payable_quantity_mwh=payable,
                native_dc_fixed_schedule_capacity_mwh=native_fixed_capacity,
                scenarios=5, horizon_slots=len(event), roles=["no_event", "event"]))
    protocol = dict(version="planning-ac-fixed-schedule-quotation-v1", heldout_labels_read=False,
        scope="An additional fixed-schedule quotation determined solely from all five planning scenarios and full-horizon native AC cost witnesses.",
        scenarios=5, topologies="intact plus all six original connected single-line outages held fixed throughout the horizon",
        price_per_mwh_usd=10., strict_margin_usd=.01,
        quantity_rule="min(physical delivery, frozen closed-meter payable volume, native DC fixed-schedule economic capacity, minimum planning scenario/outage AC saving minus unchanged resource cost and $0.01 divided by $10/MWh)",
        optimization_scope="Largest payable quotation on each already frozen candidate schedule, with a $0.01 strict AC margin. Global MILP capacity bounds remain a separate result.",
        retention="Eight additional quotations; preserve all original forty offered quantities and their decisions unchanged.",
        physical_model="Unchanged Exp39 physical limits, float64, power factor, outage domain and Q/V corrective policy; new native quadratic Pg for both roles and both methods.",
        scoring_order="Freeze this interface, solve all planning AC inputs, determine and freeze the eight additional quotations, then read the realized scoring ledger.")
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2)+"\n")
    sources[str((out / "protocol.json").relative_to(ROOT))] = sha(out / "protocol.json")
    manifest = dict(frozen_at_utc=pd.Timestamp.utcnow().isoformat(), heldout_labels_read=False,
        source_sha256=sources, entries=entries, ready=True)
    manifest_path.write_text(json.dumps(manifest, indent=2)+"\n")
    print(json.dumps(dict(ready=True, cells=len(entries), scenarios_per_cell=5, input_manifest=str(manifest_path))))


if __name__ == "__main__":
    main()
