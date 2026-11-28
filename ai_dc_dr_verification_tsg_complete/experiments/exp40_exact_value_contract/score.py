#!/usr/bin/env python3
"""Score all forty original and eight additional frozen value quotations."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "code/src"), str(ROOT / "vendor")]
import run as experiment
import numpy as np
import pandas as pd
from aicdr.spatial_contract import replay_schedule, credit_metrics, tail_mean
from native_network import NativeNetwork
from network import FrozenNetwork
from settlement_admission import capped_credit


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    out = HERE / "scoring"
    (out / "realized_trajectories").mkdir(parents=True, exist_ok=True)
    if (out / "scoring_manifest.json").exists():
        raise FileExistsError("This complete frozen population was already scored")
    global_freeze = json.loads((HERE / "results/all_decisions_frozen.json").read_text())
    extra_path = HERE / "planning_ac_quotation/quotes_frozen.json"
    extra_freeze = json.loads(extra_path.read_text())
    extra_csv = HERE / "planning_ac_quotation/quotation_results.csv"
    assert sha(extra_csv) == extra_freeze["quotation_results_sha256"]
    for name, expected in extra_freeze["source_sha256"].items():
        assert sha(ROOT / name) == expected, name
    sources = {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), HERE / "native_network.py",
        HERE / "results/all_decisions_frozen.json", extra_path, extra_csv]}
    allplans, configs = [], {}
    for suite, expected in global_freeze["suites"].items():
        folder = HERE / "results" / suite
        assert sha(folder / "decisions_frozen.json") == expected
        frozen = json.loads((folder / "decisions_frozen.json").read_text())
        assert sha(folder / "planning_results.csv") == frozen["planning_results_sha256"]
        assert sha(folder / "protocol_freeze.json") == frozen["protocol_freeze_sha256"]
        config = json.loads((folder / "protocol_freeze.json").read_text())["protocol"]
        configs[suite] = config
        for name in ["decisions_frozen.json", "planning_results.csv", "protocol_freeze.json"]:
            sources[str((folder / name).relative_to(ROOT))] = sha(folder / name)
        plans = pd.read_csv(folder / "planning_results.csv")
        for row in plans.to_dict("records"):
            row["experiment_arm"] = "original_forty"
            trajectory = folder / "trajectories" / f"{row['cell']}.npz"
            row["source_trajectory_path"] = str(trajectory.relative_to(ROOT))
            if trajectory.exists():
                assert sha(trajectory) == frozen["trajectory_hashes"][trajectory.name]
                row["source_trajectory_sha256"] = sha(trajectory)
            allplans.append(row)
    for row in pd.read_csv(extra_csv).to_dict("records"):
        row["experiment_arm"] = "additional_planning_ac_eight"
        assert sha(ROOT / row["source_trajectory_path"]) == row["source_trajectory_sha256"]
        allplans.append(row)
    assert len(allplans) == 48
    # The first label-file access occurs after both decision manifests above.
    labels_path = ROOT / "experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv"
    labels = pd.read_csv(labels_path).set_index("id_job", verify_integrity=True)
    sources[str(labels_path.relative_to(ROOT))] = sha(labels_path)
    results, scenario_results, realized_exports = [], [], {}
    network_cache = {}
    planned_ac = pd.read_csv(HERE / "ac_native/planned/results/fixed_topology_values.csv")
    sources[str((HERE / "ac_native/planned/results/fixed_topology_values.csv").relative_to(ROOT))] = sha(HERE / "ac_native/planned/results/fixed_topology_values.csv")
    for row in allplans:
        cfg = configs[row["suite"]]
        path = ROOT / row["source_trajectory_path"]
        if not path.exists() or not bool(row["feasible"]):
            row.update(realized_label_coverage=0., strict_native_dc_admitted=False)
            results.append(row); continue
        sources[str(path.relative_to(ROOT))] = sha(path)
        z = dict(np.load(path, allow_pickle=False))
        known = labels.loc[z["job_ids"]]
        complete = bool(known.label_valid.all())
        row["realized_label_coverage"] = float(known.label_valid.mean())
        if not complete:
            row["strict_native_dc_admitted"] = False; results.append(row); continue
        event = z["event_mask"]
        key = row["suite"] + "__" + row["method"]
        if row["suite"] not in network_cache:
            old = FrozenNetwork(event, site_buses=cfg["network_site_bus_internal_indices"],
                background_event=cfg["network_background_load_event_factor"], background_recovery=cfg["network_background_load_recovery_factor"])
            old_rows, old_limits, old_cost = old.affine_rows()
            network_cache[row["suite"]] = old, NativeNetwork(old), old_rows, old_limits
        old, native, old_rows, old_limits = network_cache[row["suite"]]
        resource = float(cfg["waiting_cost_per_native_gpu_slot_usd"] * cfg["benchmark_replication_factor"] *
                         np.sum(z["requested_gpus"] * z["starts"]) + cfg["migration_cost_per_mib_usd"] * cfg["benchmark_replication_factor"] *
                         np.sum(z["requested_gpus"] * cfg["transfer_mib_per_gpu"] * (z["destinations"] != z["origin"])))
        assert abs(resource - float(z["resource_cost_usd"])) < 1e-9
        quantity = float(row["service_commitment_mwh"])
        pref = z["baseline_scenarios_mw"].mean(axis=0)
        planned_losses, planned_payment, planned_margin, planned_operator = [], [], [], []
        for s, (reference, profile) in enumerate(zip(z["baseline_scenarios_mw"], z["returned_profiles_mw"])):
            metrics = credit_metrics(z["estimated_baseline_mw"], reference, profile, event)
            award = capped_credit(z["estimated_baseline_mw"], pref, profile, event, quantity, reference)
            value, _ = native.value(reference, profile)
            margin = value["full_saving_usd"] - resource - 10 * award["paid_quantity_mwh"]
            operator = 10 * award["paid_quantity_mwh"] + float(((reference-profile)*z["slot_cost"]).sum()*.25) - resource
            scenario_results.append(dict(suite=row["suite"], cell=row["cell"], scenario=s, **metrics, **award,
                **value, resource_cost_usd=resource, native_margin_usd=margin, operator_net_usd=operator))
            planned_losses.append(metrics["false_credit_mwh"]); planned_payment.append(award["purchased_quantity_certified"])
            planned_margin.append(margin); planned_operator.append(operator)
        physical = ((z["baseline_scenarios_mw"] - z["returned_profiles_mw"])[:, :, event].sum(axis=(1, 2))*.25)
        planned_risk = np.mean(planned_losses) <= row["mean_risk_budget_mwh"]+1e-7 and tail_mean(planned_losses, cfg["risk_tail_level"]) <= row["tail_risk_budget_mwh"]+1e-7
        ac_values = planned_ac[planned_ac.quotation_key.eq(key)]
        # Every offer in this suite/method uses the same physically checked z.
        selected_path = HERE / "results" / row["suite"] / "trajectories" / f"day114_nominal_{row['method']}_economic_capacity_100pct.npz"
        selected = np.load(selected_path)
        assert np.array_equal(z["returned_profiles_mw"], selected["returned_profiles_mw"])
        assert np.array_equal(z["baseline_scenarios_mw"], selected["baseline_scenarios_mw"])
        planned_ac_margin = float(ac_values.native_ac_saving_usd.min()) - resource - 10*quantity
        row.update(resource_cost_usd=resource, planned_mean_false_credit_mwh=float(np.mean(planned_losses)),
            planned_tail_false_credit_mwh=tail_mean(planned_losses, cfg["risk_tail_level"]), planned_risk_pass=bool(planned_risk),
            planned_physical_pass=bool(physical.min() >= quantity-1e-7), planned_closed_payable_pass=all(planned_payment),
            planned_native_minimum_margin_usd=min(planned_margin), planned_minimum_operator_net_usd=min(planned_operator),
            planned_ac_minimum_margin_usd=planned_ac_margin,
            planned_complete_admission=bool(planned_risk and all(planned_payment) and physical.min()>=quantity-1e-7 and
                row["planned_accuracy_pass"] and min(planned_operator)>=-1e-8 and planned_ac_margin>1e-8 and
                len(ac_values)==35 and ac_values.all_slots_certified.eq(True).all()))
        actual_runtime = known.actual_runtime_slots.to_numpy(int)
        actual_power = known.actual_power_mw.to_numpy(float) * cfg["benchmark_replication_factor"]
        nt = max(len(event), int((z["starts"]+actual_runtime).max()), int(actual_runtime.max()))
        if nt != len(event):
            raise ValueError("A longer actual horizon requires a separately frozen complete export")
        reference = replay_schedule(np.zeros(len(known), int), z["origin"], actual_runtime, actual_power, n_sites=4, n_slots=nt)
        profile = replay_schedule(z["starts"], z["destinations"], actual_runtime, actual_power, n_sites=4, n_slots=nt)
        metrics = credit_metrics(z["estimated_baseline_mw"], reference, profile, event)
        award = capped_credit(z["estimated_baseline_mw"], pref, profile, event, quantity, reference)
        value, pg_roles = native.value(reference, profile)
        response = float((reference-profile)[:, event].sum()*.25)
        gpu = replay_schedule(z["starts"], z["destinations"], actual_runtime, z["requested_gpus"], n_sites=4, n_slots=nt)
        seconds = known.actual_runtime_seconds.to_numpy()
        gpu_violation = float(np.maximum(gpu-z["gpu_capacity"][:, None], 0).max())
        power_violation = float(np.maximum(profile-(z["gpu_capacity"]*.0003*cfg["benchmark_replication_factor"])[:, None], 0).max())
        network_violation = float(np.maximum(old_rows@profile.reshape(-1)-old_limits, 0).max())
        raw_excess = float(np.maximum(seconds-z["raw_service_limit_seconds"]-float(z["shutdown_allowance_seconds"]), 0).max())
        deadline_excess = float(np.maximum(z["starts"]*900+seconds-z["deadline"]*900, 0).max())
        mse = float(np.mean((z["estimated_baseline_mw"][:, event]-reference[:, event])**2))
        payment = 10 * award["paid_quantity_mwh"]
        margin = value["full_saving_usd"] - resource - payment
        operator = payment + float(((reference-profile)*z["slot_cost"]).sum()*.25) - resource
        resources_ok = max(gpu_violation, power_violation, network_violation, raw_excess, deadline_excess) <= 1e-7
        verification_ok = mse <= row["accuracy_budget_mw2"]+1e-10 and metrics["false_credit_mwh"] <= row["tail_risk_budget_mwh"]+1e-7
        delivery_ok = response >= quantity-1e-7 and award["purchased_quantity_certified"]
        row.update({"realized_"+name: number for name, number in {**metrics, **award, **value}.items()})
        row.update(realized_response_mwh=response, realized_payment_usd=payment, realized_native_dc_margin_usd=margin,
            realized_operator_net_usd=operator, realized_baseline_mse_mw2=mse, realized_gpu_violation=gpu_violation,
            realized_power_violation_mw=power_violation, realized_original_network_violation_mw=network_violation,
            realized_raw_allocation_excess_seconds=raw_excess, realized_deadline_excess_seconds=deadline_excess,
            realized_resources_pass=resources_ok, realized_verification_pass=verification_ok, realized_delivery_pass=delivery_ok,
            strict_native_dc_admitted=bool(row["planned_complete_admission"] and resources_ok and verification_ok and delivery_ok and margin>1e-8 and operator>=-1e-8))
        array_path = out / "realized_trajectories" / f"{row['suite']}__{row['cell']}.npz"
        np.savez_compressed(array_path, true_reference_mw=reference, returned_meter_mw=profile,
            estimated_baseline_mw=z["estimated_baseline_mw"], event_mask=event, actual_runtime_slots=actual_runtime,
            actual_power_mw=actual_power, reference_generation_mw=pg_roles[0], event_generation_mw=pg_roles[1],
            source_decision_sha256=np.asarray(sha(path)), frozen_quantity_mwh=np.asarray(quantity),
            paid_quantity_mwh=np.asarray(award["paid_quantity_mwh"]), payment_usd=np.asarray(payment))
        row["realized_trajectory_path"] = str(array_path.relative_to(ROOT)); row["realized_trajectory_sha256"] = sha(array_path)
        results.append(row)
        if row["experiment_arm"] == "additional_planning_ac_eight":
            realized_exports[key] = dict(key=key, suite=row["suite"], method=row["method"], cell=row["cell"], day=114, regime="nominal",
                source_trajectory=str(path.relative_to(ROOT)), source_trajectory_sha256=sha(path),
                protocol_freeze=str((HERE / "results" / row["suite"] / "protocol_freeze.json").relative_to(ROOT)),
                resource_cost_usd=resource, price_per_mwh_usd=10., frozen_quantity_mwh=quantity,
                payment_usd=payment, paid_quantity_mwh=award["paid_quantity_mwh"],
                physical_quantity_mwh=response, closed_payable_quantity_mwh=award["closed_credit_mwh"],
                native_dc_fixed_schedule_capacity_mwh=max(0., min(response, award["closed_credit_mwh"], (value["full_saving_usd"]-resource)/10.)),
                source_feasible_quantity_mwh=quantity, source_actual_trajectory=str(array_path.relative_to(ROOT)),
                source_actual_trajectory_sha256=sha(array_path), scenarios=1, horizon_slots=nt, roles=["no_event", "event"])
    pd.DataFrame(results).to_csv(out / "scored_results.csv", index=False)
    pd.DataFrame(scenario_results).to_csv(out / "scenario_value_audit.csv", index=False)
    export_dir = out / "ac_inputs"; export_dir.mkdir(exist_ok=True)
    for key, entry in realized_exports.items():
        actual = dict(np.load(ROOT / entry["source_actual_trajectory"], allow_pickle=False))
        arrays = dict(baseline_scenarios_mw=actual["true_reference_mw"][None], returned_profiles_mw=actual["returned_meter_mw"][None],
            reference_generation_mw=actual["reference_generation_mw"][None], event_generation_mw=actual["event_generation_mw"][None],
            event_mask=actual["event_mask"], native_dc_scenario_savings_usd=np.asarray([next(r["realized_full_saving_usd"] for r in results if r["suite"]==entry["suite"] and r["cell"]==entry["cell"])]),
            frozen_quantity_mwh=np.asarray(entry["frozen_quantity_mwh"]), payment_usd=np.asarray(entry["payment_usd"]))
        target = export_dir / f"{key}.npz"; np.savez_compressed(target, **arrays)
        entry.update(path=str(target.relative_to(ROOT)), sha256=sha(target))
    assert len(realized_exports)==8
    for entry in realized_exports.values():
        for name in ["source_trajectory", "source_actual_trajectory", "protocol_freeze"]:
            sources[entry[name]] = sha(ROOT / entry[name])
    ac_export = dict(frozen_at_utc=pd.Timestamp.utcnow().isoformat(), heldout_labels_read=True,
        quote_frozen_before_this_scoring_program=True, quotes_frozen_sha256=sha(extra_path),
        scope="Independent actual replay of all fixed decisions. This export evaluates the already frozen quantities; no actual-dependent re-quotation is permitted.",
        source_sha256=sources, entries=list(realized_exports.values()), ready=True)
    (out / "actual_dispatch_inputs_frozen.json").write_text(json.dumps(ac_export, indent=2)+"\n")
    manifest = dict(scored_at_utc=pd.Timestamp.utcnow().isoformat(), cells=len(results), source_sha256=sources,
        original_forty_cells=sum(r["experiment_arm"]=="original_forty" for r in results), additional_eight_cells=8,
        output_sha256={p.name: sha(p) for p in [out / "scored_results.csv", out / "scenario_value_audit.csv", out / "actual_dispatch_inputs_frozen.json"]},
        realized_trajectory_hashes={p.name: sha(p) for p in sorted((out / "realized_trajectories").glob("*.npz"))})
    (out / "scoring_manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(json.dumps(dict(cells=len(results), native_dc_admitted=sum(r["strict_native_dc_admitted"] for r in results),
        actual_ac_export=str(out / "actual_dispatch_inputs_frozen.json"))))


if __name__ == "__main__":
    main()
