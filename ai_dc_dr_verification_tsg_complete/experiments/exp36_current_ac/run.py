#!/usr/bin/env python3
"""Freeze and independently audit AC snapshots of the current task schedules."""
from __future__ import annotations

import os
for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
              "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_name] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stdout, redirect_stderr
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import signal
import sys
import time
import warnings

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "code/src"), str(ROOT / "vendor"),
               str(ROOT / "experiments/exp33_spatial_contract")]
from aicdr.ac_common_domain import connected_outages
from aicdr.optimization import power_system_from_ppc, build_n1_security_factors, solve_n1_sced
from network import single_thread_dispatch
from pypower.case9 import case9
from pypower.idx_bus import BUS_I, BUS_TYPE, PD, QD, VM, VA, VMAX, VMIN, REF
from pypower.idx_gen import GEN_BUS, PG, QG, QMAX, QMIN, VG, GEN_STATUS, PMAX, PMIN
from pypower.idx_brch import BR_STATUS, PF, QF, PT, QT, RATE_A


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def case_hash(case: dict, pg: np.ndarray) -> str:
    digest = hashlib.sha256()
    digest.update(np.asarray([case["baseMVA"]], dtype=np.float64).tobytes())
    for name in ("bus", "gen", "branch", "gencost"):
        digest.update(np.asarray(case[name], dtype=np.float64).tobytes())
    digest.update(np.asarray(pg, dtype=np.float64).tobytes())
    return digest.hexdigest()


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def benchmark_case() -> dict:
    """Preserve fractional SCED setpoints and AC reactive/loss outputs."""
    case = case9()
    for name in ("bus", "gen", "branch", "gencost"):
        case[name] = np.asarray(case[name], dtype=np.float64)
    return case


