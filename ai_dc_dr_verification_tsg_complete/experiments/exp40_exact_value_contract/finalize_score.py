#!/usr/bin/env python3
"""Reconcile every frozen quotation with its new native-cost AC witnesses."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    out = HERE / "final_results"
    out.mkdir(parents=True, exist_ok=True)
    scoring_path = HERE / "scoring/scored_results.csv"
    scoring_manifest_path = HERE / "scoring/scoring_manifest.json"
    scoring_manifest = json.loads(scoring_manifest_path.read_text())
    assert sha(scoring_path) == scoring_manifest["output_sha256"]["scored_results.csv"]
    data = pd.read_csv(scoring_path)
    assert len(data) == 48 and not data.duplicated(["suite", "cell"]).any()
    actual_manifest_path = HERE / "scoring/actual_dispatch_inputs_frozen.json"
    actual_manifest = json.loads(actual_manifest_path.read_text())
    entries = {entry["key"]: entry for entry in actual_manifest["entries"]}
    ac_path = HERE / "ac_native/realized/results/fixed_topology_values.csv"
    ac_summary_path = HERE / "ac_native/realized/results/valuation_summary.json"
    ac_summary = json.loads(ac_summary_path.read_text())
    assert sha(ac_path) == ac_summary["output_sha256"]["fixed_topology_values.csv"]
    ac = pd.read_csv(ac_path)
    sources = {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), scoring_path, scoring_manifest_path,
        actual_manifest_path, ac_path, ac_summary_path, HERE / "planning_ac_quotation/quotes_frozen.json",
        HERE / "planning_ac_quotation/exposure_scope.json"]}
    physical_signatures = set()
    for index, row in data.iterrows():
        key = row.suite + "__" + row.method
        entry = entries[key]
        canonical_path = ROOT / entry["path"]
        assert sha(canonical_path) == entry["sha256"]
        own_path = ROOT / row.realized_trajectory_path
        assert sha(own_path) == row.realized_trajectory_sha256
        own = np.load(own_path); canonical = np.load(canonical_path)
        comparisons = [("true_reference_mw", "baseline_scenarios_mw"), ("returned_meter_mw", "returned_profiles_mw"),
                       ("reference_generation_mw", "reference_generation_mw"), ("event_generation_mw", "event_generation_mw")]
        exact = all(np.array_equal(own[left], canonical[right][0]) for left, right in comparisons)
        exact &= np.array_equal(own["event_mask"], canonical["event_mask"])
        assert exact
        physical_signatures.add(hashlib.sha256(b"".join(own[left].tobytes() for left, _ in comparisons)).hexdigest())
        for path in [canonical_path, own_path]:
            sources[str(path.relative_to(ROOT))] = sha(path)
        values = ac[ac.quotation_key.eq(key)]
        all_topologies = (len(values) == 7 and set(values.outage) == {-1, 1, 2, 4, 5, 7, 8}
                          and values.all_slots_certified.eq(True).all() and values.horizon_slots.eq(108).all())
        native_margin = float(row.realized_native_dc_margin_usd)
        ac_margin = float(values.native_ac_saving_usd.min() - row.resource_cost_usd - row.realized_payment_usd)
        planned_ac_ok = bool(row.planned_complete_admission)
        planned_dc_ok = planned_ac_ok and row.planned_native_minimum_margin_usd > 1e-8
        actual_non_economic = (bool(row.realized_resources_pass) and bool(row.realized_verification_pass)
                              and bool(row.realized_delivery_pass) and row.realized_operator_net_usd >= -1e-8)
        dc_complete = planned_dc_ok and actual_non_economic and native_margin > 1e-8
        ac_complete = planned_ac_ok and actual_non_economic and all_topologies and ac_margin > 1e-8
        data.loc[index, "planned_native_dc_complete_admission"] = planned_dc_ok
        data.loc[index, "planned_ac_complete_admission"] = planned_ac_ok
        data.loc[index, "realized_ac_all_slots_topologies_certified"] = all_topologies
        data.loc[index, "realized_ac_minimum_saving_usd"] = float(values.native_ac_saving_usd.min())
        data.loc[index, "realized_ac_maximum_saving_usd"] = float(values.native_ac_saving_usd.max())
        data.loc[index, "realized_ac_minimum_margin_usd"] = ac_margin
        data.loc[index, "realized_ac_binding_outage"] = int(values.loc[values.native_ac_saving_usd.idxmin(), "outage"])
        data.loc[index, "strict_native_dc_admitted"] = dc_complete
        data.loc[index, "strict_native_ac_admitted"] = ac_complete
        data.loc[index, "same_new_native_ac_electrical_inputs"] = exact
    data.to_csv(out / "all_contract_results.csv", index=False)
    capacity = pd.concat([pd.read_csv(HERE / "results" / suite / "capacity_bounds.csv") for suite in
                          ["closing_core", "closing_joint", "closing_queue14", "closing_queue28"]], ignore_index=True)
    capacity.to_csv(out / "capacity_bounds.csv", index=False)
    admitted = data[data.strict_native_ac_admitted.eq(True)]
    summary = dict(finalized_at_utc=datetime.now(timezone.utc).isoformat(),
        scope="Retrospective native-quadratic schedule/quantity optimization and new-Pg complete-horizon AC valuation. All predeclared commercial quantities remain visible.",
        capacity_comparisons=8, capacity_bound_solves=len(capacity), all_capacity_bounds_optimal=bool(capacity.optimal.all()),
        original_offer_cells=40, additional_planning_ac_offer_cells=8, total_contract_cells=len(data),
        planned_native_dc_admitted=int(data.planned_native_dc_complete_admission.sum()),
        planned_ac_admitted=int(data.planned_ac_complete_admission.sum()),
        strict_realized_native_dc_admitted=int(data.strict_native_dc_admitted.sum()),
        strict_realized_native_ac_admitted=int(data.strict_native_ac_admitted.sum()),
        additional_planning_ac_realized_admitted=int(data.loc[data.experiment_arm.eq("additional_planning_ac_eight"), "strict_native_ac_admitted"].sum()),
        independent_complete_day_regimes=admitted[["day", "regime"]].drop_duplicates().to_dict("records"),
        unique_realized_load_and_generation_pairs=len(physical_signatures),
        realized_minimum_ac_saving_usd=float(data.realized_ac_minimum_saving_usd.min()),
        price_per_mwh_usd=10., original_risk_accuracy_and_task_limits_changed=False,
        retrospective_exposure_disclosed=True, no_actual_dependent_requotation=True,
        source_sha256=sources, output_sha256={name: sha(out / name) for name in ["all_contract_results.csv", "capacity_bounds.csv"]})
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ["source_sha256", "output_sha256"]}, indent=2))


if __name__ == "__main__":
    main()
