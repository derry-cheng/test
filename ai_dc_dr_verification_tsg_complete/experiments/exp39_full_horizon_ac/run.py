#!/usr/bin/env python3
"""Freeze and certify every realized event/recovery slot of saved contracts.

The physical model and numerical tolerances are inherited unchanged from
Exp36. This experiment expands its two-peak selection to the entire saved
horizon, retaining unavailable parents and all connected single-line outages.
"""
from __future__ import annotations

import os
for _key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
             "NUMEXPR_NUM_THREADS", "HIGHS_NUM_THREADS"):
    os.environ[_key] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stdout, redirect_stderr
import copy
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
PREVIOUS = ROOT / "experiments/exp36_current_ac"
sys.path.insert(0, str(PREVIOUS))
import run as ac
import reactive_recourse as reactive


def freeze() -> None:
    protocol = json.loads((HERE / "protocol.json").read_text())
    out = HERE / "results"
    out.mkdir(parents=True, exist_ok=True)
    if (out / "input_freeze.json").exists():
        raise FileExistsError("Inputs are frozen; use solve/verify or a fresh experiment directory")
    physical = json.loads((PREVIOUS / "protocol.json").read_text())
    corrective = json.loads((PREVIOUS / "reactive_protocol.json").read_text())
    base = ac.benchmark_case()
    outages = [-1] + ac.connected_outages(base)
    sources = {}
    for path in [HERE / "protocol.json", Path(__file__), PREVIOUS / "protocol.json",
                 PREVIOUS / "reactive_protocol.json", PREVIOUS / "run.py",
                 PREVIOUS / "reactive_recourse.py", ROOT / "code/src/aicdr/optimization.py",
                 ROOT / "experiments/exp33_spatial_contract/network.py"]:
        sources[str(path.relative_to(ROOT))] = ac.sha(path)
    parents, domain = [], []
    systems, dispatches, cases = {}, {}, {}
    arrays = {"base_mva": np.array(base["baseMVA"])}
    for estimator, directory in protocol["source_directories"].items():
        source = ROOT / "experiments/exp33_spatial_contract/results" / directory
        for name in ["planning_results.csv", "decisions_frozen.json", "protocol_freeze.json",
                     "scoring_manifest.json"]:
            path = source / name
            sources[str(path.relative_to(ROOT))] = ac.sha(path)
        cfg = json.loads((source / "protocol_freeze.json").read_text())["protocol"]
        decisions = json.loads((source / "decisions_frozen.json").read_text())
        assert ac.sha(source / "planning_results.csv") == decisions["planning_results_sha256"]
        plans = pd.read_csv(source / "planning_results.csv")
        plans = plans[plans.day.isin(protocol["days"]) & plans.regime.isin(protocol["regimes"]) &
                      plans.method.isin(protocol["methods"])]
        assert len(plans) == 18
        regimes = {r["name"]: r for r in cfg["regimes"]}
        sites = np.asarray(cfg["network_site_bus_internal_indices"], dtype=int)
        for record in plans.sort_values(["day", "regime", "method"]).to_dict("records"):
            cell = record["cell"]
            planned = source / "trajectories" / f"{cell}.npz"
            realized = planned.with_name(f"{cell}_realized.npz")
            available = realized.exists()
            reason = "available" if available else "parent_trajectory_unavailable"
            parent = dict(parent_id=f"{estimator}/{cell}", estimator=estimator, source_cell=cell,
                          day=int(record["day"]), regime=record["regime"], method=record["method"],
                          horizon_slots=int(record["horizon_slots"]), trajectory_available=available,
                          availability_reason=reason)
            parents.append(parent)
            nt = parent["horizon_slots"]
            if available:
                assert planned.exists() and ac.sha(planned) == decisions["trajectory_hashes"][planned.name]
                data = np.load(realized, allow_pickle=False)
                assert str(data["source_decision_sha256"]) == ac.sha(planned)
                assert data["event_mask"].shape == (nt,)
                sources[str(planned.relative_to(ROOT))] = ac.sha(planned)
                sources[str(realized.relative_to(ROOT))] = ac.sha(realized)
                profiles = {"no_event": data["true_reference_mw"], "event": data["returned_meter_mw"]}
                background = np.where(data["event_mask"], cfg["network_background_load_event_factor"],
                                      cfg["network_background_load_recovery_factor"])
                factor = float(regimes[record["regime"]]["branch_rating_factor"])
                if factor not in systems:
                    dc_case = ac.benchmark_case()
                    dc_case["branch"][:, ac.RATE_A] *= factor
                    system = ac.power_system_from_ppc(dc_case)
                    systems[factor] = (system, ac.build_n1_security_factors(system))
            for role in protocol["roles"]:
                for slot in range(nt):
                    row = dict(parent, role=role, slot=slot, input_status=reason,
                               interval="event" if slot < int(record["event_slots"]) else "recovery")
                    electrical = None
                    if available:
                        profile = profiles[role][:, slot]
                        nodal = base["bus"][:, ac.PD] * background[slot]
                        np.add.at(nodal, sites, profile)
                        key = (factor, nodal.tobytes())
                        if key not in dispatches:
                            try:
                                with ac.single_thread_dispatch():
                                    result = ac.solve_n1_sced(systems[factor][0], nodal,
                                                             security_factors=systems[factor][1])
                                dispatches[key] = (result.generation_mw.copy(), "")
                            except RuntimeError as error:
                                dispatches[key] = (None, str(error))
                        pg, error = dispatches[key]
                        row.update(total_load_mw=float(nodal.sum()), dc_dispatch_error=error)
                        if pg is None:
                            row["input_status"] = "dc_dispatch_unavailable"
                        else:
                            electrical = ac.benchmark_case()
                            electrical["branch"][:, ac.RATE_A] *= factor
                            electrical["bus"][:, ac.PD] = nodal
                            electrical["bus"][:, ac.QD] *= background[slot]
                            np.add.at(electrical["bus"][:, ac.QD], sites,
                                      profile * np.tan(np.arccos(physical["data_center_power_factor"])))
                            electrical["gen"][:, ac.PG] = pg
                            electrical["gen"][:, ac.QG] = 0.
                    for outage in outages:
                        entry = dict(row, outage=outage, ac_case_sha256="")
                        if electrical is not None:
                            case = copy.deepcopy(electrical)
                            if outage >= 0:
                                case["branch"][outage, ac.BR_STATUS] = 0
                            digest = ac.case_hash(case, pg)
                            entry["ac_case_sha256"] = digest
                            cases.setdefault(digest, (case, pg))
                        domain.append(entry)
            print(json.dumps(dict(stage="freeze", percent=round(100 * len(parents) / 36, 1),
                                  parents=len(parents), unique_cases=len(cases))), flush=True)
    assert len(parents) == 36
    assert len(domain) == sum(p["horizon_slots"] for p in parents) * 2 * len(outages)
    for digest, (case, pg) in cases.items():
        for name in ("bus", "gen", "branch", "gencost"):
            arrays[f"{digest}_{name}"] = case[name]
        arrays[f"{digest}_shared_pg"] = pg
    pd.DataFrame(parents).to_csv(out / "parent_manifest.csv", index=False)
    pd.DataFrame(domain).to_csv(out / "common_domain_manifest.csv", index=False)
    np.savez_compressed(out / "frozen_electrical_inputs.npz", **arrays)
    ac.dump(out / "input_freeze.json", dict(protocol=protocol, physical_protocol=physical,
            reactive_protocol=corrective, frozen_at_utc=ac.utc(), source_sha256=sources,
            connected_outages=outages, declared_parents=len(parents), declared_cells=len(domain),
            unique_cases=len(cases), ac_solver_called_before_freeze=False,
            input_hashes={p: ac.sha(out / p) for p in ["parent_manifest.csv",
                         "common_domain_manifest.csv", "frozen_electrical_inputs.npz"]}))


