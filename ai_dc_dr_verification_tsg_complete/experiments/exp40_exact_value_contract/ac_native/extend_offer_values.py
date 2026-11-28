#!/usr/bin/env python3
"""Independently bridge all 48 frozen offers to identical new-Pg AC inputs."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EXP40 = HERE.parent
ROOT = EXP40.parents[1]
OUT = HERE / "all_offers"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source_paths = [Path(__file__), EXP40 / "final_results/all_contract_results.csv",
                    EXP40 / "final_results/summary.json", EXP40 / "scoring/scoring_manifest.json",
                    EXP40 / "scoring/actual_dispatch_inputs_frozen.json",
                    EXP40 / "planning_ac_quotation/dispatch_inputs_frozen.json",
                    EXP40 / "planning_ac_quotation/quotes_frozen.json"]
    for layer in ("planned", "realized"):
        source_paths.extend(HERE / layer / "results" / name for name in (
            "fixed_topology_values.csv", "valuation_summary.json", "input_freeze.json",
            "independent_verification.json"))
    sources = {str(path.relative_to(ROOT)): sha(path) for path in source_paths}
    final_summary = json.loads((EXP40 / "final_results/summary.json").read_text())
    assert sha(EXP40 / "final_results/all_contract_results.csv") == final_summary["output_sha256"][
        "all_contract_results.csv"]
    data = pd.read_csv(EXP40 / "final_results/all_contract_results.csv")
    assert len(data) == 48 and not data.duplicated(["suite", "cell"]).any()
    manifests = {
        "planned": json.loads((EXP40 / "planning_ac_quotation/dispatch_inputs_frozen.json").read_text()),
        "realized": json.loads((EXP40 / "scoring/actual_dispatch_inputs_frozen.json").read_text()),
    }
    entries = {layer: {entry["key"]: entry for entry in manifest["entries"]}
               for layer, manifest in manifests.items()}
    values = {layer: pd.read_csv(HERE / layer / "results/fixed_topology_values.csv")
              for layer in manifests}
    for layer in manifests:
        recorded = json.loads((HERE / layer / "results/valuation_summary.json").read_text())
        assert sha(HERE / layer / "results/fixed_topology_values.csv") == recorded["output_sha256"][
            "fixed_topology_values.csv"]
    mappings, long_rows, offer_rows = [], [], []
    for row in data.itertuples():
        key = row.suite + "__" + row.method
        planned_path = ROOT / row.source_trajectory_path
        actual_path = ROOT / row.realized_trajectory_path
        assert sha(planned_path) == row.source_trajectory_sha256
        assert sha(actual_path) == row.realized_trajectory_sha256
        planned, actual = np.load(planned_path), np.load(actual_path)
        exact_checks = {}
        for layer in manifests:
            entry = entries[layer][key]
            path = ROOT / entry["path"]
            assert sha(path) == entry["sha256"]
            sources[entry["path"]] = sha(path)
            canonical = np.load(path)
            if layer == "planned":
                for name in ("baseline_scenarios_mw", "returned_profiles_mw",
                             "reference_generation_mw", "event_mask"):
                    exact_checks["planned_" + name] = bool(np.array_equal(planned[name], canonical[name]))
            else:
                pairs = [("true_reference_mw", "baseline_scenarios_mw"),
                         ("returned_meter_mw", "returned_profiles_mw"),
                         ("reference_generation_mw", "reference_generation_mw"),
                         ("event_generation_mw", "event_generation_mw")]
                for original, compared in pairs:
                    exact_checks["realized_" + original] = bool(np.array_equal(actual[original], canonical[compared][0]))
                exact_checks["realized_event_mask"] = bool(np.array_equal(actual["event_mask"], canonical["event_mask"]))
        assert all(exact_checks.values())
        assert np.array_equal(planned["event_mask"], actual["event_mask"])
        assert abs(float(actual["payment_usd"]) - row.realized_payment_usd) < 1e-10
        assert abs(float(actual["frozen_quantity_mwh"]) - row.service_commitment_mwh) < 1e-10
        sources[str(planned_path.relative_to(ROOT))] = sha(planned_path)
        sources[str(actual_path.relative_to(ROOT))] = sha(actual_path)
        mappings.append(dict(suite=row.suite, cell=row.cell, quotation_key=key,
                             source_trajectory_sha256=sha(planned_path),
                             actual_trajectory_sha256=sha(actual_path), **exact_checks))
        planned_values = values["planned"][values["planned"].quotation_key.eq(key)]
        actual_values = values["realized"][values["realized"].quotation_key.eq(key)]
        assert len(planned_values) == 35 and len(actual_values) == 7
        assert planned_values.all_slots_certified.all() and actual_values.all_slots_certified.all()
        assert set(actual_values.outage) == {-1, 1, 2, 4, 5, 7, 8}
        quantity = float(row.service_commitment_mwh)
        resource, payment = float(row.resource_cost_usd), float(row.realized_payment_usd)
        planned_margin = float(planned_values.native_ac_saving_usd.min() - resource - 10.0 * quantity)
        planned_ok = bool(row.planned_risk_pass and row.planned_physical_pass and row.planned_closed_payable_pass
                          and row.planned_accuracy_pass and row.planned_minimum_operator_net_usd >= -1e-8
                          and planned_margin > 1e-8)
        assert planned_ok == bool(row.planned_ac_complete_admission)
        other_actual = bool(row.realized_resources_pass and row.realized_verification_pass
                            and row.realized_delivery_pass and row.realized_operator_net_usd >= -1e-8)
        all_topology_ok = True
        for cost in actual_values.itertuples():
            margin = float(cost.native_ac_saving_usd - resource - payment)
            admitted = planned_ok and other_actual and margin > 1e-8
            all_topology_ok &= admitted
            long_rows.append(dict(suite=row.suite, cell=row.cell, method=row.method, offer=row.offer,
                experiment_arm=row.experiment_arm, quantity_mwh=quantity, outage=int(cost.outage),
                horizon_slots=int(cost.horizon_slots), all_slots_certified=True,
                native_ac_full_saving_usd=float(cost.native_ac_saving_usd),
                native_ac_event_saving_usd=float(cost.ac_event_saving_usd),
                native_ac_recovery_cost_usd=float(cost.ac_recovery_cost_usd),
                resource_cost_usd=resource, payment_usd=payment,
                net_after_resource_and_payment_usd=margin,
                planned_all_scenarios_topologies_admitted=planned_ok,
                realized_other_contract_checks_pass=other_actual,
                strict_contract_at_fixed_topology=admitted))
        assert all_topology_ok == bool(row.strict_native_ac_admitted)
        worst = actual_values.loc[actual_values.native_ac_saving_usd.idxmin()]
        minimum_margin = float(worst.native_ac_saving_usd - resource - payment)
        assert abs(minimum_margin - row.realized_ac_minimum_margin_usd) < 1e-10
        offer_rows.append(dict(suite=row.suite, cell=row.cell, method=row.method, offer=row.offer,
            experiment_arm=row.experiment_arm, quantity_mwh=quantity, payment_usd=payment,
            resource_cost_usd=resource, worst_fixed_outage=int(worst.outage),
            native_ac_full_saving_usd=float(worst.native_ac_saving_usd),
            native_ac_event_saving_usd=float(worst.ac_event_saving_usd),
            native_ac_recovery_cost_usd=float(worst.ac_recovery_cost_usd),
            native_ac_minimum_margin_usd=minimum_margin,
            planned_minimum_native_ac_margin_usd=planned_margin,
            strict_all_topologies_admitted=all_topology_ok,
            actual_physical_response_mwh=float(row.realized_response_mwh),
            uncapped_executed_cohort_f1=float(row.realized_f1)))
    bridge = pd.DataFrame(mappings)
    long = pd.DataFrame(long_rows)
    offers = pd.DataFrame(offer_rows)
    assert len(long) == 48 * 7 and int(offers.strict_all_topologies_admitted.sum()) == 24
    bridge.to_csv(OUT / "byte_identity_bridge.csv", index=False)
    long.to_csv(OUT / "all_offer_fixed_topology_values.csv", index=False)
    offers.to_csv(OUT / "all_offer_worst_topology_values.csv", index=False)
    paper = offers[(offers.suite == "closing_queue14") & (offers.method == "joint_spatial_risk") &
                   offers.offer.isin(["fixed_10pct_reference", "economic_capacity_50pct"])].copy()
    paper = paper.set_index("offer").loc[["fixed_10pct_reference", "economic_capacity_50pct"]].reset_index()
    assert len(paper) == 2 and paper.strict_all_topologies_admitted.all()
    reference_quantity = float(paper.iloc[0].quantity_mwh)
    paper["quantity_gain_percent_vs_fixed"] = 100.0 * (paper.quantity_mwh / reference_quantity - 1.0)
    assert paper.worst_fixed_outage.nunique() == 1
    paper.to_csv(OUT / "paper_queue14_fixed_and_half.csv", index=False)
    write_slot_series(paper, entries["realized"], sources)
    output_names = ["byte_identity_bridge.csv", "all_offer_fixed_topology_values.csv",
                    "all_offer_worst_topology_values.csv", "paper_queue14_fixed_and_half.csv",
                    "paper_queue14_worst_topology_slots.csv"]
    report = dict(verified_at_utc=datetime.now(timezone.utc).isoformat(),
        scope="Independent all-offer identity and fixed-topology economic audit; source workload/risk/settlement checks retain their frozen meanings.",
        realized_identity="Both site-load profiles, both native active-generator plans and event masks match the canonical certified inputs exactly for every offer.",
        planning_identity="Both planning load profiles, reference Pg and event mask match canonical inputs. The same frozen native dispatch rule is applied to identical event loads.",
        all_offer_cells=len(offers), fixed_topology_rows=len(long),
        source_decisions_or_quantities_changed=False, strict_admitted=int(offers.strict_all_topologies_admitted.sum()),
        original_forty_admitted=int(offers.loc[offers.experiment_arm.eq("original_forty"), "strict_all_topologies_admitted"].sum()),
        additional_eight_admitted=int(offers.loc[offers.experiment_arm.eq("additional_planning_ac_eight"), "strict_all_topologies_admitted"].sum()),
        manuscript_example=paper.to_dict("records"), source_sha256=sources,
        output_sha256={name: sha(OUT / name) for name in output_names})
    (OUT / "independent_offer_bridge.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"offers": len(offers), "fixed_topologies": len(long),
                      "strict_admitted": report["strict_admitted"], "paper_rows": report["manuscript_example"]}, indent=2))


def write_slot_series(paper: pd.DataFrame, entries: dict, sources: dict) -> None:
    key = "closing_queue14__joint_spatial_risk"
    outage = int(paper.iloc[0].worst_fixed_outage)
    out = HERE / "realized/results"
    for name in ("ac_cell_results.csv", "frozen_electrical_inputs.npz", "ac_witnesses.npz"):
        sources[str((out / name).relative_to(ROOT))] = sha(out / name)
    domain = pd.read_csv(out / "ac_cell_results.csv")
    selected = domain[(domain.quotation_key == key) & (domain.outage == outage)]
    inputs = np.load(out / "frozen_electrical_inputs.npz")
    witness = np.load(out / "ac_witnesses.npz")
    source = np.load(ROOT / entries[key]["path"])
    roles = {role: selected[selected.role == role].sort_values("slot").reset_index(drop=True)
             for role in ("no_event", "event")}
    slots = []
    for slot in range(108):
        record = dict(slot=slot, hours_after_gate=slot * 0.25, interval="event" if source["event_mask"][slot] else "recovery",
                      fixed_outage=outage)
        for role, prefix, profile_name in [("no_event", "baseline", "baseline_scenarios_mw"),
                                           ("event", "event", "returned_profiles_mw")]:
            digest = roles[role].iloc[slot].ac_case_sha256
            gen = witness[digest + "_gen"][:, 1]
            cost = inputs[digest + "_gencost"]
            hourly_cost = float(np.sum(cost[:, 4] * gen**2 + cost[:, 5] * gen + cost[:, 6]))
            profile = source[profile_name][0, :, slot]
            record.update({f"{prefix}_task_load_mw": float(profile.sum()),
                           f"{prefix}_system_load_mw": float(inputs[digest + "_bus"][:, 2].sum()),
                           f"{prefix}_native_ac_cost_usd_per_hour": hourly_cost,
                           f"{prefix}_ac_case_sha256": digest})
            for site, power in enumerate(profile):
                record[f"{prefix}_site{site}_task_mw"] = float(power)
        record["native_ac_cost_saving_usd_per_slot"] = 0.25 * (
            record["baseline_native_ac_cost_usd_per_hour"] - record["event_native_ac_cost_usd_per_hour"])
        slots.append(record)
    frame = pd.DataFrame(slots)
    frame["cumulative_native_ac_saving_usd"] = frame.native_ac_cost_saving_usd_per_slot.cumsum()
    assert abs(frame.native_ac_cost_saving_usd_per_slot.sum() - paper.iloc[0].native_ac_full_saving_usd) < 1e-10
    assert abs(frame.loc[frame.interval.eq("event"), "native_ac_cost_saving_usd_per_slot"].sum() -
               paper.iloc[0].native_ac_event_saving_usd) < 1e-10
    frame.to_csv(OUT / "paper_queue14_worst_topology_slots.csv", index=False)


if __name__ == "__main__":
    main()
