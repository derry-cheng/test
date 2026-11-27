#!/usr/bin/env python3
"""Read-only independent checks of the frozen AC domain and saved witnesses."""
from __future__ import annotations
import os
for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "vendor"))
from pypower.case9 import case9
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.makeSbus import makeSbus
from pypower.idx_bus import BUS_I, BUS_TYPE, PD, QD, VM, VA, VMIN, VMAX, REF
from pypower.idx_gen import GEN_BUS, PG, QG, QMAX, QMIN, PMIN, PMAX, GEN_STATUS
from pypower.idx_brch import RATE_A, BR_STATUS, PF, QF, PT, QT


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_layer(layer: str) -> dict:
    source = HERE / "results" / layer
    corrected = HERE / "results" / f"{layer}_reactive"
    frozen = json.loads((source / "input_freeze.json").read_text())
    amendment = json.loads((corrected / "protocol_freeze.json").read_text())
    for table in (frozen["source_sha256"], amendment["source_sha256"]):
        for name, expected in table.items():
            assert sha(ROOT / name) == expected, f"Changed source: {name}"
    for name, expected in frozen["input_hashes"].items():
        assert sha(source / name) == expected
    for folder in (source, corrected):
        summary = json.loads((folder / "summary.json").read_text())
        for name, expected in summary["output_hashes"].items():
            assert sha(folder / name) == expected
    original = pd.read_csv(source / "ac_cell_results.csv").fillna("")
    reactive = pd.read_csv(corrected / "ac_cell_results.csv").fillna("")
    key = ["parent_id", "layer", "scenario", "role", "snapshot", "outage"]
    left = set(map(tuple, original[key].to_numpy()))
    right = set(map(tuple, reactive[key].to_numpy()))
    assert left == right and len(left) == len(reactive) == frozen["declared_ac_cells"]
    assert set(reactive.role) == {"no_event", "event"}
    assert all(set(group.outage) == set(frozen["connected_outages"])
               for _, group in reactive.groupby(key[:-1]))
    assert set(reactive.outcome) <= {"certified", "converged_limit_violation",
                                   "numerical_unknown", "trajectory_unavailable", "dc_dispatch_unavailable"}
    assert ((reactive.certificate_success + reactive.limit_violation +
             reactive.numerical_unknown + reactive.unavailable) == 1).all()
    arrays = np.load(source / "frozen_electrical_inputs.npz")
    witness = np.load(corrected / "reactive_witnesses.npz")
    unique = pd.read_csv(corrected / "unique_case_results.csv")
    base = case9()
    for name in ("bus", "gen", "branch", "gencost"):
        base[name] = np.asarray(base[name], float)
    checked_inputs = checked_witnesses = 0
    maxima = {"fixed_pg_error_mw": 0., "nodal_balance_residual_mva": 0.,
              "original_load_change_mw": 0., "original_reactive_load_change_mvar": 0.,
              "reference_pg_mw": -float("inf")}
    reference_min_margin = float("inf")
    reference_max_margin = float("inf")
    for digest in unique.ac_case_sha256:
        bus, gen, branch = (arrays[f"{digest}_{name}"] for name in ("bus", "gen", "branch"))
        pg = arrays[f"{digest}_shared_pg"]
        assert all(a.dtype == np.float64 for a in (bus, gen, branch))
        np.testing.assert_array_equal(gen[:, PG], pg)
        np.testing.assert_array_equal(gen[:, [GEN_BUS, QMAX, QMIN, PMAX, PMIN, GEN_STATUS]],
                                      base["gen"][:, [GEN_BUS, QMAX, QMIN, PMAX, PMIN, GEN_STATUS]])
        np.testing.assert_array_equal(bus[:, [BUS_I, BUS_TYPE, VM, VA, VMIN, VMAX]],
                                      base["bus"][:, [BUS_I, BUS_TYPE, VM, VA, VMIN, VMAX]])
        np.testing.assert_array_equal(arrays[f"{digest}_gencost"], base["gencost"])
        fixed_branch_columns = [i for i in range(branch.shape[1]) if i not in (RATE_A, BR_STATUS)]
        np.testing.assert_array_equal(branch[:, fixed_branch_columns], base["branch"][:, fixed_branch_columns])
        checked_inputs += 1
        if f"{digest}_bus" not in witness:
            continue
        wb, wg, wl = (witness[f"{digest}_{name}"] for name in ("bus", "gen", "branch"))
        np.testing.assert_array_equal(wb[:, [BUS_I, BUS_TYPE, PD, QD, VMIN, VMAX]],
                                      bus[:, [BUS_I, BUS_TYPE, PD, QD, VMIN, VMAX]])
        np.testing.assert_array_equal(wg[:, [GEN_BUS, QMAX, QMIN, PMAX, PMIN, GEN_STATUS]],
                                      gen[:, [GEN_BUS, QMAX, QMIN, PMAX, PMIN, GEN_STATUS]])
        np.testing.assert_array_equal(wl[:, :branch.shape[1]], branch)
        refs = np.flatnonzero(np.isin(wg[:, GEN_BUS], bus[bus[:, BUS_TYPE] == REF, BUS_I]))
        assert len(refs) == 1
        nonref = np.setdiff1d(np.arange(len(gen)), refs)
        error = float(abs(wg[nonref, PG] - pg[nonref]).max())
        assert error <= 1e-6
        maxima["fixed_pg_error_mw"] = max(maxima["fixed_pg_error_mw"], error)
        assert np.all(wg[:, PG] >= gen[:, PMIN] - 1e-5) and np.all(wg[:, PG] <= gen[:, PMAX] + 1e-5)
        assert np.all(wg[:, QG] >= gen[:, QMIN] - 1e-5) and np.all(wg[:, QG] <= gen[:, QMAX] + 1e-5)
        assert np.all(wb[:, VM] >= bus[:, VMIN] - 1e-6) and np.all(wb[:, VM] <= bus[:, VMAX] + 1e-6)
        active = wl[:, BR_STATUS] > 0
        apparent = np.maximum(np.hypot(wl[active, PF], wl[active, QF]),
                              np.hypot(wl[active, PT], wl[active, QT]))
        assert np.all(apparent <= wl[active, RATE_A] * (1 + 1e-6))
        case = dict(version="2", baseMVA=float(arrays["base_mva"]), bus=wb.copy(),
                    gen=wg.copy(), branch=wl.copy(), gencost=arrays[f"{digest}_gencost"].copy())
        internal = ext2int(case)
        ybus, _, _ = makeYbus(internal["baseMVA"], internal["bus"], internal["branch"])
        v = internal["bus"][:, VM] * np.exp(1j * internal["bus"][:, VA] * np.pi / 180)
        residual = float(abs(v * np.conj(ybus @ v) -
                             makeSbus(internal["baseMVA"], internal["bus"], internal["gen"])).max()
                         * internal["baseMVA"])
        assert residual <= 1e-5
        maxima["nodal_balance_residual_mva"] = max(maxima["nodal_balance_residual_mva"], residual)
        maxima["reference_pg_mw"] = max(maxima["reference_pg_mw"], float(wg[refs[0], PG]))
        reference_min_margin = min(reference_min_margin, float(wg[refs[0], PG] - gen[refs[0], PMIN]))
        reference_max_margin = min(reference_max_margin, float(gen[refs[0], PMAX] - wg[refs[0], PG]))
        checked_witnesses += 1
    assert checked_witnesses == int(unique.certificate_origin.eq("corrective_reactive_feasibility").sum())
    return dict(layer=layer, input_hashes_match=True, output_hashes_match=True,
                complete_denominator_retained=True, both_no_event_and_event_covered=True,
                checked_electrical_inputs=checked_inputs, independently_checked_new_witnesses=checked_witnesses,
                native_voltage_generator_and_line_bounds_unchanged=True,
                fixed_nonreference_pg_linear_equalities_confirmed=True, maxima=maxima,
                reference_lower_active_bound_min_margin_mw=reference_min_margin,
                reference_upper_active_bound_min_margin_mw=reference_max_margin)


if __name__ == "__main__":
    evidence = [verify_layer(layer) for layer in ("planned", "realized")]
    output = HERE / "results" / "independent_verification.json"
    output.write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))