def solve_one(payload: dict) -> dict:
    from pypower.runpf import runpf
    from pypower.ppoption import ppoption
    from threadpoolctl import threadpool_limits
    start = time.perf_counter()
    protocol = payload["physical_protocol"]
    attempts, witness = [], None
    native = dict(outcome="numerical_unknown", certificate_success=0, limit_violation=0,
                  numerical_unknown=1, solver_success=0)
    def timeout(_signal, _frame):
        raise TimeoutError("Frozen AC attempt timeout")
    old = signal.signal(signal.SIGALRM, timeout)
    try:
        with threadpool_limits(limits=1):
            for i, setting in enumerate(protocol["solver_attempts"]):
                case = copy.deepcopy(payload["case"])
                case["bus"][:, ac.VA] = 0.
                if i:
                    case["bus"][:, ac.VM] = 1.
                record = dict(layer="native", attempt=i+1, initialization=setting["initialization"])
                capture = io.StringIO()
                try:
                    signal.setitimer(signal.ITIMER_REAL, protocol["maximum_seconds_per_attempt"])
                    with redirect_stdout(capture), redirect_stderr(capture), warnings.catch_warnings(record=True):
                        if i == 0:
                            dc, ok = runpf(copy.deepcopy(case), ppoption(VERBOSE=0, OUT_ALL=0, PF_DC=True))
                            if ok:
                                case["bus"][:, ac.VA] = dc["bus"][:, ac.VA]
                        result, success = runpf(case, ppoption(VERBOSE=0, OUT_ALL=0, PF_ALG=1,
                            PF_MAX_IT=setting["maximum_iterations"], PF_TOL=protocol["pf_tolerance_pu"],
                            ENFORCE_Q_LIMS=False))
                    record["solver_success"] = int(bool(success))
                    if success:
                        native = ac.metrics(result, payload["shared_pg"], protocol)
                        if native["certificate_success"]:
                            witness = {key: result[key] for key in ("bus", "gen", "branch")}
                except Exception as error:
                    record.update(solver_success=0, error=f"{type(error).__name__}: {error}")
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                attempts.append(record)
                if native["solver_success"]:
                    break
    finally:
        signal.signal(signal.SIGALRM, old)
    if witness is not None:
        final = dict(native, certificate_origin="native_setpoint_witness")
    else:
        final = reactive.solve_one(payload)
        witness = final.pop("witness")
        attempts += [dict(layer="reactive", **item) for item in final.pop("attempts")]
    return dict(final, ac_case_sha256=payload["digest"], native_outcome=native["outcome"],
                elapsed_seconds=time.perf_counter()-start, attempts=attempts, witness=witness)


