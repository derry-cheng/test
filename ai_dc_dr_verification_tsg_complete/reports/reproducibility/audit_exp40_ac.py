#!/usr/bin/env python3
"""Direct-admittance and native-cost check of Exp40 AC witnesses.

This script does not call the project's AC checker, power-flow routines,
valuation functions, or PYPOWER admittance helpers.
"""
from __future__ import annotations

import hashlib
import argparse
import json
import os
from pathlib import Path
import sys

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor"))
from pypower.case9 import case9

EXPERIMENT = ROOT / "experiments/exp40_exact_value_contract"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def direct_witness(bus, gen, branch, base_mva, pg, solved_bus, solved_gen, solved_branch):
    bus_fixed = [i for i in range(bus.shape[1]) if i not in (7, 8)]
    gen_fixed = [i for i in range(gen.shape[1]) if i not in (1, 2, 5)]
    np.testing.assert_array_equal(solved_bus[:, bus_fixed], bus[:, bus_fixed])
    np.testing.assert_array_equal(solved_gen[:, gen_fixed], gen[:, gen_fixed])
    np.testing.assert_array_equal(solved_branch[:, :branch.shape[1]], branch)
    nb = len(bus)
    ids = {int(v): i for i, v in enumerate(bus[:, 0])}
    f = np.array([ids[int(v)] for v in branch[:, 0]])
    t = np.array([ids[int(v)] for v in branch[:, 1]])
    online = branch[:, 10] > 0
    series = branch[:, 10] / (branch[:, 2] + 1j * branch[:, 3])
    charging = branch[:, 10] * branch[:, 4]
    tap = np.where(branch[:, 8] == 0, 1., branch[:, 8]) * np.exp(1j * np.deg2rad(branch[:, 9]))
    ytt = series + 1j * charging / 2
    yff, yft, ytf = ytt / (tap * np.conj(tap)), -series / np.conj(tap), -series / tap
    admittance = np.zeros((nb, nb), complex)
    for i in range(len(branch)):
        admittance[f[i], f[i]] += yff[i]
        admittance[f[i], t[i]] += yft[i]
        admittance[t[i], f[i]] += ytf[i]
        admittance[t[i], t[i]] += ytt[i]
    admittance[np.diag_indices(nb)] += (bus[:, 4] + 1j * bus[:, 5]) / base_mva
    voltage = solved_bus[:, 7] * np.exp(1j * np.deg2rad(solved_bus[:, 8]))
    injection = -(bus[:, 2] + 1j * bus[:, 3])
    for i, g in enumerate(gen):
        if g[7] > 0:
            injection[ids[int(g[0])]] += solved_gen[i, 1] + 1j * solved_gen[i, 2]
    sf = base_mva * voltage[f] * np.conj(yff * voltage[f] + yft * voltage[t])
    st = base_mva * voltage[t] * np.conj(ytf * voltage[f] + ytt * voltage[t])
    reference_ids = set(bus[bus[:, 1] == 3, 0])
    nonref = [i for i, g in enumerate(gen) if g[0] not in reference_ids and g[7] > 0]
    angle = solved_bus[f, 8] - solved_bus[t, 8]
    checks = dict(
        balance_mva=float(np.max(abs(base_mva * voltage * np.conj(admittance @ voltage) - injection))),
        flow_difference_mva=float(np.max(abs(np.c_[sf.real, sf.imag, st.real, st.imag] - solved_branch[:, 13:17]))),
        loading=float(np.max(np.maximum(abs(sf[online]), abs(st[online])) / branch[online, 5])),
        nonreference_pg_mw=float(np.max(abs(solved_gen[nonref, 1] - pg[nonref]))),
        voltage_violation_pu=float(np.max(np.r_[bus[:, 12] - solved_bus[:, 7], solved_bus[:, 7] - bus[:, 11], 0])),
        generator_violation=float(np.max(np.r_[gen[:, 9] - solved_gen[:, 1], solved_gen[:, 1] - gen[:, 8],
                                                 gen[:, 4] - solved_gen[:, 2], solved_gen[:, 2] - gen[:, 3], 0])),
        angle_violation_deg=float(np.max(np.r_[branch[online, 11] - angle[online], angle[online] - branch[online, 12], 0])))
    assert checks["balance_mva"] <= 1e-5
    assert checks["flow_difference_mva"] <= 1e-8
    assert checks["loading"] <= 1 + 1e-6
    assert checks["nonreference_pg_mw"] <= 1e-6
    assert checks["voltage_violation_pu"] <= 1e-6
    assert checks["generator_violation"] <= 1e-5
    assert checks["angle_violation_deg"] <= 1e-6
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--layer", choices=("planned", "realized"), default="planned")
    layer = parser.parse_args().layer
    folder = EXPERIMENT / "ac_native" / layer / "results"
    freeze = json.loads((folder / "input_freeze.json").read_text())
    interface_path = EXPERIMENT / ("planning_ac_quotation/dispatch_inputs_frozen.json" if layer == "planned"
                                    else "scoring/actual_dispatch_inputs_frozen.json")
    if layer == "realized":
        assert (EXPERIMENT / "planning_ac_quotation/quotes_frozen.json").exists()
    interface = json.loads(interface_path.read_text())
    entries = {r["key"]: r for r in interface["entries"]}
    parents = pd.read_csv(folder / "parent_manifest.csv")
    ledger = pd.read_csv(folder / "ac_cell_results.csv")
    inputs = np.load(folder / "frozen_electrical_inputs.npz")
    witnesses = np.load(folder / "ac_witnesses.npz")
    for name, expected in freeze["input_hashes"].items():
        assert sha(folder / name) == expected
    keys = ["parent_id", "role", "slot", "outage"]
    expected = {(p.parent_id, role, t, o) for p in parents.itertuples()
                for role in ("no_event", "event") for t in range(p.horizon_slots)
                for o in freeze["connected_outages"]}
    assert not ledger.duplicated(keys).any()
    assert set(map(tuple, ledger[keys].to_numpy())) == expected
    assert len(ledger) == (60480 if layer == "planned" else 12096)
    assert len(parents) == (40 if layer == "planned" else 8)
    assert ledger.certificate_success.eq(1).all()
    assert len(ledger.ac_case_sha256.unique()) == (301 if layer == "planned" else 70)
    canonical = ledger[ledger.quotation_key == interface["entries"][0]["key"]]
    assert len(canonical) == (7560 if layer == "planned" else 1512)
    base = {k: np.asarray(v, float) if isinstance(v, np.ndarray) else v for k, v in case9().items()}
    loaded, maxima, cost_cache = {}, {}, {}
    for row in ledger.drop_duplicates("ac_case_sha256").itertuples():
        entry = entries[row.quotation_key]
        if row.quotation_key not in loaded:
            path = ROOT / entry["path"]
            assert sha(path) == entry["sha256"]
            z = np.load(path)
            cfg = json.loads((ROOT / entry["protocol_freeze"]).read_text())["protocol"]
            loaded[row.quotation_key] = (z, cfg)
        z, cfg = loaded[row.quotation_key]
        h = row.ac_case_sha256
        bus, gen, branch, gencost, pg = [inputs[h + suffix] for suffix in
                                       ("_bus", "_gen", "_branch", "_gencost", "_shared_pg")]
        mva = float(inputs["base_mva"])
        expected_pg = z["reference_generation_mw" if row.role == "no_event" else "event_generation_mw"][row.scenario, :, row.slot]
        np.testing.assert_array_equal(pg, expected_pg)
        profile = z["baseline_scenarios_mw" if row.role == "no_event" else "returned_profiles_mw"][row.scenario, :, row.slot]
        background = cfg["network_background_load_event_factor" if z["event_mask"][row.slot] else "network_background_load_recovery_factor"]
        expected_bus = base["bus"].copy()
        expected_bus[:, 2:4] *= background
        sites = np.asarray(cfg["network_site_bus_internal_indices"], int)
        np.add.at(expected_bus[:, 2], sites, profile)
        np.add.at(expected_bus[:, 3], sites, profile * np.tan(np.arccos(.95)))
        np.testing.assert_array_equal(bus, expected_bus)
        expected_branch = base["branch"].copy()
        if row.outage >= 0:
            expected_branch[row.outage, 10] = 0
        np.testing.assert_array_equal(branch, expected_branch)
        expected_gen = base["gen"].copy()
        expected_gen[:, 1] = pg
        expected_gen[:, 2] = 0
        np.testing.assert_array_equal(gen, expected_gen)
        np.testing.assert_array_equal(gencost, base["gencost"])
        digest = hashlib.sha256(np.asarray([mva], np.float64).tobytes())
        for a in (bus, gen, branch, gencost, pg):
            digest.update(np.asarray(a, np.float64).tobytes())
        assert digest.hexdigest() == h
        wb, wg, wr = [witnesses[h + suffix] for suffix in ("_bus", "_gen", "_branch")]
        check = direct_witness(bus, gen, branch, mva, pg, wb, wg, wr)
        for key, value in check.items():
            maxima[key] = max(maxima.get(key, 0.), value)
        a, b, c = gencost[:, 4:7].T
        cost_cache[h] = dict(native_ac_cost=float(np.sum(a * wg[:, 1]**2 + b * wg[:, 1] + c)),
                             native_dc_cost=float(np.sum(a * pg**2 + b * pg + c)))
    # Validate every time/scenario assignment, then the repeated commercial
    # exposures. Checking one representative per electrical hash alone would
    # leave an incorrect hash-to-slot association undetected.
    canonical_key = interface["entries"][0]["key"]
    canonical_data = np.load(ROOT / entries[canonical_key]["path"])
    canonical_cfg = json.loads((ROOT / entries[canonical_key]["protocol_freeze"]).read_text())["protocol"]
    for row in canonical.itertuples():
        profile = canonical_data["baseline_scenarios_mw" if row.role == "no_event" else "returned_profiles_mw"][row.scenario, :, row.slot]
        pg = canonical_data["reference_generation_mw" if row.role == "no_event" else "event_generation_mw"][row.scenario, :, row.slot]
        bus = base["bus"].copy()
        bus[:, 2:4] *= canonical_cfg["network_background_load_event_factor" if canonical_data["event_mask"][row.slot] else "network_background_load_recovery_factor"]
        sites = np.asarray(canonical_cfg["network_site_bus_internal_indices"], int)
        np.add.at(bus[:, 2], sites, profile)
        np.add.at(bus[:, 3], sites, profile * np.tan(np.arccos(.95)))
        gen = base["gen"].copy(); gen[:, 1] = pg; gen[:, 2] = 0
        branch = base["branch"].copy()
        if row.outage >= 0:
            branch[row.outage, 10] = 0
        digest = hashlib.sha256(np.asarray([base["baseMVA"]], np.float64).tobytes())
        for array in (bus, gen, branch, base["gencost"], pg):
            digest.update(np.asarray(array, np.float64).tobytes())
        assert digest.hexdigest() == row.ac_case_sha256
    order = ["scenario", "role", "slot", "outage"]
    canonical_mapping = canonical.sort_values(order)[order + ["ac_case_sha256"]].reset_index(drop=True)
    for key, entry in entries.items():
        z = np.load(ROOT / entry["path"])
        for name in ("baseline_scenarios_mw", "returned_profiles_mw", "reference_generation_mw", "event_generation_mw"):
            np.testing.assert_array_equal(z[name], canonical_data[name])
        mapping = ledger[ledger.quotation_key == key].sort_values(order)[order + ["ac_case_sha256"]].reset_index(drop=True)
        assert mapping.equals(canonical_mapping)
    values = pd.read_csv(folder / "fixed_topology_values.csv").set_index(["quotation_key", "scenario", "outage"])
    quotes = pd.read_csv(folder / "quotation_bounds.csv").set_index("quotation_key")
    recomputed, max_cost_error = {}, 0.
    for (key, scenario, outage), block in ledger.groupby(["quotation_key", "scenario", "outage"]):
        role_costs = {}
        for role, rows in block.groupby("role"):
            rows = rows.sort_values("slot")
            assert rows.slot.tolist() == list(range(108))
            role_costs[role] = .25 * np.array([cost_cache[h]["native_ac_cost"] for h in rows.ac_case_sha256])
        delta = role_costs["no_event"] - role_costs["event"]
        saving = float(delta.sum())
        expected = values.loc[(key, scenario, outage)]
        max_cost_error = max(max_cost_error, abs(saving-expected.native_ac_saving_usd),
            abs(float(delta[:8].sum())-expected.ac_event_saving_usd),
            abs(float(-delta[8:].sum())-expected.ac_recovery_cost_usd))
        recomputed[(key, scenario, outage)] = saving
    quote_checks = []
    for key, quote in quotes.iterrows():
        entry = entries[key]
        values = [(s, o, value) for (k, s, o), value in recomputed.items() if k == key]
        assert len(values) == (35 if layer == "planned" else 7)
        minimum = min(v for _, _, v in values)
        assert abs(minimum-quote.minimum_native_ac_saving_usd) <= 1e-9
        if layer == "planned":
            cap = min(entry["physical_quantity_mwh"], entry["closed_payable_quantity_mwh"],
                      entry["native_dc_fixed_schedule_capacity_mwh"])
            q = max(0., min(cap, (minimum-entry["resource_cost_usd"]-.01)/10.))
            assert abs(q-quote.verified_ac_quotation_mwh) <= 1e-10
            quote_checks.append(dict(key=key, minimum_planning_ac_saving_usd=minimum,
                                    fixed_schedule_quantity_mwh=q, minimum_planning_ac_margin_usd=minimum-entry["resource_cost_usd"]-10*q))
        else:
            net = minimum-entry["resource_cost_usd"]-entry["payment_usd"]
            assert abs(net-quote.minimum_net_after_resource_and_payment_usd) <= 1e-9
            quote_checks.append(dict(key=key, frozen_quantity_mwh=entry["frozen_quantity_mwh"],
                                    minimum_realized_ac_saving_usd=minimum, minimum_realized_ac_margin_usd=net))
    assert max_cost_error <= 1e-8
    result = dict(scope="Planning scenarios only" if layer == "planned" else "Frozen realized profiles and quantities; no requotation",
        validator="Direct branch-admittance equations and direct native quadratic polynomial evaluation",
        source_sha256=sha(__file__), parent_scenario_rows=len(parents), contract_exposure_cells=len(ledger),
        canonical_scenario_role_slot_outage_cells=len(canonical), unique_electrical_inputs=len(cost_cache),
        duplicate_domain_keys=0, canonical_hash_assignments_reconstructed=len(canonical),
        all_repeated_exposure_assignments_checked=True,
        all_input_reconstructions_passed=True, all_witnesses_passed=True,
        all_fixed_topology_valuations_passed=True, maximum_native_cost_value_difference_usd=max_cost_error,
        maxima=maxima, quotation_checks=quote_checks,
        source_files={str(p.relative_to(ROOT)): sha(p) for p in
            (interface_path, folder/"input_freeze.json", folder/"frozen_electrical_inputs.npz",
             folder/"ac_witnesses.npz", folder/"ac_cell_results.csv", folder/"fixed_topology_values.csv",
             folder/"quotation_bounds.csv")})
    target = ROOT / f"reports/reproducibility/nov29_exp40_independent_{layer}_ac.json"
    target.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("contract_exposure_cells", "unique_electrical_inputs", "all_witnesses_passed", "maxima", "maximum_native_cost_value_difference_usd")}, indent=2))


if __name__ == "__main__":
    main()