def freeze(layer: str) -> None:
    """Freeze the complete denominator and electrical arrays before AC solving."""
    protocol = json.loads((HERE / "protocol.json").read_text())
    out = HERE / "results" / layer
    out.mkdir(parents=True, exist_ok=True)
    if (out / "input_freeze.json").exists():
        raise FileExistsError("This layer is frozen; use the existing inputs or a new protocol version")
    source_root = ROOT / "experiments/exp33_spatial_contract/results"
    base = benchmark_case()
    outages = [-1] + connected_outages(base)
    sources = {
        str((HERE / "protocol.json").relative_to(ROOT)): sha(HERE / "protocol.json"),
        str(Path(__file__).relative_to(ROOT)): sha(Path(__file__)),
        "code/src/aicdr/optimization.py": sha(ROOT / "code/src/aicdr/optimization.py"),
        "code/src/aicdr/ac_common_domain.py": sha(ROOT / "code/src/aicdr/ac_common_domain.py"),
        "experiments/exp33_spatial_contract/network.py":
            sha(ROOT / "experiments/exp33_spatial_contract/network.py"),
        "vendor/pypower/runpf.py": sha(ROOT / "vendor/pypower/runpf.py"),
    }
    parents, domain, snapshots = [], [], []
    systems, dc_cache = {}, {}
    arrays = {"base_bus": base["bus"], "base_gen": base["gen"],
              "base_branch": base["branch"], "base_gencost": base["gencost"],
              "base_mva": np.array(base["baseMVA"])}
    prepared_cases: dict[str, dict] = {}
    for estimator, directory in protocol["source_directories"].items():
        source = source_root / directory
        required = ["planning_results.csv", "protocol_freeze.json", "decisions_frozen.json"]
        if layer == "realized":
            required += ["scored_results.csv", "scoring_manifest.json"]
        for name in required:
            path = source / name
            if not path.exists():
                raise FileNotFoundError(f"Source layer is not complete: {path}")
            sources[str(path.relative_to(ROOT))] = sha(path)
        cfg = json.loads((source / "protocol_freeze.json").read_text())["protocol"]
        decisions = json.loads((source / "decisions_frozen.json").read_text())
        if sha(source / "planning_results.csv") != decisions["planning_results_sha256"]:
            raise RuntimeError("Frozen planning table hash changed")
        plans = pd.read_csv(source / "planning_results.csv")
        selected = plans[plans.day.isin(protocol["days"]) &
                         plans.regime.isin(protocol["regimes"]) &
                         plans.method.isin(protocol["methods"])]
        if len(selected) != 18:
            raise RuntimeError(f"Expected eighteen parent cells for {estimator}, found {len(selected)}")
        regime_map = {item["name"]: item for item in cfg["regimes"]}
        for record in selected.sort_values(["day", "regime", "method"]).to_dict("records"):
            cell = record["cell"]
            planned = source / "trajectories" / f"{cell}.npz"
            parent_id = f"{estimator}/{cell}"
            data_path = planned if layer == "planned" else planned.with_name(f"{cell}_realized.npz")
            available = data_path.exists()
            reason = "available" if available else (
                "planning_has_no_returned_trajectory" if not planned.exists()
                else "complete_realized_workload_labels_unavailable")
            parent = dict(parent_id=parent_id, estimator=estimator, source_cell=cell,
                          day=int(record["day"]), regime=record["regime"], method=record["method"],
                          planning_success=bool(record["success"]), trajectory_available=available,
                          availability_reason=reason)
            parents.append(parent)
            if planned.exists():
                expected = decisions["trajectory_hashes"].get(planned.name)
                if expected is None or sha(planned) != expected:
                    raise RuntimeError(f"Selected decision hash changed: {planned}")
                sources[str(planned.relative_to(ROOT))] = sha(planned)
            if available:
                sources[str(data_path.relative_to(ROOT))] = sha(data_path)
                data = np.load(data_path, allow_pickle=False)
                if layer == "realized":
                    if str(data["source_decision_sha256"]) != sha(planned):
                        raise RuntimeError("Realized meter is not bound to this decision")
                    roles = {"no_event": data["true_reference_mw"][None],
                             "event": data["returned_meter_mw"][None]}
                else:
                    roles = {"no_event": data["baseline_scenarios_mw"],
                             "event": data["returned_profiles_mw"]}
                event_mask = np.asarray(data["event_mask"], dtype=bool)
                if len(np.flatnonzero(event_mask)) == 0:
                    raise RuntimeError("Empty event domain")
                indices = {"event_peak": np.flatnonzero(event_mask),
                           "recovery_peak": np.arange(np.flatnonzero(event_mask)[-1] + 1, len(event_mask))}
                if not len(indices["recovery_peak"]):
                    raise RuntimeError("The saved schedule has no recovery domain")
                sites = np.asarray(cfg["network_site_bus_internal_indices"], dtype=int)
                background = np.where(event_mask, cfg["network_background_load_event_factor"],
                                      cfg["network_background_load_recovery_factor"])
                factor = float(regime_map[record["regime"]]["branch_rating_factor"])
                if factor not in systems:
                    dc_case = benchmark_case()
                    dc_case["branch"][:, RATE_A] *= factor
                    system = power_system_from_ppc(dc_case)
                    systems[factor] = (system, build_n1_security_factors(system))
            for scenario in range(protocol["layers"][layer]):
                for role in protocol["roles"]:
                    for snapshot in protocol["snapshots"]:
                        snapshot_id = f"{parent_id}/{layer}/{scenario}/{role}/{snapshot}"
                        snap = dict(parent, layer=layer, scenario=scenario, role=role,
                                    snapshot=snapshot, snapshot_id=snapshot_id,
                                    input_status=reason, source_npz_sha256=sha(data_path) if available else "")
                        electrical_case = None
                        if available:
                            profile = np.asarray(roles[role][scenario], dtype=float)
                            nodal = base["bus"][:, PD, None] * background[None, :]
                            nodal = nodal.copy()
                            np.add.at(nodal, sites, profile)
                            candidates = indices[snapshot]
                            slot = int(candidates[np.argmax(nodal[:, candidates].sum(axis=0))])
                            dc_key = (factor, nodal[:, slot].tobytes())
                            if dc_key not in dc_cache:
                                try:
                                    with single_thread_dispatch():
                                        sced = solve_n1_sced(*systems[factor][:1], nodal[:, slot],
                                                            security_factors=systems[factor][1])
                                    dc_cache[dc_key] = (sced.generation_mw.copy(), "")
                                except RuntimeError as error:
                                    dc_cache[dc_key] = (None, str(error))
                            pg, dc_error = dc_cache[dc_key]
                            snap.update(slot=slot, total_active_load_mw=float(nodal[:, slot].sum()),
                                        total_dc_load_mw=float(profile[:, slot].sum()),
                                        branch_rating_factor=factor, dc_dispatch_error=dc_error)
                            if pg is None:
                                snap["input_status"] = "dc_dispatch_unavailable"
                            else:
                                electrical_case = benchmark_case()
                                electrical_case["branch"][:, RATE_A] *= factor
                                electrical_case["bus"][:, PD] = nodal[:, slot]
                                electrical_case["bus"][:, QD] *= background[slot]
                                np.add.at(electrical_case["bus"][:, QD], sites,
                                          profile[:, slot] * np.tan(np.arccos(protocol["data_center_power_factor"])))
                                electrical_case["gen"][:, PG] = pg
                                electrical_case["gen"][:, QG] = 0.
                                snap["fixed_generation_mw"] = json.dumps(pg.tolist())
                        snapshots.append(snap)
                        for outage in outages:
                            row = dict(snap, outage=outage, ac_case_sha256="")
                            if electrical_case is not None:
                                case = copy.deepcopy(electrical_case)
                                if outage >= 0:
                                    case["branch"][outage, BR_STATUS] = 0
                                digest = case_hash(case, pg)
                                row["ac_case_sha256"] = digest
                                if digest not in prepared_cases:
                                    prepared_cases[digest] = dict(case=case, shared_pg=pg)
                            domain.append(row)
    if len(parents) != protocol["parent_cells"]:
        raise RuntimeError("Parent cell denominator differs from the protocol")
    expected = protocol["parent_cells"] * protocol["layers"][layer] * 2 * 2 * len(outages)
    if len(domain) != expected:
        raise RuntimeError("Incomplete snapshot/outage domain")
    for digest, payload in prepared_cases.items():
        for key in ("bus", "gen", "branch", "gencost"):
            arrays[f"{digest}_{key}"] = payload["case"][key]
        arrays[f"{digest}_shared_pg"] = payload["shared_pg"]
    pd.DataFrame(parents).to_csv(out / "parent_manifest.csv", index=False)
    pd.DataFrame(snapshots).to_csv(out / "snapshot_manifest.csv", index=False)
    pd.DataFrame(domain).to_csv(out / "common_domain_manifest.csv", index=False)
    np.savez_compressed(out / "frozen_electrical_inputs.npz", **arrays)
    manifest = dict(version=protocol["version"], layer=layer, frozen_at_utc=utc(),
                    protocol=protocol, source_sha256=sources, connected_outages=outages,
                    declared_parent_cells=len(parents), declared_ac_cells=len(domain),
                    unique_electrical_cases=len(prepared_cases),
                    complete_parent_trajectories=sum(int(p["trajectory_available"]) for p in parents),
                    input_hashes={name: sha(out / name) for name in
                                  ("parent_manifest.csv", "snapshot_manifest.csv", "common_domain_manifest.csv",
                                   "frozen_electrical_inputs.npz")},
                    ac_solver_called_before_freeze=False)
    dump(out / "input_freeze.json", manifest)
    print(json.dumps({k: manifest[k] for k in ("layer", "declared_parent_cells", "declared_ac_cells",
                                               "unique_electrical_cases", "complete_parent_trajectories")}), flush=True)


