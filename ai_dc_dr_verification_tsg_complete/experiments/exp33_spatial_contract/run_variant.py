"""Exact closing-reservation and common-population spatial contract variants."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import time

from run import (ROOT, HERE, DT, np, pd, sha, dump, cohort, scenario_arrays,
                 replay_schedule, solve_spatial_contract, planning_audit, FrozenNetwork, score)
from settlement_admission import audit as settlement_audit


SUITES = ["closing_core", "closing_joint", "normalized32_core", "normalized32_joint", "normalized64_core", "normalized64_joint"]


def curve_baseline(jobs, curve, method, nt, replication):
    values = curve.loc[jobs.id_job, [f"{method}_power_mw_{t}" for t in range(8)]].to_numpy(float)
    if not np.isfinite(values).all():
        raise ValueError("missing frozen pending-job forecasts")
    # Orthogonal projection onto the submission-time physical power box.
    # This bound has no fitted coefficient or outcome-dependent threshold.
    values = np.clip(values, 0., jobs.power_upper_mw.to_numpy()[:, None])
    profile = np.zeros((4, nt))
    for j, region in enumerate(jobs.region.to_numpy(int)):
        profile[region, :8] += values[j] * replication
    return profile


def variant_budget(manifest, validation, curves, cfg):
    columns = ["id_job", "actual_runtime_slots", "actual_runtime_seconds", "actual_power_mw", "label_valid"]
    data = manifest.merge(validation[columns], on="id_job", how="left", validate="one_to_one")
    records = []
    for day in range(40, 56):
        jobs, gate, eligible = cohort(data, day, cfg)
        if jobs.empty or not jobs.label_valid.eq(True).all():
            records.append(dict(day=day, jobs=len(jobs), eligible_jobs=eligible, valid=False))
            continue
        nt = int((jobs.deadline_slot - gate).max())
        truth = replay_schedule(np.zeros(len(jobs), int), jobs.region.to_numpy(int), jobs.actual_runtime_slots.to_numpy(int), jobs.actual_power_mw.to_numpy(), n_sites=4, n_slots=nt)
        event = np.arange(nt) < 8
        core = curve_baseline(jobs, curves, "core", nt, 1.)
        joint = curve_baseline(jobs, curves, "joint", nt, 1.)
        energy = float(core[:, event].sum() * DT)
        positive = float(np.maximum(core[:, event] - truth[:, event], 0).sum() * DT)
        records.append(dict(day=day, jobs=len(jobs), eligible_jobs=eligible, valid=energy > 0,
                            core_event_energy_native_mwh=energy, core_positive_error_native_mwh=positive,
                            core_positive_error_ratio=positive / energy if energy > 0 else np.nan,
                            core_mse_native_mw2=float(np.mean((core[:, event] - truth[:, event]) ** 2)),
                            joint_mse_native_mw2=float(np.mean((joint[:, event] - truth[:, event]) ** 2))))
    good = [r for r in records if r["valid"]]
    if not good:
        raise ValueError("no complete validation cohorts for the common accuracy/risk anchor")
    mean_rate = sum(r["core_positive_error_native_mwh"] for r in good) / sum(r["core_event_energy_native_mwh"] for r in good)
    tail_rate = max(mean_rate, float(np.quantile([r["core_positive_error_ratio"] for r in good], .9)))
    return dict(mean_rate=mean_rate, tail_rate=tail_rate, valid_cohorts=len(good),
                core_anchor_validation_mse_native_mw2=float(np.mean([r["core_mse_native_mw2"] for r in good])),
                accuracy_budget_benchmark_mw2=float(1.10 * np.mean([r["core_mse_native_mw2"] for r in good]) * cfg["benchmark_replication_factor"] ** 2)), records


def settings(suite, source, manifest):
    cfg = json.loads((HERE / "protocol.json").read_text())
    amendment = json.loads((HERE / "closing_protocol.json").read_text())
    method = suite.split("_")[-1]
    cfg.update(version=amendment["version"], closing_variant=amendment, estimator=method,
               frontier_days=[], risk_frontier_days=[], risk_ablation_days=[],
               service_fractions=[amendment["service_fraction"]])
    if suite.startswith("closing"):
        cfg.update(days=amendment["main_days"], jobs_per_origin_site=2,
                   methods=amendment["main_methods"], benchmark_replication_factor=10000.)
    else:
        size = int(suite.split("_")[0].replace("normalized", ""))
        cfg.update(days=[88], jobs_per_origin_site=size // 4, methods=amendment["scale_methods"])
        jobs, _, _ = cohort(manifest, 88, cfg)
        cfg["benchmark_replication_factor"] = 80000. / len(jobs)
        cfg["public_replicated_task_population"] = 80000.
        cfg["actual_native_task_count_for_population"] = len(jobs)
    return cfg


def plan_variant(suite, source):
    out = HERE / "results" / suite
    out.mkdir(parents=True, exist_ok=True)
    (out / "trajectories").mkdir(exist_ok=True)
    if (out / "protocol_freeze.json").exists():
        raise FileExistsError(f"{suite} already frozen")
    base = ROOT / "experiments/exp34_independent_verification/results/online_v3"
    manifest = pd.read_csv(base / "calibrated_job_manifest.csv")
    validation = pd.read_csv(base / "calibration_profiles_jobs.csv")
    curves = pd.read_csv(source / "pending_job_curves.csv").set_index("id_job", verify_integrity=True)
    amendment = json.loads((HERE / "closing_protocol.json").read_text())
    allowance = amendment["shutdown_allowance_seconds"]
    raw_seconds = manifest.timelimit.to_numpy(float) * 60
    allocation = np.ceil((raw_seconds + allowance) / 900).astype(np.int64)
    firm = manifest.firm_eligible.to_numpy(bool)
    manifest["raw_service_limit_seconds"] = raw_seconds
    manifest["allocation_runtime_slots"] = np.where(firm, allocation, -1)
    manifest["deadline_slot"] = np.where(firm, manifest.submit_slot + manifest.allocation_runtime_slots + manifest.queue_allowance_slots, -1)
    cfg = settings(suite, source, manifest)
    budget, budget_records = variant_budget(manifest, validation, curves, cfg)
    scenarios = json.loads((base / "training_scenarios.json").read_text())
    sources = [base / "calibrated_job_manifest.csv", base / "calibration_profiles_jobs.csv", base / "training_scenarios.json",
               source / "pending_job_curves.csv", source / "curve_interface.json", HERE / "protocol.json", HERE / "closing_protocol.json",
               HERE / "run_variant.py", HERE / "run.py", HERE / "network.py", ROOT / "code/src/aicdr/spatial_contract.py"]
    dump(out / "protocol_freeze.json", dict(protocol=cfg, budget=budget, heldout_labels_read=False,
         frozen_utc=pd.Timestamp.utcnow().isoformat(), sources={str(p.relative_to(ROOT)): sha(p) for p in sources}))
    pd.DataFrame(budget_records).to_csv(out / "validation_budget_profiles.csv", index=False)
    rows, cohort_jobs = [], []
    k = cfg["benchmark_replication_factor"]
    for day in cfg["days"]:
        jobs, gate, eligible = cohort(manifest, day, cfg)
        cohort_jobs.extend(jobs.assign(cohort_day=day, gate_slot=gate).to_dict("records"))
        reserve = jobs.allocation_runtime_slots.to_numpy(int)
        deadline = jobs.deadline_slot.to_numpy(int) - gate
        nt = int(deadline.max())
        origin, gpus = jobs.region.to_numpy(int), jobs.requested_gpus.to_numpy()
        event = np.arange(nt) < 8
        runtime, power = scenario_arrays(jobs, scenarios, cfg)
        baseline = np.stack([replay_schedule(np.zeros(len(jobs), int), origin, r, p, n_sites=4, n_slots=nt) for r, p in zip(runtime, power)])
        estimate = curve_baseline(jobs, curves, cfg["estimator"], nt, k)
        anchor = curve_baseline(jobs, curves, "core", nt, k)
        anchor_energy = float(anchor[:, event].sum() * DT)
        mean_budget, tail_budget = budget["mean_rate"] * anchor_energy, budget["tail_rate"] * anchor_energy
        mse = np.mean((baseline[:, :, event] - estimate[:, event][None, :, :]) ** 2, axis=(1, 2))
        accuracy_pass = bool(mse.mean() <= budget["accuracy_budget_benchmark_mw2"] + 1e-10)
        qmin = float(.1 * (baseline[:, :, event].sum(axis=(1, 2)) * DT).min())
        reference_gpu = replay_schedule(np.zeros(len(jobs), int), origin, reserve, gpus, n_sites=4, n_slots=nt)
        for regime in cfg["regimes"]:
            network = FrozenNetwork(event, branch_rating_factor=regime["branch_rating_factor"],
                                    background_event=cfg["network_background_load_event_factor"], background_recovery=cfg["network_background_load_recovery_factor"],
                                    site_buses=cfg["network_site_bus_internal_indices"])
            network_rows, network_limits, cost = network.affine_rows()
            cap = np.maximum(1., np.ceil(reference_gpu.max(axis=1) * regime["gpu_capacity_factor"]))
            for method in cfg["methods"]:
                began = time.monotonic()
                key = f"day{day}_{regime['name']}_{method}"
                risks = {} if method == "spatial_cost" else dict(mean_false_credit_budget_mwh=mean_budget, tail_false_credit_budget_mwh=tail_budget)
                if method == "mean_risk_only":
                    risks.pop("tail_false_credit_budget_mwh")
                elif method == "tail_risk_only":
                    risks.pop("mean_false_credit_budget_mwh")
                chosen = solve_spatial_contract(np.zeros(len(jobs), int), deadline, runtime, origin, gpus, power, cost, cap,
                    reservation_runtime_slots=reserve, allowed_sites=np.eye(4, dtype=bool)[origin] if method == "temporal_risk" else None,
                    transfer_delay_slots=cfg["transfer_delay_slots"], transfer_size_mib=gpus * cfg["transfer_mib_per_gpu"],
                    link_capacity_mib=np.full((4, 4), cfg["link_mib_per_slot"]), power_capacity_mw=cap * .0003 * k,
                    baseline_scenarios_mw=baseline, estimated_baseline_mw=estimate, event_mask=event, minimum_response_mwh=qmin,
                    tail_level=cfg["risk_tail_level"], network_matrix=network_rows, network_limits=network_limits,
                    waiting_cost_per_gpu_slot=cfg["waiting_cost_per_native_gpu_slot_usd"] * k,
                    migration_cost_per_mib=cfg["migration_cost_per_mib_usd"] * k, time_limit=60., **risks)
                row = dict(cell=key, suite=suite, estimator=cfg["estimator"], day=day, regime=regime["name"], method=method,
                           service_fraction=.1, risk_budget_multiplier=1., cohort_jobs=len(jobs), eligible_jobs=eligible,
                           benchmark_replication_factor=k, shutdown_allowance_seconds=allowance,
                           horizon_slots=nt, event_slots=8, gate_slot=gate,
                           service_commitment_mwh=qmin, service_commitment_native_mwh=qmin/k,
                           mean_risk_budget_mwh=mean_budget, tail_risk_budget_mwh=tail_budget,
                           accuracy_budget_mw2=budget["accuracy_budget_benchmark_mw2"], planned_baseline_mean_mse_mw2=float(mse.mean()),
                           planned_baseline_max_mse_mw2=float(mse.max()), planned_accuracy_pass=accuracy_pass,
                           network_rows=network_rows.shape[0], credible_nonislanding_outages=network.credible_outages,
                           excluded_islanding_outages=network.excluded_islanding_outages,
                           expected_native_energy_mwh=float((power * runtime).sum(axis=1).mean() * DT / k),
                           gpu_capacity=cap.tolist(), baseline_gpu_feasible=True)
                row.update(planning_audit(chosen, baseline, estimate, event, cost, jobs, cfg, qmin, mean_budget, tail_budget))
                row["planned_contract_admitted"] = bool(chosen.success and accuracy_pass and row.get("planned_response_pass", False) and row.get("planned_risk_pass", False))
                row["elapsed_total_seconds"] = time.monotonic() - began
                if chosen.starts is not None:
                    resource = replay_schedule(chosen.starts, chosen.destinations, reserve, gpus, n_sites=4, n_slots=nt)
                    row["gpu_utilization_peak"] = float(np.max(resource / cap[:, None]))
                    path = out / "trajectories" / f"{key}.npz"
                    np.savez_compressed(path, job_ids=jobs.id_job.to_numpy(np.int64), starts=chosen.starts, destinations=chosen.destinations,
                        origin=origin, runtime_scenarios=runtime, power_scenarios_mw=power, reservation_runtime=reserve,
                        raw_service_limit_seconds=jobs.raw_service_limit_seconds.to_numpy(), shutdown_allowance_seconds=np.asarray(allowance),
                        requested_gpus=gpus, gpu_capacity=cap, deadline=deadline, baseline_scenarios_mw=baseline,
                        estimated_baseline_mw=estimate, returned_profiles_mw=chosen.profile_scenarios_mw, event_mask=event, slot_cost=cost)
                    row["trajectory_sha256"] = sha(path)
                rows.append(row)
                pd.DataFrame(rows).to_csv(out / "planning_results.csv", index=False)
                print(json.dumps(dict(stage="variant_planning", suite=suite, percent=round(100*len(rows)/(len(cfg['days'])*2*len(cfg['methods'])),1),
                          cell=key, actual_jobs=len(jobs), replication=k, success=chosen.success, seconds=round(row["elapsed_total_seconds"],3))), flush=True)
    pd.DataFrame(cohort_jobs).to_csv(out / "all_cohort_jobs.csv", index=False)
    dump(out / "decisions_frozen.json", dict(frozen_utc=pd.Timestamp.utcnow().isoformat(), protocol_freeze_sha256=sha(out / "protocol_freeze.json"),
        planning_results_sha256=sha(out / "planning_results.csv"), trajectory_hashes={p.name:sha(p) for p in sorted((out / "trajectories").glob("*.npz"))},
        cells=len(rows), heldout_labels_read=False))


def strict_seconds_audit(suite, labels_path):
    out = HERE / "results" / suite
    result = pd.read_csv(out / "closed_contract_results.csv")
    labels = pd.read_csv(labels_path).set_index("id_job")
    for i, row in result.iterrows():
        path = out / "trajectories" / f"{row.cell}.npz"
        passed = False
        if path.exists() and row.get("realized_label_coverage") == 1.:
            data = np.load(path)
            actual = labels.loc[data["job_ids"], "actual_runtime_seconds"].to_numpy()
            contractual_limit = data["raw_service_limit_seconds"] + float(data["shutdown_allowance_seconds"])
            excess = np.maximum(actual - contractual_limit, 0.)
            result.at[i, "realized_exact_allocation_limit_excess_seconds"] = float(excess.max())
            result.at[i, "realized_exact_allocation_limit_violations"] = int(np.count_nonzero(excess > 1e-8))
            passed = bool(np.all(excess <= 1e-8))
        result.at[i, "realized_exact_allocation_limit_pass"] = passed
        result.at[i, "strict_capped_realized_closed_meter_admitted"] = bool(row.capped_realized_closed_meter_admitted == True and passed)
    result.to_csv(out / "strict_closed_contract_results.csv", index=False)
    dump(out / "strict_closure_summary.json", dict(cells=len(result),
         solver_feasible=int(result.success.eq(True).sum()),
         scenario_closed=int(result.capped_final_scenario_contract_admitted.eq(True).sum()),
         exact_seconds_allocation_pass=int(result.realized_exact_allocation_limit_pass.eq(True).sum()),
         realized_closed=int(result.strict_capped_realized_closed_meter_admitted.eq(True).sum()),
         source_closed_sha256=sha(out / "closed_contract_results.csv"),
         strict_closed_sha256=sha(out / "strict_closed_contract_results.csv"),
         exact_bound="raw timelimit minutes * 60 + declared 60-second shutdown allowance"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["plan", "score", "audit"], required=True)
    parser.add_argument("--suite", choices=SUITES+["all"], default="all")
    parser.add_argument("--curves", default=str(ROOT / "experiments/exp34_independent_verification/results/state_v4"))
    parser.add_argument("--labels", default=str(ROOT / "experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv"))
    args = parser.parse_args()
    suites = SUITES if args.suite == "all" else [args.suite]
    for suite in suites:
        if args.stage == "plan":
            plan_variant(suite, Path(args.curves))
        elif args.stage == "score":
            score(SimpleNamespace(output=str(HERE / "results" / suite), labels=args.labels))
        else:
            settlement_audit(HERE / "results" / suite, args.labels)
            strict_seconds_audit(suite, args.labels)
