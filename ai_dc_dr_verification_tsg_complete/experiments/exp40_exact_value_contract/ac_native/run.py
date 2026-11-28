#!/usr/bin/env python3
"""Freeze, certify and value the new native-Pg Exp40 full-horizon AC inputs."""
from __future__ import annotations

import os
for _key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
             "NUMEXPR_NUM_THREADS", "HIGHS_NUM_THREADS"):
    os.environ[_key] = "1"

import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXP39 = ROOT / "experiments/exp39_full_horizon_ac"
EXP36 = ROOT / "experiments/exp36_current_ac"
_SPEC = importlib.util.spec_from_file_location("exp40_original_ac_solver", EXP39 / "run.py")
solver = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = solver
_SPEC.loader.exec_module(solver)
ac = solver.ac


def selected_layer(layer: str) -> Path:
    # The existing solver/independent verifier operate on HERE/results.
    # Rebinding their output directory does not change their source or physics.
    solver.HERE = HERE / layer
    return solver.HERE / "results"


def source_path(name: str) -> Path:
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"Invalid frozen source path: {name}")
    return path


def freeze(layer: str, manifest_path: Path) -> None:
    out = selected_layer(layer)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "input_freeze.json").exists():
        raise FileExistsError("This AC input layer is frozen; use solve/verify/value")
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text())
    if not manifest.get("ready"):
        raise ValueError("Native dispatch export is not ready")
    if bool(manifest["heldout_labels_read"]) != (layer == "realized"):
        raise ValueError("Planning and realized input availability are inconsistent")
    protocol = json.loads((HERE / "protocol.json").read_text())
    physical = json.loads((EXP36 / "protocol.json").read_text())
    corrective = json.loads((EXP36 / "reactive_protocol.json").read_text())
    sources = dict(manifest["source_sha256"])
    for name, expected in sources.items():
        assert ac.sha(source_path(name)) == expected, f"Native source changed: {name}"
    for path in [manifest_path, HERE / "protocol.json", Path(__file__), EXP39 / "run.py",
                 EXP36 / "run.py", EXP36 / "reactive_recourse.py", EXP36 / "protocol.json",
                 EXP36 / "reactive_protocol.json", ROOT / "code/src/aicdr/ac_common_domain.py",
                 ROOT / "vendor/pypower/runpf.py", ROOT / "vendor/pypower/runopf.py"]:
        sources[str(path.relative_to(ROOT))] = ac.sha(path)
    base = ac.benchmark_case()
    outages = [-1] + ac.connected_outages(base)
    assert outages == [-1, 1, 2, 4, 5, 7, 8]
    entries = manifest["entries"]
    assert len(entries) == 8 and len({x["key"] for x in entries}) == 8
    arrays = {"base_mva": np.array(base["baseMVA"])}
    parents, domain, cases, trajectory_signatures = [], [], {}, {}
    expected_scenarios = 5 if layer == "planned" else 1
    for index, entry in enumerate(entries, 1):
        path = source_path(entry["path"])
        assert ac.sha(path) == entry["sha256"]
        sources[entry["path"]] = entry["sha256"]
        cfg_path = source_path(entry["protocol_freeze"])
        sources[entry["protocol_freeze"]] = ac.sha(cfg_path)
        cfg = json.loads(cfg_path.read_text())["protocol"]
        inputs = np.load(path, allow_pickle=False)
        event = np.asarray(inputs["event_mask"], dtype=bool)
        nt = len(event)
        assert nt == 108 and int(event.sum()) == 8
        profiles = {"no_event": inputs["baseline_scenarios_mw"],
                    "event": inputs["returned_profiles_mw"]}
        pgs = {"no_event": inputs["reference_generation_mw"],
               "event": inputs["event_generation_mw"]}
        for role in profiles:
            assert profiles[role].shape == (expected_scenarios, 4, nt)
            assert pgs[role].shape == (expected_scenarios, 3, nt)
            assert np.isfinite(profiles[role]).all() and np.isfinite(pgs[role]).all()
        sites = np.asarray(cfg["network_site_bus_internal_indices"], dtype=int)
        background = np.where(event, cfg["network_background_load_event_factor"],
                              cfg["network_background_load_recovery_factor"])
        regimes = {x["name"]: x for x in cfg["regimes"]}
        factor = float(regimes[entry["regime"]]["branch_rating_factor"])
        physical_signature = hashlib.sha256()
        for values in (profiles["no_event"], profiles["event"], pgs["no_event"], pgs["event"],
                       event, sites, background, np.array([factor])):
            physical_signature.update(np.asarray(values, dtype=np.float64).tobytes())
        trajectory_signatures[entry["key"]] = physical_signature.hexdigest()
        for scenario in range(expected_scenarios):
            parent = dict(parent_id=f"{entry['key']}/scenario{scenario}",
                          quotation_key=entry["key"], estimator=entry["suite"],
                          source_cell=entry["cell"], day=int(entry["day"]),
                          regime=entry["regime"], method=entry["method"], scenario=scenario,
                          horizon_slots=nt, trajectory_available=True,
                          availability_reason="available", source_npz_sha256=entry["sha256"])
            parents.append(parent)
            for role in ("no_event", "event"):
                for slot in range(nt):
                    profile = profiles[role][scenario, :, slot]
                    pg = pgs[role][scenario, :, slot]
                    electrical = ac.benchmark_case()
                    electrical["branch"][:, ac.RATE_A] *= factor
                    electrical["bus"][:, ac.PD] *= background[slot]
                    np.add.at(electrical["bus"][:, ac.PD], sites, profile)
                    electrical["bus"][:, ac.QD] *= background[slot]
                    np.add.at(electrical["bus"][:, ac.QD], sites,
                              profile * np.tan(np.arccos(physical["data_center_power_factor"])))
                    electrical["gen"][:, ac.PG] = pg
                    electrical["gen"][:, ac.QG] = 0.0
                    assert abs(pg.sum() - electrical["bus"][:, ac.PD].sum()) < 1e-6
                    for outage in outages:
                        case = copy.deepcopy(electrical)
                        if outage >= 0:
                            case["branch"][outage, ac.BR_STATUS] = 0
                        digest = ac.case_hash(case, pg)
                        cases.setdefault(digest, (case, pg.copy()))
                        domain.append(dict(parent, role=role, slot=slot, outage=outage,
                            input_status="available", interval="event" if event[slot] else "recovery",
                            total_load_mw=float(electrical["bus"][:, ac.PD].sum()),
                            ac_case_sha256=digest))
        print(json.dumps(dict(stage="freeze", layer=layer, percent=round(index / 8 * 100, 1),
                              parents=len(parents), unique_cases=len(cases))), flush=True)
    for digest, (case, pg) in cases.items():
        for name in ("bus", "gen", "branch", "gencost"):
            arrays[f"{digest}_{name}"] = case[name]
        arrays[f"{digest}_shared_pg"] = pg
    pd.DataFrame(parents).to_csv(out / "parent_manifest.csv", index=False)
    pd.DataFrame(domain).to_csv(out / "common_domain_manifest.csv", index=False)
    np.savez_compressed(out / "frozen_electrical_inputs.npz", **arrays)
    ac.dump(out / "source_dispatch_snapshot.json", manifest)
    ac.dump(out / "input_freeze.json", dict(
        protocol=dict(protocol, roles=["no_event", "event"], layer=layer),
        physical_protocol=physical, reactive_protocol=corrective,
        frozen_at_utc=ac.utc(), source_sha256=sources, connected_outages=outages,
        declared_parents=len(parents), declared_cells=len(domain), unique_cases=len(cases),
        candidate_trajectory_signatures=trajectory_signatures,
        distinct_physical_trajectory_sets=len(set(trajectory_signatures.values())),
        canonical_scenario_role_slot_outage_cells=(len(set(trajectory_signatures.values())) *
                                                  expected_scenarios * 2 * 108 * len(outages)),
        heldout_labels_read=(layer == "realized"), ac_solver_called_before_freeze=False,
        input_hashes={name: ac.sha(out / name) for name in (
            "parent_manifest.csv", "common_domain_manifest.csv", "frozen_electrical_inputs.npz",
            "source_dispatch_snapshot.json")}))


