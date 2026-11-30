#!/usr/bin/env python3
"""Extend unchanged native-cost quotation to every original day/regime cell."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "HIGHS_NUM_THREADS"):
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "code/src"), str(ROOT / "vendor"), str(HERE), str(ROOT / "experiments/exp40_exact_value_contract")]
spec = importlib.util.spec_from_file_location("value_queue_interface", ROOT / "experiments/exp37_capacity_quotation/run_queue_interface.py")
source = importlib.util.module_from_spec(spec); spec.loader.exec_module(source)
runner = source.runner
import numpy as np
import pandas as pd
from aicdr.nov29_value_contract import compile_schedule, solve_value_quote
from aicdr.spatial_contract import replay_schedule, credit_metrics
from native_network import NativeNetwork
from network import FrozenNetwork
from settlement_admission import capped_credit
sha, dump = runner.sha, runner.dump


def inputs(suite):
    return source.queue_inputs(suite) if "queue" in suite else runner.inputs(suite)


def plan_suite(suite, day, regime_name):
    protocol = json.loads((HERE / "protocol.json").read_text())
    protocol.update(cost_segments=protocol["segments"],solver_time_limit_seconds=protocol["solver_limit_seconds"],price_per_mwh_usd=protocol["price_usd_per_mwh"],economic_capacity_fractions=[.5])
    src, cfg, budget, alljobs, curves, scenarios = inputs(suite)
    jobs = alljobs[alljobs.cohort_day.eq(day)].copy().reset_index(drop=True)
    out = ROOT / "results/exp43_multiday_native_value" / suite / f"day{day}_{regime_name}"
    out.mkdir(parents=True, exist_ok=True); (out / "trajectories").mkdir(exist_ok=True)
    if (out / "protocol_freeze.json").exists():
        raise FileExistsError("This suite is already frozen")
    source_paths = [HERE / "protocol.json", Path(__file__), ROOT / "experiments/exp40_exact_value_contract/native_network.py",
        ROOT / "code/src/aicdr/nov29_value_contract.py", ROOT / "code/src/aicdr/spatial_contract.py",
        ROOT / "code/src/aicdr/optimization.py", ROOT / "experiments/exp33_spatial_contract/network.py",
        ROOT / "experiments/exp33_spatial_contract/run.py", ROOT / "experiments/exp33_spatial_contract/run_variant.py",
        ROOT / "experiments/exp33_spatial_contract/settlement_admission.py",
        ROOT / "experiments/exp37_capacity_quotation/run.py", ROOT / "experiments/exp37_capacity_quotation/run_queue_interface.py",
        src / "protocol_freeze.json", src / "all_cohort_jobs.csv",
        ROOT / "experiments/exp34_independent_verification/results/online_v3/training_scenarios.json",
        ROOT / "experiments/exp34_independent_verification/results/state_v4/pending_job_curves.csv"]
    if "queue" in suite:
        source_paths.append(ROOT / "experiments/exp38_conditional_queue/results/service_curves" / ("window" + suite.replace("closing_queue", "")) / "pending_job_curves.csv")
    dump(out / "protocol_freeze.json", dict(protocol=cfg, experiment_protocol=protocol, budget=budget,
        frozen_utc=pd.Timestamp.utcnow().isoformat(), heldout_labels_read=False,
        source_sha256={str(p.relative_to(ROOT)): sha(p) for p in source_paths}))
    gate = int(jobs.gate_slot.iloc[0]); reserve = jobs.allocation_runtime_slots.to_numpy(int)
    deadline = jobs.deadline_slot.to_numpy(int) - gate; nt = int(deadline.max())
    origin = jobs.region.to_numpy(int); gpus = jobs.requested_gpus.to_numpy(float)
    k = cfg["benchmark_replication_factor"]; event = np.arange(nt) < 8
    runtime, power = runner.scenario_arrays(jobs, scenarios, cfg)
    refs = np.stack([replay_schedule(np.zeros(len(jobs), int), origin, r, p, n_sites=4, n_slots=nt) for r, p in zip(runtime, power)])
    estimate = runner.curve_baseline(jobs, curves, cfg["estimator"], nt, k)
    anchor = runner.curve_baseline(jobs, curves, "core", nt, k)
    energy = float(anchor[:, event].sum() * .25)
    mean_budget, tail_budget = budget["mean_rate"] * energy, budget["tail_rate"] * energy
    accuracy = runner.accuracy_domain_certificate(refs, event, budget["accuracy_budget_benchmark_mw2"], estimate)
    regime = next(r for r in cfg["regimes"] if r["name"] == regime_name)
    old_network = FrozenNetwork(event, branch_rating_factor=regime["branch_rating_factor"],
        background_event=cfg["network_background_load_event_factor"], background_recovery=cfg["network_background_load_recovery_factor"],
        site_buses=cfg["network_site_bus_internal_indices"])
    rows, limits, cost = old_network.affine_rows()
    native = NativeNetwork(old_network)
    reference_bounds, reference_pg, qp_audit = native.reference_bounds(refs)
    edrows, edlimits = native.affine_rows()
    reference_gpu = replay_schedule(np.zeros(len(jobs), int), origin, reserve, gpus, n_sites=4, n_slots=nt)
    cap = np.maximum(1., np.ceil(reference_gpu.max(axis=1) * regime["gpu_capacity_factor"]))
    args = (np.zeros(len(jobs), int), deadline, runtime, origin, gpus, power, cost, cap)
    common = dict(reservation_runtime_slots=reserve, transfer_delay_slots=cfg["transfer_delay_slots"],
        transfer_size_mib=gpus*cfg["transfer_mib_per_gpu"], link_capacity_mib=np.full((4, 4), cfg["link_mib_per_slot"]),
        power_capacity_mw=cap*.0003*k, baseline_scenarios_mw=refs, estimated_baseline_mw=estimate, event_mask=event,
        mean_false_credit_budget_mwh=mean_budget, tail_false_credit_budget_mwh=tail_budget, tail_level=cfg["risk_tail_level"],
        network_matrix=rows, network_limits=limits, waiting_cost_per_gpu_slot=cfg["waiting_cost_per_native_gpu_slot_usd"]*k,
        migration_cost_per_mib=cfg["migration_cost_per_mib_usd"]*k)
    economics = dict(curvature=native.curvature, marginal_cost=native.marginal, reference_increment_bounds=reference_bounds,
        price=protocol["price_per_mwh_usd"], segments=protocol["cost_segments"], ed_network_matrix=edrows,
        ed_network_limits=edlimits, time_limit=protocol["solver_time_limit_seconds"])
    capacity, programs, bounds_by_method = [], {}, {}
    for method in protocol["methods"]:
        local = dict(common)
        if method == "temporal_risk":
            local["allowed_sites"] = np.eye(4, dtype=bool)[origin]
        program = compile_schedule(*args, **local); programs[method] = program
        bounds_by_method[method] = {}
        for bound in ["upper", "feasible"]:
            result, witness = solve_value_quote(program, **economics, bound=bound)
            result.update(suite=suite, day=day, regime=regime_name, method=method, **accuracy, **qp_audit)
            capacity.append(result); bounds_by_method[method][bound] = result
            if witness is not None:
                np.savez_compressed(out / f"capacity_{method}_{bound}.npz", **witness, reference_generation_mw=reference_pg,
                    baseline_scenarios_mw=refs, estimated_baseline_mw=estimate, event_mask=event,
                    reference_increment_bounds=reference_bounds)
            pd.DataFrame(capacity).to_csv(out / "capacity_bounds.csv", index=False)
            print(json.dumps(dict(stage="capacity", suite=suite, method=method, bound=bound,
                status=result["status"], q=result.get("quantity_mwh"), elapsed=result["elapsed_seconds"])), flush=True)
    spatial = bounds_by_method["joint_spatial_risk"]["feasible"]
    q_capacity = spatial.get("quantity_mwh") if spatial["feasible"] and accuracy["frozen_baseline_accuracy_pass"] else None
    fixed = .1 * float((refs[:, :, event].sum(axis=(1, 2)) * .25).min())
    offers = [("fixed_10pct_reference", fixed)] + [(f"economic_capacity_{int(100*f)}pct", None if q_capacity is None else f*q_capacity)
              for f in protocol["economic_capacity_fractions"]]
    planned = []
    for method in protocol["methods"]:
        for offer, quantity in offers:
            cell = f"day{day}_{regime_name}_{method}_{offer}"
            record = dict(cell=cell, suite=suite, day=day, regime=regime_name, method=method, offer=offer,
                service_commitment_mwh=quantity, cohort_jobs=len(jobs), horizon_slots=nt, event_slots=8,
                price_per_mwh_usd=protocol["price_per_mwh_usd"], mean_risk_budget_mwh=mean_budget,
                tail_risk_budget_mwh=tail_budget, accuracy_budget_mw2=budget["accuracy_budget_benchmark_mw2"],
                planned_accuracy_pass=accuracy["frozen_baseline_accuracy_pass"])
            if quantity is None or quantity <= 1e-9 or not record["planned_accuracy_pass"]:
                record.update(feasible=False, status="no_admissible_quote")
            else:
                result, arrays = solve_value_quote(programs[method], **economics, bound="feasible", fixed_quantity=quantity, maximize_margin=True)
                record.update(result)
                if arrays is not None and result["feasible"]:
                    path = out / "trajectories" / f"{cell}.npz"
                    np.savez_compressed(path, **arrays, job_ids=jobs.id_job.to_numpy(np.int64), origin=origin,
                        requested_gpus=gpus, runtime_scenarios=runtime, power_scenarios_mw=power,
                        reservation_runtime=reserve, deadline=deadline, gpu_capacity=cap,
                        raw_service_limit_seconds=jobs.raw_service_limit_seconds.to_numpy(), shutdown_allowance_seconds=np.asarray(60.),
                        baseline_scenarios_mw=refs, estimated_baseline_mw=estimate, event_mask=event, slot_cost=cost,
                        reference_increment_bounds=reference_bounds, reference_generation_mw=reference_pg)
                    record["trajectory_sha256"] = sha(path)
            planned.append(record)
            pd.DataFrame(planned).to_csv(out / "planning_results.csv", index=False)
            print(json.dumps(dict(stage="offers", suite=suite, cell=cell, q=quantity,
                status=record["status"], margin=record.get("minimum_native_margin_lower_usd"), completed=len(planned), total=4)), flush=True)
    dump(out / "decisions_frozen.json", dict(frozen_utc=pd.Timestamp.utcnow().isoformat(), heldout_labels_read=False,
        protocol_freeze_sha256=sha(out / "protocol_freeze.json"), capacity_bounds_sha256=sha(out / "capacity_bounds.csv"),
        planning_results_sha256=sha(out / "planning_results.csv"), cells=len(planned),
        trajectory_hashes={p.name: sha(p) for p in sorted((out / "trajectories").glob("*.npz"))},
        capacity_witness_hashes={p.name: sha(p) for p in sorted(out.glob("capacity_*.npz"))}))

    return dict(suite=suite, day=day, regime=regime_name, status="complete", output=str(out.relative_to(ROOT)))


def worker(specification):
    import traceback
    suite,day,regime=specification
    try:
        return plan_suite(suite,day,regime)
    except Exception as error:
        folder=ROOT / "results/exp43_multiday_native_value" / suite / f"day{day}_{regime}"
        folder.mkdir(parents=True,exist_ok=True)
        record=dict(suite=suite,day=day,regime=regime,status="execution_error",error_type=type(error).__name__,message=str(error),traceback=traceback.format_exc())
        dump(folder / "execution_error.json",record)
        return record


def main():
    from concurrent.futures import ProcessPoolExecutor,as_completed
    import time
    began=time.perf_counter()
    protocol=json.loads((HERE / "protocol.json").read_text())
    specs=[(suite,day,regime) for suite in protocol["suites"] for day in protocol["days"] for regime in protocol["regimes"]]
    out=ROOT / "results/exp43_multiday_native_value";out.mkdir(exist_ok=True,parents=True)
    outcomes=[]
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(worker,s) for s in specs]
        for f in as_completed(futures):
            r=f.result();outcomes.append(r);print(json.dumps(dict(progress=len(outcomes),total=len(specs),**r)),flush=True)
            dump(out / "execution_status.json",outcomes)
    capacities=[];offers=[];freezes={}
    for suite,day,regime in specs:
        folder=out / suite / f"day{day}_{regime}"
        if (folder / "capacity_bounds.csv").exists():capacities.extend(pd.read_csv(folder / "capacity_bounds.csv").to_dict("records"))
        else:
            capacities.extend(dict(suite=suite,day=day,regime=regime,method=m,bound=b,status="unavailable_after_execution_error",feasible=False) for m in protocol["methods"] for b in ["upper","feasible"])
        if (folder / "planning_results.csv").exists():
            rows=pd.read_csv(folder / "planning_results.csv").to_dict("records")
            for row in rows:
                path=folder / "trajectories" / (row["cell"]+".npz")
                row["trajectory_path"]=str(path.relative_to(ROOT)) if path.exists() else ""
                row["protocol_freeze_path"]=str((folder / "protocol_freeze.json").relative_to(ROOT))
            offers.extend(rows)
            freezes[str((folder / "decisions_frozen.json").relative_to(ROOT))]=sha(folder / "decisions_frozen.json")
        else:
            offers.extend(dict(suite=suite,day=day,regime=regime,method=m,offer=o,cell=f"day{day}_{regime}_{m}_{o}",feasible=False,status="unavailable_after_execution_error",trajectory_path="") for m in protocol["methods"] for o in protocol["offers"])
    pd.DataFrame(capacities).to_csv(out / "all_capacity_bounds.csv",index=False)
    pd.DataFrame(offers).to_csv(out / "all_planned_offers.csv",index=False)
    assert len(capacities)==48 and len(offers)==48
    dump(out / "all_decisions_frozen.json",dict(frozen_at_utc=pd.Timestamp.utcnow().isoformat(),scope="Retrospective extension, all predefined conditions retained",heldout_labels_read=False,protocol_sha256=sha(HERE / "protocol.json"),source_sha256=sha(Path(__file__)),capacity_csv_sha256=sha(out / "all_capacity_bounds.csv"),offers_csv_sha256=sha(out / "all_planned_offers.csv"),case_freezes=freezes,cases=len(specs),capacity_comparisons=24,offers=48,elapsed_seconds=time.perf_counter()-began,workers=4))

if __name__=="__main__":main()