def solve(workers: int) -> None:
    assert 1 <= workers <= 2
    out = HERE / "results"
    frozen = json.loads((out / "input_freeze.json").read_text())
    for p, expected in frozen["source_sha256"].items():
        assert ac.sha(ROOT / p) == expected, f"Source changed after freeze: {p}"
    for p, expected in frozen["input_hashes"].items():
        assert ac.sha(out / p) == expected
    domain = pd.read_csv(out / "common_domain_manifest.csv").fillna("")
    arrays = np.load(out / "frozen_electrical_inputs.npz", allow_pickle=False)
    result_path = out / "unique_case_results.csv"
    witness_path = out / "ac_witnesses.npz"
    attempt_path = out / "solver_attempts.json"
    rows = pd.read_csv(result_path).to_dict("records") if result_path.exists() else []
    witnesses = dict(np.load(witness_path)) if witness_path.exists() else {}
    attempts = json.loads(attempt_path.read_text()) if attempt_path.exists() else []
    done = {r["ac_case_sha256"] for r in rows}
    digests = sorted(set(domain.ac_case_sha256)-{""})
    payloads = []
    for digest in digests:
        if digest in done:
            continue
        case = {n: arrays[f"{digest}_{n}"].copy() for n in ("bus", "gen", "branch", "gencost")}
        case.update(baseMVA=float(arrays["base_mva"]), version="2")
        pg = arrays[f"{digest}_shared_pg"].copy()
        assert ac.case_hash(case, pg) == digest
        payloads.append(dict(digest=digest, case=case, shared_pg=pg,
                             physical_protocol=frozen["physical_protocol"],
                             reactive_protocol=frozen["reactive_protocol"]))
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(solve_one, p) for p in payloads]
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            digest = result["ac_case_sha256"]
            attempts.append(dict(ac_case_sha256=digest, attempts=result.pop("attempts")))
            witness = result.pop("witness")
            if witness is not None:
                witnesses.update({f"{digest}_{n}": v for n, v in witness.items()})
            rows.append(result)
            if i == 1 or i % 50 == 0 or i == len(futures):
                pd.DataFrame(rows).to_csv(result_path, index=False)
                np.savez_compressed(witness_path, **witnesses)
                attempt_path.write_text(json.dumps(attempts, indent=2)+"\n")
                print(json.dumps(dict(stage="solve", percent=round(100*len(rows)/len(digests), 1),
                        unique_done=len(rows), unique_total=len(digests),
                        elapsed_seconds=round(time.perf_counter()-started, 2))), flush=True)
    unique = pd.DataFrame(rows)
    assert len(unique) == len(digests) and not unique.ac_case_sha256.duplicated().any()
    ledger = domain.merge(unique, on="ac_case_sha256", how="left", validate="many_to_one")
    missing = ledger.ac_case_sha256.eq("")
    ledger.loc[missing, "outcome"] = ledger.loc[missing, "input_status"]
    for name in ("certificate_success", "limit_violation", "numerical_unknown", "solver_success"):
        ledger[name] = ledger[name].fillna(0).astype(int)
    ledger["unavailable"] = missing.astype(int)
    assert ((ledger.certificate_success+ledger.limit_violation+ledger.numerical_unknown+ledger.unavailable)==1).all()
    ledger.to_csv(out / "ac_cell_results.csv", index=False)
    summaries = ledger.groupby(["estimator", "regime", "method", "role", "interval"], as_index=False).agg(
        declared_cells=("slot", "size"), certified=("certificate_success", "sum"),
        limit_violations=("limit_violation", "sum"), unknown=("numerical_unknown", "sum"),
        unavailable=("unavailable", "sum"), max_loading=("maximum_apparent_line_loading", "max"),
        max_residual_mva=("maximum_nodal_balance_residual_mva", "max"))
    summaries.to_csv(out / "summary_by_domain.csv", index=False)
    ac.dump(out / "summary.json", dict(declared_cells=len(ledger), unique_electrical_cases=len(unique),
        certified=int(ledger.certificate_success.sum()), limit_violations=int(ledger.limit_violation.sum()),
        numerical_unknown=int(ledger.numerical_unknown.sum()), unavailable=int(ledger.unavailable.sum()),
        all_slots_and_outages_retained=True, maximum_loading=float(unique.maximum_apparent_line_loading.max()),
        maximum_residual_mva=float(unique.maximum_nodal_balance_residual_mva.max()),
        maximum_nonreference_pg_deviation_mw=float(unique.maximum_nonreference_active_plan_deviation_mw.max()),
        elapsed_seconds=time.perf_counter()-started, workers=workers, threads_per_worker=1,
        input_freeze_sha256=ac.sha(out / "input_freeze.json"),
        output_sha256={p: ac.sha(out / p) for p in ["ac_cell_results.csv", "unique_case_results.csv",
                     "ac_witnesses.npz", "solver_attempts.json", "summary_by_domain.csv"]}))