def metrics(result: dict, shared_pg: np.ndarray, protocol: dict) -> dict:
    """Check independent AC residuals and every retained physical bound."""
    from pypower.ext2int import ext2int
    from pypower.makeYbus import makeYbus
    from pypower.makeSbus import makeSbus
    bus, gen, branch = result["bus"], result["gen"], result["branch"]
    active = branch[:, BR_STATUS] > 0
    rating = np.where(branch[active, RATE_A] > 0, branch[active, RATE_A], np.inf)
    apparent = np.maximum(np.hypot(branch[active, PF], branch[active, QF]),
                          np.hypot(branch[active, PT], branch[active, QT]))
    reference_buses = bus[bus[:, BUS_TYPE] == REF, BUS_I].astype(int)
    reference_gen = np.flatnonzero(np.isin(gen[:, GEN_BUS].astype(int), reference_buses) &
                                  (gen[:, GEN_STATUS] > 0))
    if len(reference_gen) != 1:
        raise ValueError("The frozen protocol requires the original single reference generator")
    nonref = np.setdiff1d(np.flatnonzero(gen[:, GEN_STATUS] > 0), reference_gen)
    internal = ext2int(copy.deepcopy(result))
    ybus, _, _ = makeYbus(internal["baseMVA"], internal["bus"], internal["branch"])
    voltage = internal["bus"][:, VM] * np.exp(1j * np.pi / 180 * internal["bus"][:, VA])
    mismatch = voltage * np.conj(ybus @ voltage) - makeSbus(
        internal["baseMVA"], internal["bus"], internal["gen"])
    values = dict(
        maximum_apparent_line_loading=float(np.max(apparent / rating, initial=0)),
        maximum_voltage_violation_pu=float(np.max(np.r_[bus[:, VMIN] - bus[:, VM],
                                                        bus[:, VM] - bus[:, VMAX], 0])),
        minimum_voltage_pu=float(bus[:, VM].min()), maximum_voltage_pu=float(bus[:, VM].max()),
        maximum_generator_active_violation_mw=float(np.max(np.r_[gen[:, PMIN] - gen[:, PG],
                                                                gen[:, PG] - gen[:, PMAX], 0])),
        maximum_generator_reactive_violation_mvar=float(np.max(np.r_[gen[:, QMIN] - gen[:, QG],
                                                                    gen[:, QG] - gen[:, QMAX], 0])),
        maximum_nonreference_active_plan_deviation_mw=float(np.max(
            abs(gen[nonref, PG] - shared_pg[nonref]), initial=0)),
        reference_generator_loss_recourse_mw=float((gen[reference_gen, PG] - shared_pg[reference_gen]).sum()),
        maximum_nodal_balance_residual_mva=float(np.max(abs(mismatch)) * internal["baseMVA"]),
        reference_generator_index=int(reference_gen[0]),
    )
    if not all(np.isfinite(v) for v in values.values()):
        raise FloatingPointError("Nonfinite AC residual")
    tol = protocol["physical_tolerance"]
    violation = (values["maximum_apparent_line_loading"] > 1 + tol["apparent_loading_fraction"]
                 or values["maximum_voltage_violation_pu"] > tol["voltage_pu"]
                 or values["maximum_generator_active_violation_mw"] > tol["generator_mw_or_mvar"]
                 or values["maximum_generator_reactive_violation_mvar"] > tol["generator_mw_or_mvar"]
                 or values["maximum_nonreference_active_plan_deviation_mw"] > tol["nonreference_active_plan_mw"])
    if values["maximum_nodal_balance_residual_mva"] > tol["power_balance_mva"]:
        raise FloatingPointError("Returned AC iterate fails the independent nodal balance check")
    values.update(outcome="converged_limit_violation" if violation else "certified",
                  certificate_success=int(not violation), limit_violation=int(violation),
                  numerical_unknown=0, solver_success=1)
    return values


