#!/usr/bin/env python3
"""Corrective Q/V feasibility with exact equality to the frozen DC active plan."""
from __future__ import annotations

import os
for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stdout, redirect_stderr
import copy
import io
import json
from pathlib import Path
import signal
import time
import warnings

import numpy as np
import pandas as pd
from scipy import sparse
from run import (ROOT, HERE, sha, dump, utc, case_hash, metrics,
                 BUS_I, BUS_TYPE, REF, GEN_BUS, GEN_STATUS)


def solve_one(payload: dict) -> dict:
    from pypower.runopf import runopf
    from pypower.ppoption import ppoption
    from threadpoolctl import threadpool_limits
    case = copy.deepcopy(payload["case"])
    nb, ng = len(case["bus"]), len(case["gen"])
    reference_buses = case["bus"][case["bus"][:, BUS_TYPE] == REF, BUS_I].astype(int)
    reference = np.flatnonzero(np.isin(case["gen"][:, GEN_BUS].astype(int), reference_buses) &
                              (case["gen"][:, GEN_STATUS] > 0))
    if len(reference) != 1:
        raise ValueError("Reference-generator identity changed")
    nonref = np.setdiff1d(np.flatnonzero(case["gen"][:, GEN_STATUS] > 0), reference)
    # Standard AC OPF variable order [Va, Vm, Pg, Qg], Pg in per unit.
    case["A"] = sparse.csr_matrix((np.ones(len(nonref)),
                                  (np.arange(len(nonref)), 2 * nb + nonref)),
                                 shape=(len(nonref), 2 * nb + 2 * ng))
    case["l"] = payload["shared_pg"][nonref] / case["baseMVA"]
    case["u"] = case["l"].copy()
    outcome = dict(outcome="numerical_unknown", certificate_success=0, limit_violation=0,
                   numerical_unknown=1, solver_success=0)
    attempts, witness = [], None
    protocol = payload["reactive_protocol"]
    def timeout(_signum, _frame):
        raise TimeoutError("Predeclared reactive-recourse attempt time limit exceeded")
    old = signal.signal(signal.SIGALRM, timeout)
    begin = time.perf_counter()
    try:
        with threadpool_limits(limits=1):
            for index, setting in enumerate(protocol["solver_attempts"]):
                capture = io.StringIO()
                record = dict(attempt=index + 1, algorithm=setting["algorithm"])
                start = time.perf_counter()
                try:
                    signal.setitimer(signal.ITIMER_REAL, protocol["maximum_seconds_per_attempt"])
                    with redirect_stdout(capture), redirect_stderr(capture), warnings.catch_warnings(record=True) as caught:
                        result = runopf(copy.deepcopy(case), ppoption(
                            VERBOSE=0, OUT_ALL=0, OPF_ALG=setting["algorithm"],
                            OPF_VIOLATION=protocol["constraint_tolerance_pu"],
                            PDIPM_FEASTOL=protocol["constraint_tolerance_pu"],
                            PDIPM_MAX_IT=setting["maximum_iterations"]))
                    output = result.get("raw", {}).get("output", {})
                    record.update(solver_success=int(bool(result.get("success", False))),
                                  iterations=int(output.get("iterations", -1)),
                                  warnings=len(caught), message=str(output.get("message", "")))
                    if result.get("success", False):
                        outcome = metrics(result, payload["shared_pg"], payload["physical_protocol"])
                        record["independent_outcome"] = outcome["outcome"]
                        if outcome["certificate_success"]:
                            witness = {key: result[key] for key in ("bus", "gen", "branch")}
                except Exception as error:
                    record.update(solver_success=0, message=f"{type(error).__name__}: {error}")
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                record["elapsed_seconds"] = time.perf_counter() - start
                if capture.getvalue():
                    record["solver_output"] = capture.getvalue()[-2000:]
                attempts.append(record)
                if outcome["certificate_success"]:
                    break
    finally:
        signal.signal(signal.SIGALRM, old)
    return dict(ac_case_sha256=payload["digest"], **outcome,
                certificate_origin="corrective_reactive_feasibility",
                elapsed_seconds=time.perf_counter() - begin, attempt_count=len(attempts),
                attempts=attempts, witness=witness)


