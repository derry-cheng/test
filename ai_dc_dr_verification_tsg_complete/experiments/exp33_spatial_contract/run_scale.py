"""Predeclared 24-cell scale extension; leaves the frozen primary source intact."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from run import (ROOT, HERE, DT, np, pd, sha, dump, cohort, calibration_budget,
                 scenario_arrays, replay_schedule, solve_spatial_contract,
                 planning_audit, FrozenNetwork, score)


def plan_scale(args):
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    (out / "trajectories").mkdir(exist_ok=True)
    if (out / "protocol_freeze.json").exists():
        raise FileExistsError("scale decisions are already frozen; use a new directory")
    cfg = json.loads((HERE / "protocol.json").read_text())
    extension = json.loads((HERE / "scale_protocol.json").read_text())
    cfg.update(version=extension["version"], days=extension["days"], methods=extension["methods"],
               service_fractions=[extension["service_fraction"]], frontier_days=[], risk_frontier_days=[],
               risk_ablation_days=[], scale_extension=extension)
    jobs_all = pd.read_csv(args.manifest)
    validation = pd.read_csv(args.validation)
    scenarios = json.loads(Path(args.scenarios).read_text())
    budgets = {}
    for size in extension["jobs_per_origin_sizes"]:
        local = {**cfg, "jobs_per_origin_site": size}
        budgets[size], budget_rows = calibration_budget(jobs_all, validation, local)
        pd.DataFrame(budget_rows).to_csv(out / f"validation_budget_size{size}.csv", index=False)
    dump(out / "protocol_freeze.json", dict(protocol=cfg, budgets_by_requested_size=budgets,
         frozen_utc=pd.Timestamp.utcnow().isoformat(), heldout_labels_read=False,
         sources={str(Path(p).resolve().relative_to(ROOT)): sha(p) for p in
                  [args.manifest, args.validation, args.scenarios, HERE / "protocol.json", HERE / "scale_protocol.json",
                   HERE / "run_scale.py", HERE / "run.py", HERE / "network.py", ROOT / "code/src/aicdr/spatial_contract.py"]}))
    rows = []
    all_jobs = []
    for day in cfg["days"]:
        for size in extension["jobs_per_origin_sizes"]:
            local = {**cfg, "jobs_per_origin_site": size}
            jobs, gate, eligible = cohort(jobs_all, day, local)
            all_jobs.extend(jobs.assign(cohort_day=day, requested_jobs_per_origin=size, gate_slot=gate).to_dict("records"))
            budget = budgets[size]
            upper = jobs.runtime_upper_slots.to_numpy(int)
            deadline = jobs.deadline_slot.to_numpy(int) - gate
            nt = int(deadline.max())
            origin = jobs.region.to_numpy(int)
            gpus = jobs.requested_gpus.to_numpy()
            event = np.arange(nt) < cfg["event_duration_slots"]
            runtime, power = scenario_arrays(jobs, scenarios, cfg)
            baseline = np.stack([replay_schedule(np.zeros(len(jobs), int), origin, r, p, n_sites=4, n_slots=nt) for r, p in zip(runtime, power)])
            point_run = np.minimum(jobs.predicted_runtime_slots.to_numpy(int), upper)
            point_power = np.minimum(jobs.predicted_energy_mwh.to_numpy() / (point_run * DT), jobs.power_upper_mw.to_numpy()) * cfg["benchmark_replication_factor"]
            estimate = replay_schedule(np.zeros(len(jobs), int), origin, point_run, point_power, n_sites=4, n_slots=nt)
            energy = float(estimate[:, event].sum() * DT)
            mean_budget, tail_budget = budget["mean_rate"] * energy, budget["tail_rate"] * energy
            mse = np.mean((baseline[:, :, event] - estimate[:, event][None, :, :]) ** 2, axis=(1, 2))
            accuracy_pass = bool(mse.mean() <= budget["accuracy_budget_benchmark_mw2"] + 1e-10)
            qmin = float(extension["service_fraction"] * (baseline[:, :, event].sum(axis=(1, 2)) * DT).min())
            fixed_gpu = replay_schedule(np.zeros(len(jobs), int), origin, upper, gpus, n_sites=4, n_slots=nt)
            for regime in cfg["regimes"]:
                network = FrozenNetwork(event, branch_rating_factor=regime["branch_rating_factor"],
                                        background_event=cfg["network_background_load_event_factor"],
                                        background_recovery=cfg["network_background_load_recovery_factor"],
                                        site_buses=cfg["network_site_bus_internal_indices"])
                netrows, netlimits, cost = network.affine_rows()
                cap = np.maximum(1., np.ceil(fixed_gpu.max(axis=1) * regime["gpu_capacity_factor"]))
                for method in cfg["methods"]:
                    began = time.monotonic()
                    key = f"day{day}_persite{size}_{regime['name']}_{method}"
                    chosen = solve_spatial_contract(np.zeros(len(jobs), int), deadline, runtime, origin, gpus, power, cost, cap,
                        reservation_runtime_slots=upper,
                        allowed_sites=np.eye(4, dtype=bool)[origin] if method == "temporal_risk" else None,
                        transfer_delay_slots=cfg["transfer_delay_slots"], transfer_size_mib=gpus * cfg["transfer_mib_per_gpu"],
                        link_capacity_mib=np.full((4, 4), cfg["link_mib_per_slot"]),
                        power_capacity_mw=cap * .0003 * cfg["benchmark_replication_factor"],
                        baseline_scenarios_mw=baseline, estimated_baseline_mw=estimate, event_mask=event,
                        minimum_response_mwh=qmin, mean_false_credit_budget_mwh=mean_budget,
                        tail_false_credit_budget_mwh=tail_budget, tail_level=cfg["risk_tail_level"],
                        network_matrix=netrows, network_limits=netlimits,
                        waiting_cost_per_gpu_slot=cfg["waiting_cost_per_native_gpu_slot_usd"] * cfg["benchmark_replication_factor"],
                        migration_cost_per_mib=cfg["migration_cost_per_mib_usd"] * cfg["benchmark_replication_factor"],
                        time_limit=cfg["solver_time_limit_seconds"])
                    row = dict(cell=key, day=day, requested_jobs_per_origin=size, requested_total_jobs=4 * size,
                               cohort_jobs=len(jobs), eligible_jobs=eligible, regime=regime["name"], method=method,
                               service_fraction=extension["service_fraction"], risk_budget_multiplier=1.,
                               horizon_slots=nt, event_slots=int(event.sum()), gate_slot=gate,
                               service_commitment_mwh=qmin, service_commitment_native_mwh=qmin / cfg["benchmark_replication_factor"],
                               mean_risk_budget_mwh=mean_budget, tail_risk_budget_mwh=tail_budget,
                               accuracy_budget_mw2=budget["accuracy_budget_benchmark_mw2"],
                               planned_baseline_mean_mse_mw2=float(mse.mean()), planned_baseline_max_mse_mw2=float(mse.max()),
                               planned_accuracy_pass=accuracy_pass, network_rows=netrows.shape[0],
                               credible_nonislanding_outages=network.credible_outages, excluded_islanding_outages=network.excluded_islanding_outages,
                               expected_native_energy_mwh=float((power * runtime).sum(axis=1).mean() * DT / cfg["benchmark_replication_factor"]),
                               gpu_capacity=cap.tolist(), baseline_gpu_feasible=True)
                    row.update(planning_audit(chosen, baseline, estimate, event, cost, jobs, cfg, qmin, mean_budget, tail_budget))
                    row["planned_contract_admitted"] = bool(chosen.success and accuracy_pass and row.get("planned_response_pass", False) and row.get("planned_risk_pass", False))
                    row["elapsed_total_seconds"] = time.monotonic() - began
                    if chosen.starts is not None:
                        resource = replay_schedule(chosen.starts, chosen.destinations, upper, gpus, n_sites=4, n_slots=nt)
                        row["gpu_utilization_peak"] = float(np.max(resource / cap[:, None]))
                        path = out / "trajectories" / f"{key}.npz"
                        np.savez_compressed(path, job_ids=jobs.id_job.to_numpy(np.int64), starts=chosen.starts,
                            destinations=chosen.destinations, origin=origin, runtime_scenarios=runtime,
                            power_scenarios_mw=power, reservation_runtime=upper, requested_gpus=gpus,
                            gpu_capacity=cap, deadline=deadline, baseline_scenarios_mw=baseline,
                            estimated_baseline_mw=estimate, returned_profiles_mw=chosen.profile_scenarios_mw,
                            event_mask=event, slot_cost=cost, point_runtime=point_run, point_power_mw=point_power)
                        row["trajectory_sha256"] = sha(path)
                    rows.append(row)
                    pd.DataFrame(rows).to_csv(out / "planning_results.csv", index=False)
                    print(json.dumps(dict(stage="scale_planning", percent=round(100 * len(rows) / extension["cells"], 1),
                              cell=key, actual_jobs=len(jobs), success=chosen.success, optimal=chosen.optimal,
                              seconds=round(row["elapsed_total_seconds"], 3)), allow_nan=True), flush=True)
    pd.DataFrame(all_jobs).to_csv(out / "all_cohort_jobs.csv", index=False)
    dump(out / "decisions_frozen.json", dict(frozen_utc=pd.Timestamp.utcnow().isoformat(),
         protocol_freeze_sha256=sha(out / "protocol_freeze.json"), planning_results_sha256=sha(out / "planning_results.csv"),
         trajectory_hashes={p.name: sha(p) for p in sorted((out / "trajectories").glob("*.npz"))}, cells=len(rows), heldout_labels_read=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["plan", "score"], required=True)
    source = ROOT / "experiments/exp34_independent_verification/results/online_v3"
    parser.add_argument("--manifest", default=str(source / "calibrated_job_manifest.csv"))
    parser.add_argument("--validation", default=str(source / "calibration_profiles_jobs.csv"))
    parser.add_argument("--scenarios", default=str(source / "training_scenarios.json"))
    parser.add_argument("--labels", default=str(source / "scoring_labels.csv"))
    parser.add_argument("--output", default=str(HERE / "results/scale"))
    parsed = parser.parse_args()
    (plan_scale if parsed.stage == "plan" else score)(parsed)
