"""Independent RTS-24 transfer of every saved, realized Exp33 task profile.

No workload decision or baseline is fitted here. Missing trajectories and
incomplete labels remain in the complete predeclared cell denominator.
"""
from __future__ import annotations

import os
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "code/src"), str(ROOT / "vendor")]
import numpy as np
import pandas as pd
from aicdr.optimization import power_system_from_ppc, build_n1_security_factors
from pypower.case24_ieee_rts import case24_ieee_rts

SPEC = importlib.util.spec_from_file_location("spatial_network", ROOT / "experiments/exp33_spatial_contract/network.py")
NETWORK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NETWORK)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class RTSNetwork(NETWORK.FrozenNetwork):
    """Same independently checked dispatch evaluator on the RTS-24 topology."""
    def __init__(self, event, rating, background_event, background_recovery):
        ppc = case24_ieee_rts()
        ppc["branch"][:, 5] *= rating
        self.system = power_system_from_ppc(ppc)
        self.security = build_n1_security_factors(self.system)
        self.event = np.asarray(event, dtype=bool)
        self.site_buses = np.array([2, 7, 14, 20], dtype=int)
        self.base_load = self.system.bus[:, 2, None] * np.where(
            self.event, background_event, background_recovery)[None, :]
        self.cache = {}
        self.n_slots = len(self.event)
        self.n_sites = 4
        self.credible_outages = int(self.security[3])
        self.excluded_islanding_outages = len(self.system.branch) - self.credible_outages
        self.full_value_scope = "complete saved event and recovery horizon"


def main():
    began = time.perf_counter()
    here = Path(__file__).resolve().parent
    source = ROOT / "experiments/exp33_spatial_contract/results/final"
    if not (source / "scoring_manifest.json").exists():
        raise RuntimeError("Exp33 must finish and freeze independent scoring before transfer")
    out = here / "results/final"
    out.mkdir(parents=True, exist_ok=True)
    protocol = json.loads((here / "protocol.json").read_text())
    # The frozen planning inventory is authoritative. A scorer may have no
    # trajectory to write for a terminal infeasible case; that case still
    # belongs to the declared network-transfer denominator.
    inventory = pd.read_csv(source / "planning_results.csv").set_index("cell", verify_integrity=True)
    scored = pd.read_csv(source / "scored_results.csv").set_index("cell", verify_integrity=True)
    plans = scored.combine_first(inventory).reindex(inventory.index).reset_index()
    paths = sorted((source / "trajectories").glob("*_realized.npz"))
    frozen = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol": protocol,
        "source_scoring_manifest_sha256": sha(source / "scoring_manifest.json"),
        "source_scored_results_sha256": sha(source / "scored_results.csv"),
        "source_planning_results_sha256": sha(source / "planning_results.csv"),
        "profile_hashes": {p.name: sha(p) for p in paths},
        "implementation_sha256": sha(__file__),
        "network_implementation_sha256": sha(ROOT / "experiments/exp33_spatial_contract/network.py"),
        "cells": len(plans) * len(protocol["background_scenarios"]),
    }
    if (out / "frozen_inputs.json").exists():
        old = json.loads((out / "frozen_inputs.json").read_text())
        for key in ("protocol", "profile_hashes", "source_scored_results_sha256", "source_planning_results_sha256", "implementation_sha256"):
            if old[key] != frozen[key]:
                raise RuntimeError("Frozen transfer inputs changed; retain this run and use a new version")
    else:
        (out / "frozen_inputs.json").write_text(json.dumps(frozen, indent=2) + "\n")
    rows, networks = [], {}
    for plan in plans.to_dict("records"):
        path = source / "trajectories" / (plan["cell"] + "_realized.npz")
        for background in protocol["background_scenarios"]:
            row = {k: plan[k] for k in ("cell", "day", "regime", "method", "service_fraction", "risk_budget_multiplier", "jobs") if k in plan}
            row.update(network="RTS-24", background=background["name"],
                       planned_executable=bool(plan["success"]),
                       label_coverage=plan.get("realized_label_coverage", np.nan))
            if not path.exists():
                row.update(status="no_executable_profile" if not plan["success"] else "incomplete_scoring_labels")
                rows.append(row)
                continue
            if frozen["profile_hashes"][path.name] != sha(path):
                raise RuntimeError("A realized task profile changed during transfer")
            data = np.load(path)
            event = data["event_mask"]
            rating = protocol["branch_rating_factors"][plan["regime"]]
            key = (len(event), rating, background["name"])
            if key not in networks:
                networks[key] = RTSNetwork(event, rating, background["event"], background["recovery"])
            network = networks[key]
            val = network.value(data["true_reference_mw"], data["returned_meter_mw"],
                                operator_cost=float(plan["nonenergy_cost_usd"]),
                                payment_rate=protocol["payment_per_mwh_usd"],
                                claimed_credit_mwh=float(plan["realized_claimed_credit_mwh"]))
            failures = val.pop("n1_failures")
            row.update(val, status="evaluated", credible_outages=network.credible_outages,
                       total_interval_counterfactuals=2*len(event),
                       source_profile_sha256=frozen["profile_hashes"][path.name],
                       source_decision_sha256=str(data["source_decision_sha256"]))
            if failures:
                row["first_dispatch_error"] = failures[0]["message"]
            rows.append(row)
        pd.DataFrame(rows).to_csv(out / "transfer_results.csv", index=False)
        print(json.dumps({"stage":"RTS-24 transfer", "percent":round(100*len(rows)/frozen["cells"], 1),
                          "cell":plan["cell"]}), flush=True)
    frame = pd.DataFrame(rows)
    summary = {
        "cells_retained": len(frame), "evaluated_cells": int((frame.status == "evaluated").sum()),
        "expected_cells": frozen["cells"], "runtime_seconds": time.perf_counter()-began,
        "threads": 1, "result_sha256": sha(out / "transfer_results.csv"),
        "valuation_scope": "all saved task profiles, complete recovery, fixed RTS-24 topology; no rescheduling",
        "numerical_dispatch_outcomes": frame.get("n1_feasible",pd.Series(dtype=bool)).value_counts(dropna=False).astype(int).to_dict(),
    }
    summary["numerical_dispatch_outcomes"] = {str(k):v for k,v in summary["numerical_dispatch_outcomes"].items()}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