def main(layer: str, workers: int) -> None:
    if not 1 <= workers <= 2:
        raise ValueError("At most two single-thread workers are authorized")
    source = HERE / "results" / layer
    out = HERE / "results" / f"{layer}_reactive"
    out.mkdir(parents=True, exist_ok=True)
    protocol = json.loads((HERE / "reactive_protocol.json").read_text())
    original = json.loads((source / "input_freeze.json").read_text())
    for name, expected in original["input_hashes"].items():
        if sha(source / name) != expected:
            raise RuntimeError("Underlying electrical input changed")
    paths = [HERE / "reactive_protocol.json", Path(__file__), HERE / "run.py",
             source / "input_freeze.json", source / "unique_case_results.csv",
             source / "ac_cell_results.csv", source / "frozen_electrical_inputs.npz"]
    sources = {str(path.relative_to(ROOT)): sha(path) for path in paths}
    frozen_path = out / "protocol_freeze.json"
    if frozen_path.exists():
        frozen = json.loads(frozen_path.read_text())
        if frozen["source_sha256"] != sources:
            raise RuntimeError("Reactive-recourse protocol/source changed")
    else:
        dump(frozen_path, dict(protocol=protocol, frozen_at_utc=utc(), source_sha256=sources,
                              declared_ac_cells=original["declared_ac_cells"],
                              native_setpoint_results_known=True, recourse_solves_started=False))
    native = pd.read_csv(source / "unique_case_results.csv")
    domain = pd.read_csv(source / "common_domain_manifest.csv").fillna("")
    arrays = np.load(source / "frozen_electrical_inputs.npz", allow_pickle=False)
    result_path = out / "unique_case_results.csv"
    attempts_path = out / "solver_attempts.csv"
    witness_path = out / "reactive_witnesses.npz"
    if result_path.exists():
        rows = pd.read_csv(result_path).to_dict("records")
        attempts = pd.read_csv(attempts_path).to_dict("records") if attempts_path.exists() else []
        witnesses = dict(np.load(witness_path)) if witness_path.exists() else {}
    else:
        # A witness satisfying the stricter fixed-Vg model also satisfies the
        # free-but-bounded-Vg recourse model with exactly the same physical data.
        retained = native[native.certificate_success.eq(1)].copy()
        retained["certificate_origin"] = "retained_native_setpoint_witness"
        rows, attempts, witnesses = retained.to_dict("records"), [], {}
    done = {row["ac_case_sha256"] for row in rows}
    payloads = []
    for digest in sorted(set(native.ac_case_sha256) - done):
        case = {key: arrays[f"{digest}_{key}"].copy() for key in ("bus", "gen", "branch", "gencost")}
        case.update(baseMVA=float(arrays["base_mva"]), version="2")
        pg = arrays[f"{digest}_shared_pg"].copy()
        if case_hash(case, pg) != digest:
            raise RuntimeError("Electrical input hash mismatch")
        payloads.append(dict(digest=digest, case=case, shared_pg=pg,
                             reactive_protocol=protocol, physical_protocol=original["protocol"]))
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(solve_one, item) for item in payloads]
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            digest = result["ac_case_sha256"]
            for item in result.pop("attempts"):
                attempts.append(dict(ac_case_sha256=digest, **item))
            witness = result.pop("witness")
            if witness is not None:
                witnesses.update({f"{digest}_{key}": value for key, value in witness.items()})
            rows.append(result)
            pd.DataFrame(rows).to_csv(result_path, index=False)
            pd.DataFrame(attempts).to_csv(attempts_path, index=False)
            if index == 1 or index % 10 == 0 or index == len(futures):
                np.savez_compressed(witness_path, **witnesses)
                print(json.dumps(dict(layer=layer, stage="reactive_recourse",
                                      percent=round(100 * index / max(1, len(futures)), 1),
                                      corrected_unique=index, attempted_unique=len(futures),
                                      elapsed_seconds=round(time.perf_counter() - start, 2))), flush=True)
    unique = pd.DataFrame(rows)
    if set(unique.ac_case_sha256) != set(native.ac_case_sha256) or unique.ac_case_sha256.duplicated().any():
        raise RuntimeError("Incomplete reactive electrical domain")
    unique.to_csv(result_path, index=False)
    pd.DataFrame(attempts).to_csv(attempts_path, index=False)
    np.savez_compressed(witness_path, **witnesses)
    ledger = domain.merge(unique, on="ac_case_sha256", how="left", validate="many_to_one")
    missing = ledger.ac_case_sha256.eq("")
    ledger.loc[missing, "outcome"] = "trajectory_unavailable"
    ledger.loc[missing & ledger.input_status.eq("dc_dispatch_unavailable"), "outcome"] = "dc_dispatch_unavailable"
    for field in ("certificate_success", "limit_violation", "numerical_unknown", "solver_success"):
        ledger[field] = ledger[field].fillna(0).astype(int)
    ledger["unavailable"] = missing.astype(int)
    if len(ledger) != original["declared_ac_cells"] or ledger.outcome.isna().any():
        raise RuntimeError("Incomplete declared AC denominator")
    if not ((ledger.certificate_success + ledger.limit_violation +
             ledger.numerical_unknown + ledger.unavailable) == 1).all():
        raise RuntimeError("Invalid outcome classification")
    ledger.to_csv(out / "ac_cell_results.csv", index=False)
    summary = ledger.groupby(["layer", "estimator", "regime", "method", "role"], as_index=False).agg(
        declared_cells=("outage", "size"), certified=("certificate_success", "sum"),
        converged_limit_violation=("limit_violation", "sum"), numerical_unknown=("numerical_unknown", "sum"),
        unavailable=("unavailable", "sum"), max_apparent_loading=("maximum_apparent_line_loading", "max"),
        max_voltage_violation_pu=("maximum_voltage_violation_pu", "max"),
        max_nonreference_pg_deviation_mw=("maximum_nonreference_active_plan_deviation_mw", "max"),
        max_nodal_balance_residual_mva=("maximum_nodal_balance_residual_mva", "max"))
    summary["certified_fraction_complete_domain"] = summary.certified / summary.declared_cells
    summary.to_csv(out / "summary.csv", index=False)
    totals = dict(layer=layer, declared_parent_cells=original["declared_parent_cells"],
                  declared_ac_cells=len(ledger), unique_electrical_cases=len(unique),
                  retained_native_witnesses=int(unique.certificate_origin.eq("retained_native_setpoint_witness").sum()),
                  reactive_solved_witnesses=int((unique.certificate_origin.eq("corrective_reactive_feasibility") &
                                                unique.certificate_success.eq(1)).sum()),
                  certified=int(ledger.certificate_success.sum()),
                  converged_limit_violation=int(ledger.limit_violation.sum()),
                  numerical_unknown=int(ledger.numerical_unknown.sum()), unavailable=int(ledger.unavailable.sum()),
                  complete_declared_domain_retained=True, native_pf_results_preserved=True,
                  completed_at_utc=utc(), workers=workers, threads_per_worker=1,
                  elapsed_seconds=time.perf_counter() - start, protocol_freeze_sha256=sha(frozen_path),
                  output_hashes={name: sha(out / name) for name in
                                 ("unique_case_results.csv", "ac_cell_results.csv", "summary.csv",
                                  "solver_attempts.csv", "reactive_witnesses.npz")})
    dump(out / "summary.json", totals)
    print(json.dumps(totals), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--layer", required=True, choices=["planned", "realized"])
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    main(args.layer, args.workers)
