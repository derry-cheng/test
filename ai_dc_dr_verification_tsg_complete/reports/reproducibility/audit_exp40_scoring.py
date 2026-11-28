#!/usr/bin/env python3
"""Recompute the 48 frozen Exp40 outcomes from labels and original equations."""
from __future__ import annotations

import json
import os
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
import pandas as pd

from audit_exp40_native_value import DirectNetwork, rebuild, digest

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp40_exact_value_contract"


def main():
    folder = EXPERIMENT / "scoring"
    quotes_path = EXPERIMENT / "planning_ac_quotation/quotes_frozen.json"
    quotes = json.loads(quotes_path.read_text())
    assert quotes["cells"] == 8 and quotes["actual_outcomes_already_inspected"]
    manifest = json.loads((folder / "scoring_manifest.json").read_text())
    for name, expected in manifest["output_sha256"].items():
        assert digest(folder / name) == expected
    for name, expected in manifest["realized_trajectory_hashes"].items():
        assert digest(folder / "realized_trajectories" / name) == expected
    rows = pd.read_csv(folder / "scored_results.csv")
    assert len(rows) == 48 and not rows.duplicated(["suite", "cell"]).any()
    labels_path = ROOT / "experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv"
    labels = pd.read_csv(labels_path).set_index("id_job", verify_integrity=True)
    ac_sources = json.loads((folder / "actual_dispatch_inputs_frozen.json").read_text())
    ac = {e["key"]: np.load(ROOT / e["path"]) for e in ac_sources["entries"]}
    ac_values = pd.read_csv(EXPERIMENT / "ac_native/realized/results/fixed_topology_values.csv")
    methods, maximum_errors, networks = [], {}, {}
    for row in rows.itertuples():
        z = np.load(ROOT / row.source_trajectory_path)
        actual = np.load(ROOT / row.realized_trajectory_path)
        cfg_path = EXPERIMENT / "results" / row.suite / "protocol_freeze.json"
        cfg = json.loads(cfg_path.read_text())["protocol"]
        known = labels.loc[z["job_ids"]]
        assert known.label_valid.all()
        assert digest(ROOT / row.source_trajectory_path) == row.source_trajectory_sha256
        assert digest(ROOT / row.realized_trajectory_path) == row.realized_trajectory_sha256
        assert str(actual["source_decision_sha256"]) == row.source_trajectory_sha256
        runtime = np.ceil(known.actual_runtime_seconds.to_numpy() / 900).astype(int)
        np.testing.assert_array_equal(runtime, known.actual_runtime_slots.to_numpy(int))
        power = known.actual_energy_mwh.to_numpy() / (runtime * .25) * cfg["benchmark_replication_factor"]
        np.testing.assert_allclose(power, actual["actual_power_mw"], rtol=0, atol=1e-12)
        np.testing.assert_array_equal(runtime, actual["actual_runtime_slots"])
        shape = z["estimated_baseline_mw"].shape
        reference = rebuild(np.zeros(len(runtime), int), z["origin"], runtime, power, shape)
        meter = rebuild(z["starts"], z["destinations"], runtime, power, shape)
        np.testing.assert_allclose(reference, actual["true_reference_mw"], rtol=0, atol=1e-12)
        np.testing.assert_allclose(meter, actual["returned_meter_mw"], rtol=0, atol=1e-12)
        event = z["event_mask"].astype(bool)
        estimate = z["estimated_baseline_mw"][:, event]
        truth = reference[:, event]
        measured = meter[:, event]
        qhat, qtrue = np.maximum(estimate-measured, 0), np.maximum(truth-measured, 0)
        false = .25 * np.maximum(qhat-qtrue, 0).sum()
        under = .25 * np.maximum(qtrue-qhat, 0).sum()
        overlap = np.minimum(qhat, qtrue).sum()
        f1 = float(2*overlap/(qhat.sum()+qtrue.sum()))
        closed = np.minimum(qhat, np.maximum(z["baseline_scenarios_mw"].mean(axis=0)[:, event]-measured, 0))
        quantity = float(row.service_commitment_mwh)
        total_closed = float(.25 * closed.sum())
        alpha = min(1., quantity/total_closed) if total_closed > 0 else 0.
        allocated = alpha*closed
        paid = float(.25*allocated.sum())
        payment = 10*paid
        raw_excess = float(np.maximum(known.actual_runtime_seconds.to_numpy()-z["raw_service_limit_seconds"]-z["shutdown_allowance_seconds"], 0).max())
        deadline_excess = float(np.maximum(900*z["starts"]+known.actual_runtime_seconds.to_numpy()-900*z["deadline"], 0).max())
        gpu = rebuild(z["starts"], z["destinations"], runtime, z["requested_gpus"], shape)
        gpu_error = float(np.maximum(gpu-z["gpu_capacity"][:, None], 0).max())
        power_error = float(np.maximum(meter-(z["gpu_capacity"]*.0003*cfg["benchmark_replication_factor"])[:, None], 0).max())
        resource = cfg["benchmark_replication_factor"] * (
            cfg["waiting_cost_per_native_gpu_slot_usd"] * np.dot(z["requested_gpus"], z["starts"])
            + cfg["migration_cost_per_mib_usd"] * cfg["transfer_mib_per_gpu"] * np.sum(z["requested_gpus"]*(z["destinations"]!=z["origin"])))
        if row.suite not in networks:
            networks[row.suite] = DirectNetwork(cfg, event)
        network = networks[row.suite]
        cost0, pg0, check0 = network.trajectory(reference)
        cost1, pg1, check1 = network.trajectory(meter)
        assert max(check0["max_loading"], check1["max_loading"]) <= 1 + 1e-9
        np.testing.assert_allclose(pg0, actual["reference_generation_mw"], rtol=0, atol=1e-12)
        np.testing.assert_allclose(pg1, actual["event_generation_mw"], rtol=0, atol=1e-12)
        delta = .25*(cost0-cost1)
        saving = float(delta.sum())
        margin = saving-resource-payment
        bill_saving = float(.25*((reference-meter)*z["slot_cost"]).sum())
        operator = payment+bill_saving-resource
        values = dict(
            realized_false_credit_mwh=float(false), realized_under_credit_mwh=float(under),
            realized_claimed_credit_mwh=float(.25*qhat.sum()), realized_true_credit_mwh=float(.25*qtrue.sum()),
            realized_f1=f1, realized_closed_credit_mwh=total_closed, realized_paid_quantity_mwh=paid,
            realized_credit_scaling_factor=alpha, realized_paid_false_credit_mwh=float(.25*np.maximum(allocated-qtrue, 0).sum()),
            realized_paid_verified_quantity_mwh=float(.25*np.minimum(allocated,qtrue).sum()),
            realized_full_saving_usd=saving, realized_event_saving_usd=float(delta[event].sum()),
            realized_recovery_cost_usd=float(-delta[~event].sum()),
            realized_response_mwh=float(.25*(truth-measured).sum()), realized_payment_usd=payment,
            realized_native_dc_margin_usd=margin, realized_operator_net_usd=operator,
            realized_baseline_mse_mw2=float(np.mean((estimate-truth)**2)), realized_gpu_violation=gpu_error,
            realized_power_violation_mw=power_error, realized_raw_allocation_excess_seconds=raw_excess,
            realized_deadline_excess_seconds=deadline_excess, resource_cost_usd=float(resource))
        for key, value in values.items():
            error = abs(float(getattr(row, key))-value)
            maximum_errors[key] = max(maximum_errors.get(key, 0.), error)
            assert error < 1e-8, (row.cell, key, error)
        assert bool(row.realized_resources_pass) == (max(gpu_error, power_error, raw_excess, deadline_excess) <= 1e-7)
        verification = values["realized_baseline_mse_mw2"] <= row.accuracy_budget_mw2+1e-10 and false <= row.tail_risk_budget_mwh+1e-7
        delivery = values["realized_response_mwh"] >= quantity-1e-7 and paid >= quantity-1e-7
        assert bool(row.realized_verification_pass) == verification
        assert bool(row.realized_delivery_pass) == delivery
        # Bridge every original offer to the independently re-solved AC domain
        # using both full loads and both native Pg arrays, not just task starts.
        source = ac[row.suite+"__"+row.method]
        np.testing.assert_array_equal(source["event_mask"], actual["event_mask"])
        np.testing.assert_array_equal(source["event_mask"], z["event_mask"])
        for key, array in (("baseline_scenarios_mw",reference), ("returned_profiles_mw",meter),
                           ("reference_generation_mw",pg0), ("event_generation_mw",pg1)):
            # Generated profiles/Pg are bitwise bridged from the saved actual
            # files; the independently derived algebra agrees to 1e-12.
            actual_key = {"baseline_scenarios_mw":"true_reference_mw", "returned_profiles_mw":"returned_meter_mw"}.get(key,key)
            np.testing.assert_array_equal(source[key][0], actual[actual_key])
            np.testing.assert_allclose(source[key][0], array, rtol=0, atol=1e-12)
        bound = ac_values[ac_values.quotation_key == row.suite+"__"+row.method].native_ac_saving_usd.min()
        ac_margin = float(bound-resource-payment)
        # The independent planning replay established that the analytic
        # economic dispatch is feasible for every saved planning profile.
        d0 = network.background.sum(axis=0)
        ref_load = z["baseline_scenarios_mw"].sum(axis=1)
        event_load = z["returned_profiles_mw"].sum(axis=1)
        planned_saving = .25*np.sum(network.curvature*((d0+ref_load)**2-(d0+event_load)**2)
                                    +network.linear*(ref_load-event_load),axis=1)
        planned_margin = float((planned_saving-resource-10*quantity).min())
        assert abs(planned_margin-row.planned_native_minimum_margin_usd)<1e-8
        methods.append(dict(suite=row.suite, cell=row.cell, experiment_arm=row.experiment_arm,
            quantity_mwh=quantity, uncapped_credit_f1=f1, native_dc_margin_usd=margin,
            planned_native_dc_minimum_margin_usd=planned_margin,
            worst_fixed_topology_ac_margin_usd=ac_margin, original_resources_pass=bool(row.realized_resources_pass),
            original_verification_pass=bool(verification), physical_and_payable_pass=bool(delivery),
            actual_energy_conserved=abs(float(.25*(reference.sum()-meter.sum())))<1e-10,
            exact_full_profile_and_pg_bridge=True))
    final_path = EXPERIMENT / "final_results/all_contract_results.csv"
    final = pd.read_csv(final_path).set_index(["suite", "cell"])
    assert len(final)==48
    dc_count=ac_count=0
    for own in methods:
        row=final.loc[(own["suite"],own["cell"])]
        assert abs(row.realized_ac_minimum_margin_usd-own["worst_fixed_topology_ac_margin_usd"])<1e-8
        non_economic=own["original_resources_pass"] and own["original_verification_pass"] and own["physical_and_payable_pass"] and row.realized_operator_net_usd>=-1e-8
        planned_dc=bool(row.planned_ac_complete_admission and own["planned_native_dc_minimum_margin_usd"]>1e-8)
        dc=bool(planned_dc and non_economic and own["native_dc_margin_usd"]>1e-8)
        ac_flag=bool(row.planned_ac_complete_admission and non_economic and own["worst_fixed_topology_ac_margin_usd"]>1e-8)
        assert bool(row.planned_native_dc_complete_admission)==planned_dc
        assert bool(row.strict_native_dc_admitted)==dc
        assert bool(row.strict_native_ac_admitted)==ac_flag
        dc_count+=int(dc);ac_count+=int(ac_flag)
    result = dict(scope="All 40 original offers and all eight retrospective planning-AC quotations, with frozen quantities unchanged",
        source_sha256=digest(__file__), rows_checked=len(methods), score_fields_checked=len(maximum_errors),
        all_numerical_fields_match=True, all_closed_meter_rules_match=True,
        all_seconds_level_bounds_match=True, all_actual_profiles_and_native_pg_match=True,
        final_ledger_admission_flags_match=True, strict_native_dc_admitted=dc_count,
        strict_native_ac_admitted=ac_count,
        maximum_absolute_error_by_field=maximum_errors, rows=methods,
        source_files={str(p.relative_to(ROOT)):digest(p) for p in
                      (quotes_path, folder/"scoring_manifest.json", folder/"scored_results.csv",
                       folder/"actual_dispatch_inputs_frozen.json", labels_path, final_path)})
    target = ROOT / "reports/reproducibility/nov29_exp40_independent_scoring.json"
    target.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(dict(rows_checked=len(methods), scalar_fields_checked=len(maximum_errors),
        maximum_scalar_error=max(maximum_errors.values()),
        positive_native_dc_margins=int(sum(r["native_dc_margin_usd"]>1e-8 for r in methods)),
        positive_all_topology_ac_margins=int(sum(r["worst_fixed_topology_ac_margin_usd"]>1e-8 for r in methods))), indent=2))


if __name__ == "__main__":
    main()
