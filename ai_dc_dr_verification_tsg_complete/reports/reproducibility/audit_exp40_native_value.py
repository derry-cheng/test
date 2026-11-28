#!/usr/bin/env python3
"""Independent algebraic replay of Exp40's frozen planning witnesses.

This checker does not call the new value-contract builder, native-network
dispatch code, or their cost/credit functions. It derives generator dispatch
from quadratic KKT conditions, solves DC nodal equations for each connected
outage, and rebuilds task blocks and credit directly from saved arrays.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor"))
from pypower.case9 import case9

EXPERIMENT = ROOT / "experiments/exp40_exact_value_contract"
DT = .25
OUTAGES = (-1, 1, 2, 4, 5, 7, 8)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rebuild(starts, destinations, durations, rates, shape):
    result = np.zeros(shape)
    for start, destination, duration, rate in zip(starts, destinations, durations, rates, strict=True):
        result[int(destination), int(start):int(start + duration)] += rate
    return result


def tail(values, gamma):
    count = max(1, int(np.ceil((1 - gamma) * len(values) - 1e-12)))
    return float(np.sort(values)[-count:].mean())


class DirectNetwork:
    """KKT and reduced nodal equations, independent of project network code."""

    def __init__(self, cfg, event):
        self.ppc = p = case9()
        self.a, self.b, self.c = p["gencost"][:, 4:7].T
        self.gen_bus = p["gen"][:, 0].astype(int) - 1
        self.sites = np.asarray(cfg["network_site_bus_internal_indices"], int)
        self.background = p["bus"][:, 2, None] * np.where(
            event, cfg["network_background_load_event_factor"],
            cfg["network_background_load_recovery_factor"])[None, :]
        self.curvature = 1 / (1 / self.a).sum()
        self.linear = self.curvature * np.sum(self.b / self.a)
        self.cache = {}
        self.maps = {}
        for outage in OUTAGES:
            active = p["branch"][:, 10] > 0
            if outage >= 0:
                active[outage] = False
            branch = p["branch"][active]
            # The unchanged case9 branch model has zero shifts and unity taps.
            assert np.all(branch[:, 9] == 0)
            assert np.all((branch[:, 8] == 0) | (branch[:, 8] == 1))
            incidence = np.zeros((len(branch), len(p["bus"])))
            incidence[np.arange(len(branch)), branch[:, 0].astype(int) - 1] = 1
            incidence[np.arange(len(branch)), branch[:, 1].astype(int) - 1] = -1
            susceptance = 1 / branch[:, 3]
            laplacian = incidence.T @ np.diag(susceptance) @ incidence
            self.maps[outage] = (incidence, susceptance, laplacian[1:, 1:], branch[:, 5])

    def check(self, nodal):
        key = nodal.tobytes()
        if key in self.cache:
            return self.cache[key]
        demand = float(nodal.sum())
        lam = (2 * demand + np.sum(self.b / self.a)) / np.sum(1 / self.a)
        pg = (lam - self.b) / (2 * self.a)
        injection = -nodal.copy()
        np.add.at(injection, self.gen_bus, pg)
        balance = abs(float(injection.sum()))
        bound_error = float(max(np.maximum(pg - self.ppc["gen"][:, 8], 0).max(),
                                np.maximum(self.ppc["gen"][:, 9] - pg, 0).max()))
        loading = 0.
        for incidence, susceptance, reduced, rating in self.maps.values():
            angle = np.r_[0., np.linalg.solve(reduced, injection[1:] / self.ppc["baseMVA"])]
            flow = self.ppc["baseMVA"] * susceptance * (incidence @ angle)
            loading = max(loading, float(np.max(np.abs(flow) / rating)))
        cost = float(np.sum(self.a * pg**2 + self.b * pg + self.c))
        result = dict(pg=pg, cost=cost, balance=balance, bound_error=bound_error, loading=loading)
        self.cache[key] = result
        return result

    def trajectory(self, profile):
        costs, pgs = [], []
        max_load = max_balance = max_bounds = 0.
        for t in range(profile.shape[1]):
            nodal = self.background[:, t].copy()
            np.add.at(nodal, self.sites, profile[:, t])
            result = self.check(nodal)
            costs.append(result["cost"])
            pgs.append(result["pg"])
            max_load = max(max_load, result["loading"])
            max_balance = max(max_balance, result["balance"])
            max_bounds = max(max_bounds, result["bound_error"])
        return np.asarray(costs), np.asarray(pgs).T, dict(
            max_loading=max_load, max_balance_mw=max_balance, max_generator_bound_error_mw=max_bounds)


def main():
    protocol = json.loads((EXPERIMENT / "protocol.json").read_text())
    rows, capacity_rows, skipped, bound_sources, ac_interfaces = [], [], [], {}, []
    input_keys = ("job_ids", "origin", "requested_gpus", "runtime_scenarios", "power_scenarios_mw",
                  "reservation_runtime", "deadline", "gpu_capacity", "raw_service_limit_seconds",
                  "shutdown_allowance_seconds", "baseline_scenarios_mw", "estimated_baseline_mw", "event_mask")
    for suite in protocol["suites"]:
        folder = EXPERIMENT / "results" / suite
        if not (folder / "decisions_frozen.json").exists():
            skipped.append(suite)
            continue
        freeze = json.loads((folder / "protocol_freeze.json").read_text())
        cfg, budget = freeze["protocol"], freeze["budget"]
        frozen = json.loads((folder / "decisions_frozen.json").read_text())
        assert frozen["protocol_freeze_sha256"] == digest(folder / "protocol_freeze.json")
        assert frozen["planning_results_sha256"] == digest(folder / "planning_results.csv")
        assert frozen["capacity_bounds_sha256"] == digest(folder / "capacity_bounds.csv")
        for name, expected in frozen["trajectory_hashes"].items():
            assert digest(folder / "trajectories" / name) == expected
        for name, expected in frozen["capacity_witness_hashes"].items():
            assert digest(folder / name) == expected
        oldbase = ROOT / "experiments/exp37_capacity_quotation"
        if "queue" in suite:
            oldbase /= "queue_interface"
        old = oldbase / "results" / suite / "trajectories/day114_nominal_joint_spatial_risk_capacity_25pct.npz"
        prior = np.load(old)
        network = DirectNetwork(cfg, prior["event_mask"])
        background_cost, _, _ = network.trajectory(np.zeros_like(prior["estimated_baseline_mw"]))
        prior_plans = pd.read_csv(oldbase / "results" / suite / "planning_results.csv")
        prior_row = prior_plans[prior_plans.cell == old.stem].iloc[0]
        plans = pd.read_csv(folder / "planning_results.csv")
        assert len(plans) == 10
        reference_costs, reference_pgs = [], []
        maximum_reference_loading = 0.
        for reference in prior["baseline_scenarios_mw"]:
            costs, pg, check = network.trajectory(reference)
            assert check["max_loading"] <= 1 + 1e-9
            assert check["max_generator_bound_error_mw"] <= 1e-9
            maximum_reference_loading = max(maximum_reference_loading, check["max_loading"])
            reference_costs.append(costs); reference_pgs.append(pg)
        reference_costs, reference_pgs = map(np.asarray, (reference_costs, reference_pgs))
        reference_increment = DT * (reference_costs - background_cost).sum(axis=1)
        for record in plans.itertuples():
            if not record.feasible:
                continue
            path = folder / "trajectories" / f"{record.cell}.npz"
            z = np.load(path)
            preserved = {key: bool(np.array_equal(prior[key], z[key])) for key in input_keys}
            assert all(preserved.values()), preserved
            for key in ("mean_risk_budget_mwh", "tail_risk_budget_mwh", "accuracy_budget_mw2"):
                assert float(getattr(record, key)) == float(prior_row[key])
            assert float(record.price_per_mwh_usd) == float(cfg["payment_per_mwh_usd"]) == 10.
            starts, dest = z["starts"], z["destinations"]
            nr, nt = z["estimated_baseline_mw"].shape
            assert np.all(starts + z["reservation_runtime"] <= z["deadline"])
            delay = np.asarray(cfg["transfer_delay_slots"], int)
            assert np.all(starts >= delay[z["origin"], dest])
            if record.method == "temporal_risk":
                assert np.array_equal(dest, z["origin"])
            gpu = rebuild(starts, dest, z["reservation_runtime"], z["requested_gpus"], (nr, nt))
            gpu_error = float(np.maximum(gpu - z["gpu_capacity"][:, None], 0).max())
            link = np.zeros((nr, nr, nt))
            volume = z["requested_gpus"] * cfg["transfer_mib_per_gpu"]
            for j, (origin, d, t) in enumerate(zip(z["origin"], dest, starts, strict=True)):
                if origin != d:
                    duration = delay[origin, d]
                    link[origin, d, t-duration:t] += volume[j] / duration
            link_error = float(np.maximum(link - cfg["link_mib_per_slot"], 0).max())
            resource = cfg["benchmark_replication_factor"] * (
                cfg["waiting_cost_per_native_gpu_slot_usd"] * np.dot(z["requested_gpus"], starts)
                + cfg["migration_cost_per_mib_usd"] * np.sum(volume * (dest != z["origin"])))
            profile_error = max_power_error = max_loading = max_margin_error = 0.
            risk, responses, overlaps, true_margins = [], [], [], []
            event = z["event_mask"].astype(bool)
            estimate = z["estimated_baseline_mw"][:, event]
            ceiling = z["baseline_scenarios_mw"].mean(axis=0)[:, event]
            for s, (duration, power) in enumerate(zip(z["runtime_scenarios"], z["power_scenarios_mw"], strict=True)):
                profile = rebuild(starts, dest, duration, power, (nr, nt))
                profile_error = max(profile_error, float(np.max(np.abs(profile - z["returned_profiles_mw"][s]))))
                cap = z["gpu_capacity"][:, None] * .0003 * cfg["benchmark_replication_factor"]
                max_power_error = max(max_power_error, float(np.maximum(profile - cap, 0).max()))
                costs, _, check = network.trajectory(profile)
                max_loading = max(max_loading, check["max_loading"])
                assert check["max_generator_bound_error_mw"] <= 1e-9
                assert check["max_balance_mw"] <= 1e-9
                truth = z["baseline_scenarios_mw"][s, :, event].T
                meter = profile[:, event]
                qhat, qtrue = np.maximum(estimate-meter, 0), np.maximum(truth-meter, 0)
                risk.append(float(DT * np.maximum(qhat-qtrue, 0).sum()))
                responses.append(float(DT * (truth-meter).sum()))
                closed = DT * np.minimum(qhat, np.maximum(ceiling-meter, 0)).sum()
                direct = DT * np.maximum(np.minimum(estimate, ceiling)-meter, 0).sum()
                assert abs(closed-direct) <= 1e-12
                overlaps.append(float(closed))
                margin = DT * np.sum(reference_costs[s]-costs) - resource - 10 * z["quantity_mwh"]
                true_margins.append(float(margin))
                max_margin_error = max(max_margin_error, abs(float(margin-z["native_margin_lower_usd"][s])))
            mse = float(np.mean((z["baseline_scenarios_mw"][:, :, event] - z["estimated_baseline_mw"][None, :, event])**2))
            # Exact KKT costs bound the saved dual/primal interval for every
            # reference. The deliberate 1e-9 USD/h slack accumulates to 2.7e-8.
            bounds = z["reference_increment_bounds"]
            assert np.all(reference_increment >= bounds[:, 0] - 1e-8)
            assert np.all(reference_increment <= bounds[:, 1] + 1e-8)
            pg_error = float(np.max(np.abs(reference_pgs-z["reference_generation_mw"])))
            assert max(gpu_error, link_error, max_power_error, profile_error, pg_error) <= 1e-8
            assert max_loading <= 1 + 1e-9
            assert max_margin_error <= 1e-7
            assert abs(resource - float(z["resource_cost_usd"])) <= 1e-10
            assert np.mean(risk) <= record.mean_risk_budget_mwh + 1e-7
            assert tail(risk, cfg["risk_tail_level"]) <= record.tail_risk_budget_mwh + 1e-7
            assert mse <= record.accuracy_budget_mw2 + 1e-7
            assert min(responses) >= float(z["quantity_mwh"]) - 1e-7
            assert min(overlaps) >= float(z["quantity_mwh"]) - 1e-7
            assert min(true_margins) >= -1e-7
            rows.append(dict(suite=suite, cell=record.cell, inputs_preserved=preserved,
                exact_risk_mean_mwh=float(np.mean(risk)), exact_risk_tail_mwh=tail(risk, cfg["risk_tail_level"]),
                exact_accuracy_mw2=mse, quantity_mwh=float(z["quantity_mwh"]),
                minimum_scenario_response_mwh=min(responses), minimum_closed_overlap_mwh=min(overlaps),
                minimum_native_margin_usd=min(true_margins), resource_usd=float(resource),
                maximum_reference_generation_difference_mw=pg_error,
                maximum_native_margin_difference_usd=max_margin_error,
                maximum_all_outage_loading=max_loading, original_input_sha256=digest(old), trajectory_sha256=digest(path)))
        bounds = pd.read_csv(folder / "capacity_bounds.csv")
        for method in protocol["methods"]:
            pair = bounds[bounds.method == method].set_index("bound")
            lo = float(pair.loc["feasible", "quantity_mwh"])
            hi = float(pair.loc["upper", "objective_upper_bound"])
            assert 0 <= lo <= hi + 1e-8
            capacity_rows.append(dict(suite=suite, method=method, lower_mwh=lo, upper_mwh=hi,
                                      absolute_gap_mwh=hi-lo, relative_gap=(hi-lo)/hi))
        interface_manifest = EXPERIMENT / "planning_ac_quotation/dispatch_inputs_frozen.json"
        if interface_manifest.exists():
            interface = json.loads(interface_manifest.read_text())
            for entry in interface["entries"]:
                if entry["suite"] != suite:
                    continue
                target = ROOT / entry["path"]
                original = ROOT / entry["source_trajectory"]
                assert digest(target) == entry["sha256"]
                assert digest(original) == entry["source_trajectory_sha256"]
                exported, source = np.load(target), np.load(original)
                assert all(np.array_equal(exported[key], source[key]) for key in source.files)
                event_pg_error = native_saving_error = 0.
                for s, profile in enumerate(exported["returned_profiles_mw"]):
                    costs, pg, check = network.trajectory(profile)
                    event_pg_error = max(event_pg_error, float(np.max(np.abs(pg-exported["event_generation_mw"][s]))))
                    saving = DT * np.sum(reference_costs[s]-costs)
                    native_saving_error = max(native_saving_error, abs(float(saving-exported["native_dc_scenario_savings_usd"][s])))
                    assert check["max_loading"] <= 1 + 1e-9
                assert event_pg_error <= 1e-10 and native_saving_error <= 1e-9
                ac_interfaces.append(dict(key=entry["key"], source_plan_preserved=True,
                    maximum_native_event_pg_difference_mw=event_pg_error,
                    maximum_native_scenario_saving_difference_usd=native_saving_error,
                    input_sha256=digest(target)))
            bound_sources[str(interface_manifest.relative_to(ROOT))] = digest(interface_manifest)
        for p in (folder / "protocol_freeze.json", folder / "decisions_frozen.json", old):
            bound_sources[str(p.relative_to(ROOT))] = digest(p)
    result = dict(scope="Independent planning witness replay; new realized/AC evidence is checked separately",
                  source_sha256=digest(__file__), completed_suites=sorted(set(r["suite"] for r in rows)),
                  pending_suites=skipped, planning_witnesses_checked=len(rows),
                  independent_topologies=list(OUTAGES), all_checks_passed=True,
                  frozen_source_sha256=bound_sources, capacity_intervals=capacity_rows, planning_rows=rows)
    result["planning_ac_interfaces"] = ac_interfaces
    output = ROOT / "reports/reproducibility/nov29_exp40_independent_planning.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k:result[k] for k in ("completed_suites", "pending_suites", "planning_witnesses_checked", "all_checks_passed")}, indent=2))


if __name__ == "__main__":
    main()