def native_cost(pg: np.ndarray, cost: np.ndarray) -> float:
    assert np.all(cost[:, 0] == 2) and np.all(cost[:, 3] == 3)
    return float(np.sum(cost[:, 4] * pg**2 + cost[:, 5] * pg + cost[:, 6]))


def value(layer: str) -> None:
    out = selected_layer(layer)
    frozen = json.loads((out / "input_freeze.json").read_text())
    verification = json.loads((out / "independent_verification.json").read_text())
    assert verification["complete_domain_exact"] and verification["all_output_hashes_match"]
    summary = json.loads((out / "summary.json").read_text())
    for name, expected in summary["output_sha256"].items():
        assert ac.sha(out / name) == expected
    manifest = json.loads((out / "source_dispatch_snapshot.json").read_text())
    ledger = pd.read_csv(out / "ac_cell_results.csv")
    arrays = np.load(out / "frozen_electrical_inputs.npz", allow_pickle=False)
    witness = np.load(out / "ac_witnesses.npz", allow_pickle=False)
    value_cache = {}
    maximum_analytical_error = 0.0
    for row in ledger.drop_duplicates("ac_case_sha256").itertuples():
        if not row.certificate_success:
            continue
        digest = row.ac_case_sha256
        cost = arrays[digest + "_gencost"]
        pg0 = arrays[digest + "_shared_pg"]
        pg1 = witness[digest + "_gen"][:, ac.PG]
        c0, c1 = native_cost(pg0, cost), native_cost(pg1, cost)
        ref = int(row.reference_generator_index)
        delta = pg1[ref] - pg0[ref]
        analytical = cost[ref, 4] * (2 * pg0[ref] * delta + delta**2) + cost[ref, 5] * delta
        error = abs(c1 - c0 - analytical)
        maximum_analytical_error = max(maximum_analytical_error, error)
        assert error < 1e-8
        value_cache[digest] = (c0, c1, float((pg1 - pg0).sum()))
    rows, quotes = [], []
    for entry in manifest["entries"]:
        selected = ledger[ledger.quotation_key == entry["key"]]
        cell_rows = []
        for (scenario, outage), group in selected.groupby(["scenario", "outage"]):
            nt = int(group.horizon_slots.iloc[0])
            assert len(group) == 2 * nt
            valid = bool(group.certificate_success.eq(1).all())
            row = dict(quotation_key=entry["key"], suite=entry["suite"], method=entry["method"],
                       scenario=int(scenario), outage=int(outage), horizon_slots=nt,
                       all_slots_certified=valid, resource_cost_usd=float(entry["resource_cost_usd"]))
            if valid:
                costs, losses = {}, {}
                event_mask = None
                for role in ("no_event", "event"):
                    block = group[group.role == role].sort_values("slot")
                    assert block.slot.tolist() == list(range(nt))
                    values = np.array([value_cache[h] for h in block.ac_case_sha256])
                    costs[role] = values[:, :2]
                    losses[role] = float(values[:, 2].sum() * 0.25)
                    event_mask = block.interval.eq("event").to_numpy()
                delta = (costs["no_event"] - costs["event"]) * 0.25
                row.update(native_dc_saving_usd=float(delta[:, 0].sum()),
                           native_ac_saving_usd=float(delta[:, 1].sum()),
                           ac_event_saving_usd=float(delta[event_mask, 1].sum()),
                           ac_recovery_cost_usd=float(-delta[~event_mask, 1].sum()),
                           no_event_ac_cost_usd=float(costs["no_event"][:, 1].sum() * 0.25),
                           event_ac_cost_usd=float(costs["event"][:, 1].sum() * 0.25),
                           no_event_loss_mwh=losses["no_event"], event_loss_mwh=losses["event"])
                if layer == "realized":
                    payment = float(entry["payment_usd"])
                    row.update(payment_usd=payment,
                               net_after_resource_and_payment_usd=row["native_ac_saving_usd"] -
                               row["resource_cost_usd"] - payment)
            cell_rows.append(row)
            rows.append(row)
        assert len(cell_rows) == (5 if layer == "planned" else 1) * 7
        all_valid = all(x["all_slots_certified"] for x in cell_rows)
        quote = dict(quotation_key=entry["key"], suite=entry["suite"], method=entry["method"],
                     scenario_topology_pairs=len(cell_rows), all_slots_certified=all_valid,
                     resource_cost_usd=float(entry["resource_cost_usd"]),
                     price_per_mwh_usd=float(frozen["protocol"]["price_per_mwh_usd"]))
        if all_valid:
            minimum = min(cell_rows, key=lambda x: x["native_ac_saving_usd"])
            quote.update(minimum_native_ac_saving_usd=minimum["native_ac_saving_usd"],
                         minimum_saving_scenario=minimum["scenario"],
                         minimum_saving_outage=minimum["outage"])
        if layer == "planned":
            cap = min(float(entry[k]) for k in ("physical_quantity_mwh", "closed_payable_quantity_mwh",
                                               "native_dc_fixed_schedule_capacity_mwh"))
            margin = float(frozen["protocol"]["strict_margin_usd"])
            if all_valid:
                zero_margin = (quote["minimum_native_ac_saving_usd"] - quote["resource_cost_usd"]) / quote["price_per_mwh_usd"]
                quantity = max(0.0, min(cap, zero_margin - margin / quote["price_per_mwh_usd"]))
                quote.update(fixed_schedule_zero_margin_quantity_mwh=max(0.0, min(cap, zero_margin)),
                             physical_payable_dc_quantity_cap_mwh=cap,
                             strict_margin_usd=margin, verified_ac_quotation_mwh=quantity,
                             minimum_margin_at_quotation_usd=quote["minimum_native_ac_saving_usd"] -
                             quote["resource_cost_usd"] - quote["price_per_mwh_usd"] * quantity)
            else:
                quote.update(verified_ac_quotation_mwh=0.0, quotation_status="unverified_ac_domain")
        elif all_valid:
            quote.update(payment_usd=float(entry["payment_usd"]),
                         minimum_net_after_resource_and_payment_usd=min(
                             x["net_after_resource_and_payment_usd"] for x in cell_rows))
        quotes.append(quote)
    pd.DataFrame(rows).to_csv(out / "fixed_topology_values.csv", index=False)
    pd.DataFrame(quotes).to_csv(out / "quotation_bounds.csv", index=False)
    ac.dump(out / "valuation_summary.json", dict(
        layer=layer, heldout_labels_read=(layer == "realized"), cells=len(quotes),
        fixed_scenario_topology_pairs=len(rows), all_slots_and_fixed_topologies_retained=True,
        interpretation="Native cost differences of certified feasible points, not AC optimal savings or a certified AC optimal-savings bound.",
        maximum_analytical_slack_cost_error_usd_per_hour=maximum_analytical_error,
        quotes=quotes, input_freeze_sha256=ac.sha(out / "input_freeze.json"),
        ac_summary_sha256=ac.sha(out / "summary.json"),
        independent_verification_sha256=ac.sha(out / "independent_verification.json"),
        output_sha256={name: ac.sha(out / name) for name in (
            "fixed_topology_values.csv", "quotation_bounds.csv")}, evaluated_at_utc=ac.utc()))
    print(json.dumps(dict(stage="value", layer=layer, percent=100, quotes=quotes), indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["freeze", "solve", "verify", "value"])
    parser.add_argument("--layer", required=True, choices=["planned", "realized"])
    parser.add_argument("--source-manifest", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    selected_layer(args.layer)
    if args.stage == "freeze":
        if args.source_manifest is None:
            parser.error("freeze requires --source-manifest")
        freeze(args.layer, args.source_manifest)
    elif args.stage == "solve":
        solver.solve(args.workers)
    elif args.stage == "verify":
        solver.verify()
    else:
        value(args.layer)
