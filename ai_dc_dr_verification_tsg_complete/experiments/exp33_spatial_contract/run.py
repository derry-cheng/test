"""Plan, freeze, and independently score exact spatial task contracts.

Run ``python experiments/exp33_spatial_contract/run.py --stage plan`` before
``--stage score``. The planning stage never opens held-out scoring labels.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "code/src"), str(ROOT / "vendor")]

import numpy as np
import pandas as pd

from aicdr.spatial_contract import credit_metrics, replay_schedule, solve_spatial_contract, tail_mean
from network import FrozenNetwork

HERE = Path(__file__).resolve().parent
DT = .25


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=True, default=lambda x: x.item() if isinstance(x, np.generic) else str(x)) + "\n")


def cohort(frame, day, cfg):
    gate = day * 96 + cfg["gate_slot_of_day"]
    eligible = frame[(frame.submit_slot < gate)
                     & (frame.submit_slot >= gate - cfg["pending_lookback_slots"])
                     & frame.firm_eligible
                     & (frame.runtime_upper_slots > 0)
                     & (frame.runtime_upper_slots <= cfg["maximum_declared_runtime_slots"])
                     & (frame.deadline_slot >= gate + frame.runtime_upper_slots)]
    chunks = []
    for region in range(4):
        subset = eligible[eligible.region == region].sort_values(["time_submit", "id_job"])
        count = min(len(subset), cfg["jobs_per_origin_site"])
        if count:
            indices = np.linspace(0, len(subset) - 1, count).round().astype(int)
            chunks.append(subset.iloc[indices])
    if not chunks:
        return eligible.iloc[:0], int(gate), len(eligible)
    return pd.concat(chunks).sort_values(["region", "time_submit", "id_job"]).reset_index(drop=True), int(gate), len(eligible)


def calibration_budget(manifest, validation, cfg):
    """Use validation profiles alone to set scale-free risk allowance rates."""
    labels = ["actual_runtime_slots", "actual_power_mw", "actual_energy_mwh", "label_valid"]
    # Eligibility is determined on the complete submission manifest. Missing
    # validation labels never cause replacement by a different cohort member.
    observed = validation[["id_job"] + [c for c in labels if c in validation.columns]]
    data = manifest.merge(observed, on="id_job", how="left", validate="one_to_one")
    if "label_valid" not in data:
        data["label_valid"] = np.isfinite(data.actual_energy_mwh) & (data.actual_runtime_slots > 0)
    rows = []
    for day in range(cfg["validation_days"][0], cfg["validation_days"][1] + 1):
        jobs, gate, eligible = cohort(data, day, cfg)
        if jobs.empty or not jobs.label_valid.eq(True).all():
            rows.append(dict(day=day, jobs=len(jobs), valid=False, eligible_jobs=eligible))
            continue
        nr, nt = 4, int((jobs.deadline_slot - gate).max())
        origin = jobs.region.to_numpy(int)
        starts = np.zeros(len(jobs), int)
        predicted_runtime = np.minimum(jobs.predicted_runtime_slots.to_numpy(int), jobs.runtime_upper_slots.to_numpy(int))
        predicted_power = np.minimum(jobs.predicted_energy_mwh.to_numpy() / (predicted_runtime * DT), jobs.power_upper_mw.to_numpy())
        estimate = replay_schedule(starts, origin, predicted_runtime, predicted_power, n_sites=nr, n_slots=nt)
        truth = replay_schedule(starts, origin, jobs.actual_runtime_slots.to_numpy(int), jobs.actual_power_mw.to_numpy(), n_sites=nr, n_slots=nt)
        event = np.arange(nt) < cfg["event_duration_slots"]
        error = float(np.maximum(estimate[:, event] - truth[:, event], 0).sum() * DT)
        energy = float(estimate[:, event].sum() * DT)
        rows.append(dict(day=day, jobs=len(jobs), valid=energy > 0, eligible_jobs=eligible,
                         positive_error_mwh=error, estimated_event_energy_mwh=energy,
                         exact_baseline_mse_native_mw2=float(np.mean((estimate[:, event] - truth[:, event]) ** 2)),
                         positive_error_ratio=error / energy if energy > 0 else np.nan))
    good = [r for r in rows if r["valid"]]
    if not good:
        raise ValueError("no complete validation cohorts can set the risk budgets")
    mean_rate = sum(r["positive_error_mwh"] for r in good) / sum(r["estimated_event_energy_mwh"] for r in good)
    tail_rate = max(mean_rate, float(np.quantile([r["positive_error_ratio"] for r in good], .9)))
    return dict(mean_rate=float(mean_rate), tail_rate=tail_rate,
                accuracy_anchor_validation_mse_native_mw2=float(np.mean([r["exact_baseline_mse_native_mw2"] for r in good])),
                accuracy_budget_benchmark_mw2=float(1.10 * np.mean([r["exact_baseline_mse_native_mw2"] for r in good]) * cfg["benchmark_replication_factor"] ** 2),
                source="frozen validation no-event positive-error profiles", valid_cohorts=len(good)), rows


def scenario_arrays(jobs, scenarios, cfg):
    runtime, power = [], []
    upper = jobs.runtime_upper_slots.to_numpy(int)
    for q in cfg["scenario_quantiles"]:
        key = str(q)
        rr = float(scenarios["runtime_ratio"][key])
        er = float(scenarios["energy_ratio"][key])
        run = np.clip(np.ceil(jobs.predicted_runtime_seconds.to_numpy() * rr / 900), 1, upper).astype(int)
        energy = np.minimum(jobs.predicted_energy_mwh.to_numpy() * er, jobs.power_upper_mw.to_numpy() * run * DT)
        runtime.append(run)
        power.append(np.maximum(energy / (run * DT), 1e-12))
    return np.asarray(runtime), np.asarray(power) * cfg["benchmark_replication_factor"]


def planning_audit(out, b, estimate, event, cost, jobs, cfg, qmin, mean_budget, tail_budget):
    record = out.scalar_dict()
    if out.profile_scenarios_mw is None or out.starts is None:
        return record
    x = out.profile_scenarios_mw
    metrics = [credit_metrics(estimate, ref, meter, event) for ref, meter in zip(b, x)]
    losses = np.array([r["false_credit_mwh"] for r in metrics])
    response = (b[:, :, event] - x[:, :, event]).sum(axis=(1, 2)) * DT
    k = cfg["benchmark_replication_factor"]
    nonenergy = float((cfg["waiting_cost_per_native_gpu_slot_usd"] * jobs.requested_gpus.to_numpy() * out.starts).sum() * k
                      + cfg["migration_cost_per_mib_usd"] * cfg["transfer_mib_per_gpu"] * jobs.requested_gpus.to_numpy()[out.destinations != jobs.region.to_numpy()].sum() * k)
    expected_bill = float((x.mean(axis=0) * cost).sum() * DT)
    reference_bill = float((b.mean(axis=0) * cost).sum() * DT)
    record.update(common_objective_usd=expected_bill + nonenergy, nonenergy_cost_usd=nonenergy,
                  expected_energy_bill_usd=expected_bill, reference_energy_bill_usd=reference_bill,
                  planned_minimum_response_mwh=float(response.min()),
                  planned_mean_response_mwh=float(response.mean()),
                  planned_minimum_response_native_mwh=float(response.min() / k),
                  planned_mean_false_credit_mwh=float(losses.mean()),
                  planned_tail_false_credit_mwh=tail_mean(losses, cfg["risk_tail_level"]),
                  planned_mean_under_credit_mwh=float(np.mean([r["under_credit_mwh"] for r in metrics])),
                  planned_mean_f1=float(np.nanmean([r["f1"] for r in metrics])),
                  planned_mean_true_credit_mwh=float(np.mean([r["true_credit_mwh"] for r in metrics])),
                  planned_mean_claimed_credit_mwh=float(np.mean([r["claimed_credit_mwh"] for r in metrics])),
                  planned_response_pass=bool(response.min() >= qmin - 1e-7),
                  planned_risk_pass=bool(losses.mean() <= mean_budget + 1e-7 and tail_mean(losses, cfg["risk_tail_level"]) <= tail_budget + 1e-7))
    return record


def plan(args):
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "trajectories").mkdir(exist_ok=True)
    cfg = json.loads((HERE / "protocol.json").read_text())
    if args.days:
        cfg["days"] = [int(x) for x in args.days.split(",")]
        cfg["run_scope"] = "predeclared protocol subset requested before scoring"
    manifest = pd.read_csv(args.manifest)
    validation = pd.read_csv(args.validation)
    scenarios = json.loads(Path(args.scenarios).read_text())
    budget, budget_rows = calibration_budget(manifest, validation, cfg)
    freeze = dict(protocol=cfg, budget=budget, frozen_utc=pd.Timestamp.utcnow().isoformat(),
                  sources={str(Path(p).resolve().relative_to(ROOT)): sha(p) for p in
                           [args.manifest, args.validation, args.scenarios, HERE / "protocol.json", HERE / "run.py", HERE / "network.py", ROOT / "code/src/aicdr/spatial_contract.py"]},
                  heldout_labels_read=False)
    if (outdir / "protocol_freeze.json").exists():
        raise FileExistsError("a frozen experiment already exists; choose a new output directory")
    dump(outdir / "protocol_freeze.json", freeze)
    pd.DataFrame(budget_rows).to_csv(outdir / "validation_budget_profiles.csv", index=False)
    rows, selected_jobs = [], []
    total = sum(((len(cfg["service_fractions"]) + (len(cfg["frontier_additional_service_fractions"]) if d in cfg["frontier_days"] else 0)) * len(cfg["methods"])
                 + (len(cfg["risk_ablation_methods"]) * len(cfg["service_fractions"]) if d in cfg["risk_ablation_days"] else 0)
                 + (len(cfg["risk_frontier_budget_multipliers"]) * len(cfg["methods"]) if d in cfg["risk_frontier_days"] else 0)) * len(cfg["regimes"]) for d in cfg["days"])
    count = 0
    for day in cfg["days"]:
        jobs, gate, eligible = cohort(manifest, day, cfg)
        if jobs.empty:
            raise ValueError(f"predeclared cohort day {day} has no eligible jobs")
        jobs.assign(cohort_day=day, gate_slot=gate).to_csv(outdir / f"cohort_day{day}.csv", index=False)
        selected_jobs.extend(jobs.assign(cohort_day=day, gate_slot=gate).to_dict("records"))
        upper = jobs.runtime_upper_slots.to_numpy(int)
        deadline = jobs.deadline_slot.to_numpy(int) - gate
        nt = int(deadline.max())
        runtime, power = scenario_arrays(jobs, scenarios, cfg)
        origin = jobs.region.to_numpy(int)
        gpus = jobs.requested_gpus.to_numpy()
        event = np.arange(nt) < cfg["event_duration_slots"]
        baseline = np.stack([replay_schedule(np.zeros(len(jobs), int), origin, r, p, n_sites=4, n_slots=nt) for r, p in zip(runtime, power)])
        point_run = np.minimum(jobs.predicted_runtime_slots.to_numpy(int), upper)
        point_power = np.minimum(jobs.predicted_energy_mwh.to_numpy() / (point_run * DT), jobs.power_upper_mw.to_numpy()) * cfg["benchmark_replication_factor"]
        estimate = replay_schedule(np.zeros(len(jobs), int), origin, point_run, point_power, n_sites=4, n_slots=nt)
        estimate_energy = float(estimate[:, event].sum() * DT)
        base_mean_budget, base_tail_budget = budget["mean_rate"] * estimate_energy, budget["tail_rate"] * estimate_energy
        scenario_mse = np.mean((baseline[:, :, event] - estimate[:, event][None, :, :]) ** 2, axis=(1, 2))
        accuracy_pass = bool(scenario_mse.mean() <= budget["accuracy_budget_benchmark_mw2"] + 1e-10)
        baseline_gpu = replay_schedule(np.zeros(len(jobs), int), origin, upper, gpus, n_sites=4, n_slots=nt)
        for regime in cfg["regimes"]:
            network = FrozenNetwork(event, branch_rating_factor=regime["branch_rating_factor"],
                                    background_event=cfg["network_background_load_event_factor"],
                                    background_recovery=cfg["network_background_load_recovery_factor"],
                                    site_buses=cfg["network_site_bus_internal_indices"])
            netrows, netlimits, costs = network.affine_rows()
            cap = np.maximum(1., np.ceil(baseline_gpu.max(axis=1) * regime["gpu_capacity_factor"]))
            assert np.max(baseline_gpu - cap[:, None]) <= 1e-9
            fractions = cfg["service_fractions"] + (cfg["frontier_additional_service_fractions"] if day in cfg["frontier_days"] else [])
            contracts = [(f, 1.) for f in fractions] + ([(cfg["service_fractions"][0], b) for b in cfg["risk_frontier_budget_multipliers"]] if day in cfg["risk_frontier_days"] else [])
            for fraction, budget_multiplier in contracts:
                mean_budget, tail_budget = base_mean_budget * budget_multiplier, base_tail_budget * budget_multiplier
                qmin = float(fraction * (baseline[:, :, event].sum(axis=(1, 2)) * DT).min())
                common = dict(transfer_delay_slots=cfg["transfer_delay_slots"],
                              transfer_size_mib=gpus * cfg["transfer_mib_per_gpu"],
                              link_capacity_mib=np.full((4, 4), cfg["link_mib_per_slot"]),
                              power_capacity_mw=cap * .0003 * cfg["benchmark_replication_factor"],
                              reservation_runtime_slots=upper,
                              baseline_scenarios_mw=baseline, estimated_baseline_mw=estimate,
                              event_mask=event, minimum_response_mwh=qmin,
                              waiting_cost_per_gpu_slot=cfg["waiting_cost_per_native_gpu_slot_usd"] * cfg["benchmark_replication_factor"],
                              migration_cost_per_mib=cfg["migration_cost_per_mib_usd"] * cfg["benchmark_replication_factor"],
                              network_matrix=netrows, network_limits=netlimits,
                              tail_level=cfg["risk_tail_level"], time_limit=cfg["solver_time_limit_seconds"])
                risk = dict(mean_false_credit_budget_mwh=mean_budget, tail_false_credit_budget_mwh=tail_budget)
                methods = cfg["methods"] + (cfg["risk_ablation_methods"] if day in cfg["risk_ablation_days"] and fraction in cfg["service_fractions"] and budget_multiplier == 1. else [])
                for method in methods:
                    key = f"day{day}_{regime['name']}_service{fraction:g}_risk{budget_multiplier:g}_{method}"
                    args0 = (np.zeros(len(jobs), int), deadline, runtime, origin, gpus, power, costs, cap)
                    began = time.monotonic()
                    phase = {}
                    if method == "temporal_risk":
                        chosen = solve_spatial_contract(*args0, **common, **risk, allowed_sites=np.eye(4, dtype=bool)[origin])
                    elif method == "spatial_cost":
                        chosen = solve_spatial_contract(*args0, **common)
                    elif method == "mean_risk_only":
                        chosen = solve_spatial_contract(*args0, **common, mean_false_credit_budget_mwh=mean_budget)
                    elif method == "tail_risk_only":
                        chosen = solve_spatial_contract(*args0, **common, tail_false_credit_budget_mwh=tail_budget)
                    elif method == "relax_then_project":
                        relaxed = solve_spatial_contract(*args0, **common, **risk, continuous_relaxation=True)
                        phase = {"relaxation_success": relaxed.success, "relaxation_objective": relaxed.objective,
                                 "relaxation_seconds": relaxed.elapsed_seconds}
                        if relaxed.success:
                            projection = {**common, "waiting_cost_per_gpu_slot": 0., "migration_cost_per_mib": 0.}
                            chosen = solve_spatial_contract(*args0[:6], np.zeros_like(costs), cap, **projection,
                                                            tracking_target_mw=relaxed.profile_scenarios_mw.mean(axis=0), tracking_weight_per_mw=1.)
                        else:
                            chosen = relaxed
                    else:
                        chosen = solve_spatial_contract(*args0, **common, **risk)
                    row = dict(cell=key, day=day, regime=regime["name"], method=method,
                               service_fraction=fraction, risk_budget_multiplier=budget_multiplier,
                               cohort_jobs=len(jobs), eligible_jobs=eligible,
                               horizon_slots=nt, event_slots=int(event.sum()), gate_slot=gate,
                               service_commitment_mwh=qmin, service_commitment_native_mwh=qmin / cfg["benchmark_replication_factor"],
                               mean_risk_budget_mwh=mean_budget, tail_risk_budget_mwh=tail_budget,
                               accuracy_budget_mw2=budget["accuracy_budget_benchmark_mw2"],
                               planned_baseline_mean_mse_mw2=float(scenario_mse.mean()),
                               planned_baseline_max_mse_mw2=float(scenario_mse.max()),
                               planned_accuracy_pass=accuracy_pass,
                               network_rows=netrows.shape[0], credible_nonislanding_outages=network.credible_outages,
                               excluded_islanding_outages=network.excluded_islanding_outages,
                               expected_native_energy_mwh=float((power * runtime).sum(axis=1).mean() * DT / cfg["benchmark_replication_factor"]),
                               gpu_capacity=cap.tolist(), baseline_gpu_feasible=True, **phase)
                    row.update(planning_audit(chosen, baseline, estimate, event, costs, jobs, cfg, qmin, mean_budget, tail_budget))
                    row["planned_contract_admitted"] = bool(chosen.success and accuracy_pass and row.get("planned_response_pass", False) and row.get("planned_risk_pass", False))
                    row["elapsed_total_seconds"] = time.monotonic() - began
                    if chosen.starts is not None:
                        gpu_usage = replay_schedule(chosen.starts, chosen.destinations, upper, gpus, n_sites=4, n_slots=nt)
                        row["gpu_utilization_peak"] = float(np.max(gpu_usage / cap[:, None]))
                        path = outdir / "trajectories" / f"{key}.npz"
                        np.savez_compressed(path, job_ids=jobs.id_job.to_numpy(np.int64),
                            starts=chosen.starts, destinations=chosen.destinations, origin=origin,
                            runtime_scenarios=runtime, power_scenarios_mw=power, reservation_runtime=upper,
                            requested_gpus=gpus, gpu_capacity=cap, deadline=deadline,
                            baseline_scenarios_mw=baseline, estimated_baseline_mw=estimate,
                            returned_profiles_mw=chosen.profile_scenarios_mw, event_mask=event,
                            slot_cost=costs, point_runtime=point_run, point_power_mw=point_power)
                        row["trajectory_sha256"] = sha(path)
                    rows.append(row)
                    pd.DataFrame(rows).to_csv(outdir / "planning_results.csv", index=False)
                    count += 1
                    print(json.dumps(dict(stage="planning", percent=round(100 * count / total, 1), cell=key,
                               success=chosen.success, optimal=chosen.optimal, seconds=round(row["elapsed_total_seconds"], 3),
                               response=row.get("planned_minimum_response_mwh"), false_credit=row.get("planned_mean_false_credit_mwh")), allow_nan=True), flush=True)
    pd.DataFrame(selected_jobs).to_csv(outdir / "all_cohort_jobs.csv", index=False)
    dump(outdir / "decisions_frozen.json", dict(frozen_utc=pd.Timestamp.utcnow().isoformat(),
        protocol_freeze_sha256=sha(outdir / "protocol_freeze.json"),
        planning_results_sha256=sha(outdir / "planning_results.csv"),
        trajectory_hashes={p.name: sha(p) for p in sorted((outdir / "trajectories").glob("*.npz"))},
        cells=len(rows), heldout_labels_read=False))


def score(args):
    outdir = Path(args.output)
    frozen = json.loads((outdir / "decisions_frozen.json").read_text())
    if frozen["planning_results_sha256"] != sha(outdir / "planning_results.csv"):
        raise ValueError("planning results changed after the decisions were frozen")
    cfg = json.loads((outdir / "protocol_freeze.json").read_text())["protocol"]
    plans = pd.read_csv(outdir / "planning_results.csv")
    labels = pd.read_csv(args.labels).set_index("id_job", verify_integrity=True)
    rows, scenarios_out = [], []
    for index, planrow in plans.iterrows():
        record = planrow.to_dict()
        key = record["cell"]
        path = outdir / "trajectories" / f"{key}.npz"
        if not path.exists():
            rows.append(record)
            continue
        if frozen["trajectory_hashes"][path.name] != sha(path):
            raise ValueError("saved trajectory changed after freezing")
        data = np.load(path)
        known = labels.reindex(data["job_ids"])
        valid = known.label_valid.fillna(False).to_numpy(bool)
        record.update(realized_label_coverage=float(valid.mean()), realized_label_jobs=int(valid.sum()),
                      realized_scope="fixed frozen schedule replay with separately recorded per-job power and duration")
        regime = next(r for r in cfg["regimes"] if r["name"] == record["regime"])
        event = data["event_mask"]
        network = FrozenNetwork(event, branch_rating_factor=regime["branch_rating_factor"])
        scenarios = []
        for s, (ref, profile) in enumerate(zip(data["baseline_scenarios_mw"], data["returned_profiles_mw"])):
            metrics = credit_metrics(data["estimated_baseline_mw"], ref, profile, event)
            value = network.value(ref, profile, operator_cost=record["nonenergy_cost_usd"],
                                  payment_rate=cfg["payment_per_mwh_usd"], claimed_credit_mwh=metrics["claimed_credit_mwh"])
            value.pop("n1_failures")
            value["operator_net_usd"] = value["payment_usd"] + float(((ref-profile) * data["slot_cost"]).sum() * DT) - record["nonenergy_cost_usd"]
            scenarios.append(value)
            scenarios_out.append(dict(cell=key, scenario=s, **metrics, **value))
        record.update(planned_n1_all_scenarios_feasible=all(r["n1_feasible"] for r in scenarios),
                      planned_n1_mean_full_saving_usd=float(np.mean([r["n1_full_horizon_saving_usd"] for r in scenarios])),
                      planned_n1_min_net_value_usd=float(np.min([r["n1_net_value_usd"] for r in scenarios])),
                      planned_n1_all_positive_value=all(r["n1_positive_value_admitted"] for r in scenarios))
        if valid.all():
            actual_runtime = known.actual_runtime_slots.to_numpy(int)
            actual_power = known.actual_power_mw.to_numpy() * cfg["benchmark_replication_factor"]
            actual_nt = max(len(event), int((data["starts"] + actual_runtime).max()), int(actual_runtime.max()))
            actual_event = np.pad(event, (0, actual_nt - len(event)))
            true_ref = replay_schedule(np.zeros(len(known), int), data["origin"], actual_runtime, actual_power, n_sites=4, n_slots=actual_nt)
            meter = replay_schedule(data["starts"], data["destinations"], actual_runtime, actual_power, n_sites=4, n_slots=actual_nt)
            estimate = np.pad(data["estimated_baseline_mw"], ((0, 0), (0, actual_nt - len(event))))
            metrics = credit_metrics(estimate, true_ref, meter, actual_event)
            response = float((true_ref[:, actual_event] - meter[:, actual_event]).sum() * DT)
            resource = replay_schedule(data["starts"], data["destinations"], actual_runtime, data["requested_gpus"], n_sites=4, n_slots=actual_nt)
            actual_network = network if actual_nt == len(event) else FrozenNetwork(actual_event, branch_rating_factor=regime["branch_rating_factor"])
            value = actual_network.value(true_ref, meter, operator_cost=record["nonenergy_cost_usd"],
                                        payment_rate=cfg["payment_per_mwh_usd"], claimed_credit_mwh=metrics["claimed_credit_mwh"])
            failures = value.pop("n1_failures")
            if failures:
                dump(outdir / "trajectories" / f"{key}_network_failures.json", failures)
            actual_network_rows, actual_network_limits, actual_cost = actual_network.affine_rows()
            value["operator_net_usd"] = value["payment_usd"] + float(((true_ref - meter) * actual_cost).sum() * DT) - record["nonenergy_cost_usd"]
            record.update({"realized_" + k: v for k, v in metrics.items()})
            record.update({"realized_" + k: v for k, v in value.items()})
            record.update(realized_response_mwh=response,
                          realized_response_native_mwh=response / cfg["benchmark_replication_factor"],
                          realized_response_pass=response >= record["service_commitment_mwh"] - 1e-7,
                          realized_completion_rate=float(np.mean(data["starts"] + actual_runtime <= data["deadline"])),
                          realized_runtime_declaration_violation_jobs=int(np.sum(actual_runtime > data["reservation_runtime"])),
                          realized_gpu_capacity_violation=float(np.maximum(resource - data["gpu_capacity"][:, None], 0).max()),
                          realized_power_capacity_violation_mw=float(np.maximum(meter - (data["gpu_capacity"] * .0003 * cfg["benchmark_replication_factor"])[:, None], 0).max()),
                          realized_affine_network_violation_mw=float(np.maximum(actual_network_rows @ meter.reshape(-1) - actual_network_limits, 0).max()),
                          realized_baseline_mse_mw2=float(np.mean((estimate[:, actual_event] - true_ref[:, actual_event]) ** 2)),
                          realized_accuracy_pass=bool(np.mean((estimate[:, actual_event] - true_ref[:, actual_event]) ** 2) <= record["accuracy_budget_mw2"] + 1e-10),
                          realized_false_credit_within_tail_allowance=metrics["false_credit_mwh"] <= record["tail_risk_budget_mwh"] + 1e-7,
                          realized_horizon_slots=actual_nt,
                          realized_false_credit_native_mwh=metrics["false_credit_mwh"] / cfg["benchmark_replication_factor"],
                          realized_under_credit_native_mwh=metrics["under_credit_mwh"] / cfg["benchmark_replication_factor"])
            np.savez_compressed(outdir / "trajectories" / f"{key}_realized.npz", true_reference_mw=true_ref,
                                returned_meter_mw=meter, estimated_baseline_mw=estimate, event_mask=actual_event,
                                actual_runtime_slots=actual_runtime, actual_power_mw=actual_power,
                                source_decision_sha256=np.asarray(frozen["trajectory_hashes"][path.name]))
        rows.append(record)
        pd.DataFrame(rows).to_csv(outdir / "scored_results.csv", index=False)
        pd.DataFrame(scenarios_out).to_csv(outdir / "scenario_network_audit.csv", index=False)
        print(json.dumps(dict(stage="scoring", percent=round(100*(index+1)/len(plans),1), cell=key,
                              label_coverage=record["realized_label_coverage"], f1=record.get("realized_f1"),
                              response=record.get("realized_response_mwh"), net_value=record.get("realized_n1_net_value_usd")), allow_nan=True), flush=True)
    dump(outdir / "scoring_manifest.json", dict(scored_utc=pd.Timestamp.utcnow().isoformat(), labels_sha256=sha(args.labels),
         frozen_decisions_sha256=sha(outdir / "decisions_frozen.json"), cells=len(rows),
         scored_results_sha256=sha(outdir / "scored_results.csv"),
         data_role="retrospective trace replay under a frozen schedule; no observed intervention telemetry"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--stage", choices=["plan", "score"], required=True)
    source = ROOT / "experiments/exp34_independent_verification/results/online_v3"
    p.add_argument("--manifest", default=str(source / "calibrated_job_manifest.csv"))
    p.add_argument("--validation", default=str(source / "calibration_profiles_jobs.csv"))
    p.add_argument("--scenarios", default=str(source / "training_scenarios.json"))
    p.add_argument("--labels", default=str(source / "scoring_labels.csv"))
    p.add_argument("--output", default=str(HERE / "results/final"))
    p.add_argument("--days", default="")
    a = p.parse_args()
    (plan if a.stage == "plan" else score)(a)