def solve_one(payload: dict) -> dict:
    from pypower.runpf import runpf
    from pypower.ppoption import ppoption
    from threadpoolctl import threadpool_limits
    protocol = payload["protocol"]
    attempts = []
    outcome = dict(outcome="numerical_unknown", certificate_success=0, limit_violation=0,
                   numerical_unknown=1, solver_success=0)
    def timeout(_signum, _frame):
        raise TimeoutError("Predeclared AC attempt wall-time limit exceeded")
    old_handler = signal.signal(signal.SIGALRM, timeout)
    start = time.perf_counter()
    try:
        with threadpool_limits(limits=1):
            for index, setting in enumerate(protocol["solver_attempts"]):
                case = copy.deepcopy(payload["case"])
                case["bus"][:, VA] = 0.
                if index == 1:
                    case["bus"][:, VM] = 1.
                capture = io.StringIO()
                attempt_start = time.perf_counter()
                record = dict(attempt=index + 1, initialization=setting["initialization"])
                try:
                    signal.setitimer(signal.ITIMER_REAL, protocol["maximum_seconds_per_attempt"])
                    with redirect_stdout(capture), redirect_stderr(capture), warnings.catch_warnings(record=True) as caught:
                        if index == 0:
                            dc, dc_ok = runpf(copy.deepcopy(case), ppoption(VERBOSE=0, OUT_ALL=0, PF_DC=True))
                            if dc_ok:
                                case["bus"][:, VA] = dc["bus"][:, VA]
                        result, success = runpf(case, ppoption(
                            VERBOSE=0, OUT_ALL=0, PF_ALG=1, PF_MAX_IT=setting["maximum_iterations"],
                            PF_TOL=protocol["pf_tolerance_pu"], ENFORCE_Q_LIMS=False))
                    record.update(solver_success=int(bool(success)), warnings=len(caught))
                    if success:
                        outcome = metrics(result, payload["shared_pg"], protocol)
                except Exception as error:
                    record.update(solver_success=0, message=f"{type(error).__name__}: {error}")
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                record["elapsed_seconds"] = time.perf_counter() - attempt_start
                if capture.getvalue():
                    record["solver_output"] = capture.getvalue()[-2000:]
                attempts.append(record)
                if outcome["solver_success"]:
                    break
    finally:
        signal.signal(signal.SIGALRM, old_handler)
    return dict(ac_case_sha256=payload["digest"], **outcome, elapsed_seconds=time.perf_counter() - start,
                attempt_count=len(attempts), attempts=attempts)