def verify() -> None:
    out = HERE / "results"
    frozen = json.loads((out / "input_freeze.json").read_text())
    summary = json.loads((out / "summary.json").read_text())
    assert ac.sha(out / "input_freeze.json") == summary["input_freeze_sha256"]
    for p, expected in frozen["source_sha256"].items():
        assert ac.sha(ROOT / p) == expected
    for p, expected in {**frozen["input_hashes"], **summary["output_sha256"]}.items():
        assert ac.sha(out / p) == expected
    arrays = np.load(out / "frozen_electrical_inputs.npz")
    witnesses = np.load(out / "ac_witnesses.npz")
    unique = pd.read_csv(out / "unique_case_results.csv")
    ledger = pd.read_csv(out / "ac_cell_results.csv").fillna("")
    parents = pd.read_csv(out / "parent_manifest.csv")
    keys = ["parent_id", "role", "slot", "outage"]
    assert not ledger.duplicated(keys).any()
    expected = {(p.parent_id, role, t, outage) for p in parents.itertuples()
                for role in frozen["protocol"]["roles"] for t in range(p.horizon_slots)
                for outage in frozen["connected_outages"]}
    assert set(map(tuple, ledger[keys].to_numpy())) == expected
    checked, max_residual = 0, 0.
    for row in unique.itertuples():
        if not row.certificate_success:
            continue
        digest = row.ac_case_sha256
        case = {n: witnesses[f"{digest}_{n}"].copy() for n in ("bus", "gen", "branch")}
        case.update(baseMVA=float(arrays["base_mva"]), version="2",
                    gencost=arrays[f"{digest}_gencost"].copy())
        original = {n: arrays[f"{digest}_{n}"] for n in ("bus", "gen", "branch")}
        np.testing.assert_array_equal(case["bus"][:, [ac.BUS_I, ac.BUS_TYPE, ac.PD, ac.QD, ac.VMIN, ac.VMAX]],
                                      original["bus"][:, [ac.BUS_I, ac.BUS_TYPE, ac.PD, ac.QD, ac.VMIN, ac.VMAX]])
        np.testing.assert_array_equal(case["gen"][:, [ac.GEN_BUS, ac.QMAX, ac.QMIN, ac.PMAX, ac.PMIN, ac.GEN_STATUS]],
                                      original["gen"][:, [ac.GEN_BUS, ac.QMAX, ac.QMIN, ac.PMAX, ac.PMIN, ac.GEN_STATUS]])
        np.testing.assert_array_equal(case["branch"][:, :original["branch"].shape[1]], original["branch"])
        measured = ac.metrics(case, arrays[f"{digest}_shared_pg"], frozen["physical_protocol"])
        assert measured["certificate_success"] == 1
        max_residual = max(max_residual, measured["maximum_nodal_balance_residual_mva"])
        checked += 1
    assert checked == int(unique.certificate_success.sum())
    ac.dump(out / "independent_verification.json", dict(complete_domain_exact=True,
        all_output_hashes_match=True, physical_inputs_unchanged=True, independently_checked_witnesses=checked,
        maximum_nodal_balance_residual_mva=max_residual, verification_time_utc=ac.utc()))
    print(json.dumps(dict(stage="verified", **summary, witnesses_checked=checked)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["freeze", "solve", "verify"])
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.stage == "freeze":
        freeze()
    elif args.stage == "solve":
        solve(args.workers)
    else:
        verify()