def solve(layer: str, workers: int) -> None:
    out = HERE / "results" / layer
    freeze_path = out / "input_freeze.json"
    frozen = json.loads(freeze_path.read_text())
    protocol = frozen["protocol"]
    own_source = str(Path(__file__).relative_to(ROOT))
    if sha(Path(__file__)) != frozen["source_sha256"][own_source]:
        raise RuntimeError("AC runner source changed after input freezing")
    if not 1 <= workers <= min(2, protocol["workers"]):
        raise ValueError("This independent audit permits at most two single-thread workers")
    for name, expected in frozen["input_hashes"].items():
        if sha(out / name) != expected:
            raise RuntimeError("Frozen electrical input changed")
    arrays = np.load(out / "frozen_electrical_inputs.npz", allow_pickle=False)
    domain = pd.read_csv(out / "common_domain_manifest.csv").fillna("")
    digests = sorted(set(domain.ac_case_sha256) - {""})
    rows_path = out / "unique_case_results.csv"
    rows = pd.read_csv(rows_path).to_dict("records") if rows_path.exists() else []
    attempts_path = out / "solver_attempts.csv"
    attempts = pd.read_csv(attempts_path).to_dict("records") if attempts_path.exists() else []
    completed = {r["ac_case_sha256"] for r in rows}
    if not completed.issubset(set(digests)):
        raise RuntimeError("Existing result is outside the frozen electrical domain")
    payloads = []
    for digest in digests:
        if digest in completed:
            continue
        case = {key: arrays[f"{digest}_{key}"].copy() for key in ("bus", "gen", "branch", "gencost")}
        case.update(baseMVA=float(arrays["base_mva"]), version="2")
        pg = arrays[f"{digest}_shared_pg"].copy()
        if case_hash(case, pg) != digest:
            raise RuntimeError("Frozen electrical-case hash mismatch")
        payloads.append(dict(digest=digest, case=case, shared_pg=pg, protocol=protocol))
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(solve_one, payload) for payload in payloads]
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            for attempt in result.pop("attempts"):
                attempts.append(dict(ac_case_sha256=result["ac_case_sha256"], **attempt))
            rows.append(result)
            pd.DataFrame(rows).to_csv(rows_path, index=False)
            pd.DataFrame(attempts).to_csv(attempts_path, index=False)
            if index == 1 or index % 20 == 0 or index == len(futures):
                print(json.dumps(dict(layer=layer, percent=round(100 * len(rows) / max(1, len(digests)), 1),
                                      solved_unique=len(rows), unique_total=len(digests),
                                      elapsed_seconds=round(time.perf_counter() - started, 2))), flush=True)
    unique = pd.DataFrame(rows)
    ledger = domain.merge(unique, on="ac_case_sha256", how="left", validate="many_to_one")
    for name in ("maximum_apparent_line_loading", "maximum_voltage_violation_pu",
                 "maximum_generator_active_violation_mw", "maximum_generator_reactive_violation_mvar",
                 "maximum_nodal_balance_residual_mva"):
        if name not in ledger:
            ledger[name] = np.nan
    missing = ledger.ac_case_sha256.eq("")
    ledger.loc[missing, "outcome"] = "trajectory_unavailable"
    ledger.loc[missing & ledger.input_status.eq("dc_dispatch_unavailable"), "outcome"] = "dc_dispatch_unavailable"
    for flag in ("certificate_success", "limit_violation", "numerical_unknown", "solver_success"):
        ledger[flag] = ledger[flag].fillna(0).astype(int)
    ledger["unavailable"] = missing.astype(int)
    if len(ledger) != frozen["declared_ac_cells"] or ledger.outcome.isna().any():
        raise RuntimeError("The final AC denominator is incomplete")
    if not ((ledger.certificate_success + ledger.limit_violation +
             ledger.numerical_unknown + ledger.unavailable) == 1).all():
        raise RuntimeError("AC outcome categories are not exhaustive and disjoint")
    ledger.to_csv(out / "ac_cell_results.csv", index=False)
    group = ["layer", "estimator", "regime", "method", "role"]
    summary = ledger.groupby(group, as_index=False).agg(
        declared_cells=("outage", "size"), certified=("certificate_success", "sum"),
        converged_limit_violation=("limit_violation", "sum"), numerical_unknown=("numerical_unknown", "sum"),
        unavailable=("unavailable", "sum"), max_apparent_loading=("maximum_apparent_line_loading", "max"),
        max_voltage_violation_pu=("maximum_voltage_violation_pu", "max"),
        max_generator_active_violation_mw=("maximum_generator_active_violation_mw", "max"),
        max_generator_reactive_violation_mvar=("maximum_generator_reactive_violation_mvar", "max"),
        max_nodal_balance_residual_mva=("maximum_nodal_balance_residual_mva", "max"))
    summary["certified_fraction_complete_domain"] = summary.certified / summary.declared_cells
    summary.to_csv(out / "summary.csv", index=False)
    totals = dict(layer=layer, declared_parent_cells=frozen["declared_parent_cells"],
                  declared_ac_cells=len(ledger), unique_electrical_cases=len(unique),
                  certified=int(ledger.certificate_success.sum()),
                  converged_limit_violation=int(ledger.limit_violation.sum()),
                  numerical_unknown=int(ledger.numerical_unknown.sum()), unavailable=int(ledger.unavailable.sum()),
                  all_domain_rows_retained=True, completed_at_utc=utc(), cpu_workers=workers, threads_per_worker=1,
                  elapsed_seconds=time.perf_counter() - started, input_freeze_sha256=sha(freeze_path),
                  output_hashes={name: sha(out / name) for name in
                                 ("ac_cell_results.csv", "unique_case_results.csv", "solver_attempts.csv", "summary.csv")})
    dump(out / "summary.json", totals)
    print(json.dumps(totals), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=["freeze", "solve"])
    parser.add_argument("--layer", required=True, choices=["planned", "realized"])
    parser.add_argument("--workers", type=int, default=2)
    arguments = parser.parse_args()
    if arguments.stage == "freeze":
        freeze(arguments.layer)
    else:
        solve(arguments.layer, arguments.workers)
