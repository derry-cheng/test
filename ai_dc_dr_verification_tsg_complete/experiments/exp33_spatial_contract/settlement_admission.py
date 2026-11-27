"""Complete the scalar ledger and audit an explicit procurement-quantity cap."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from run import ROOT, HERE, DT, np, pd, sha, dump


def capped_credit(estimate, reference, meter, event, quantity, truth=None):
    """The award uses only frozen profiles, the meter, and purchased quantity."""
    qhat = np.maximum(np.asarray(estimate)[:, event] - np.asarray(meter)[:, event], 0.)
    qref = np.maximum(np.asarray(reference)[:, event] - np.asarray(meter)[:, event], 0.)
    closed = np.minimum(qhat, qref)
    total = float(closed.sum() * DT)
    factor = min(1., quantity / total) if total > 0 else 0.
    allocated = closed * factor
    paid = float(allocated.sum() * DT)
    out = dict(closed_credit_mwh=total, paid_quantity_mwh=paid, credit_scaling_factor=factor,
               purchased_quantity_certified=bool(quantity > 0 and paid >= quantity - 1e-7))
    if truth is not None:
        true_credit = np.maximum(np.asarray(truth)[:, event] - np.asarray(meter)[:, event], 0.)
        out["paid_false_credit_mwh"] = float(np.maximum(allocated - true_credit, 0.).sum() * DT)
        out["paid_verified_quantity_mwh"] = float(np.minimum(allocated, true_credit).sum() * DT)
    return out


def accounts(physical, award, price):
    payment = price * award["paid_quantity_mwh"]
    saving, resource = physical["n1_full_horizon_saving_usd"], physical["operator_cost_usd"]
    margin = saving - resource - payment
    operator = physical["operator_net_usd"] - physical["payment_usd"] + payment
    return dict(payment_usd=payment, conservative_contract_margin_usd=margin,
                social_surplus_usd=saving - resource, payer_net_usd=saving - payment,
                operator_net_usd=operator,
                positive_economic_admission=bool(physical["n1_feasible"] and np.isfinite(margin)
                                                 and margin > 1e-8 and operator >= -1e-8))


def audit(outdir, labels_path):
    outdir = Path(outdir)
    plans = pd.read_csv(outdir / "planning_results.csv")
    scored = pd.read_csv(outdir / "scored_results.csv")
    scenario_scores = pd.read_csv(outdir / "scenario_network_audit.csv")
    cfg = json.loads((outdir / "protocol_freeze.json").read_text())["protocol"]
    protocol = json.loads((HERE / "settlement_protocol.json").read_text())
    labels = pd.read_csv(labels_path).set_index("id_job", verify_integrity=True)
    freeze = dict(protocol=protocol, frozen_utc=pd.Timestamp.utcnow().isoformat(),
                  amendment_known_uncapped_results=True,
                  sources={str(Path(p).resolve().relative_to(ROOT)): sha(p) for p in
                     [HERE / "settlement_protocol.json", HERE / "settlement_admission.py", outdir / "decisions_frozen.json",
                      outdir / "planning_results.csv", outdir / "scored_results.csv", outdir / "scenario_network_audit.csv", labels_path]})
    freeze_path = outdir / "settlement_protocol_freeze.json"
    if freeze_path.exists():
        raise FileExistsError("the settlement audit is already frozen")
    dump(freeze_path, freeze)
    complete = scored.set_index("cell").combine_first(plans.set_index("cell")).loc[plans.cell].reset_index()
    complete["original_incremental_score_row_present"] = complete.cell.isin(scored.cell)
    records, scenario_records = [], []
    for _, source in complete.iterrows():
        row = source.to_dict()
        row["planned_workload_risk_admitted"] = bool(row.get("planned_contract_admitted") == True)
        row["final_scenario_contract_admitted"] = bool(row["planned_workload_risk_admitted"]
            and row.get("planned_n1_all_scenarios_feasible") == True and row.get("planned_n1_all_positive_value") == True)
        row["capped_final_scenario_contract_admitted"] = False
        row["realized_closed_meter_admitted"] = False
        row["capped_realized_closed_meter_admitted"] = False
        row["realized_economic_response_pass"] = False
        row["capped_realized_economic_response_pass"] = False
        path = outdir / "trajectories" / f"{row['cell']}.npz"
        if not path.exists():
            records.append(row)
            continue
        data = np.load(path)
        pref = data["baseline_scenarios_mw"].mean(axis=0)
        estimate, event = data["estimated_baseline_mw"], data["event_mask"]
        quantity = row["service_commitment_mwh"]
        scenario_rows = scenario_scores[scenario_scores.cell == row["cell"]].set_index("scenario")
        economic_flags, certified_flags, paid_values, paid_losses = [], [], [], []
        for s, (truth, meter) in enumerate(zip(data["baseline_scenarios_mw"], data["returned_profiles_mw"])):
            award = capped_credit(estimate, pref, meter, event, quantity, truth)
            economics = accounts(scenario_rows.loc[s].to_dict(), award, protocol["price_per_mwh_usd"])
            scenario_records.append(dict(cell=row["cell"], scenario=s, **award, **economics))
            economic_flags.append(economics["positive_economic_admission"])
            certified_flags.append(award["purchased_quantity_certified"])
            paid_values.append(economics["conservative_contract_margin_usd"])
            paid_losses.append(award["paid_false_credit_mwh"])
        row.update(capped_planned_all_economic_positive=all(economic_flags),
                   capped_planned_all_quantities_certified=all(certified_flags),
                   capped_planned_min_conservative_margin_usd=float(np.min(paid_values)),
                   capped_planned_mean_paid_false_credit_mwh=float(np.mean(paid_losses)),
                   capped_final_scenario_contract_admitted=bool(row["planned_workload_risk_admitted"] and all(economic_flags) and all(certified_flags)))
        realized_path = outdir / "trajectories" / f"{row['cell']}_realized.npz"
        if realized_path.exists():
            actual = np.load(realized_path)
            nslots = actual["returned_meter_mw"].shape[-1]
            actual_ref = np.pad(pref, ((0, 0), (0, nslots - pref.shape[-1])))
            award = capped_credit(actual["estimated_baseline_mw"], actual_ref, actual["returned_meter_mw"],
                                  actual["event_mask"], quantity, actual["true_reference_mw"])
            physical = {k: row["realized_" + k] for k in ["n1_full_horizon_saving_usd", "operator_cost_usd", "operator_net_usd", "payment_usd", "n1_feasible"]}
            economics = accounts(physical, award, protocol["price_per_mwh_usd"])
            row.update({"capped_realized_" + k: v for k, v in {**award, **economics}.items()})
            observed = labels.reindex(data["job_ids"])
            actual_seconds = observed.actual_runtime_seconds.to_numpy()
            overrun = np.maximum(actual_seconds - data["reservation_runtime"] * 900, 0)
            deadline_excess = np.maximum(data["starts"] * 900 + actual_seconds - data["deadline"] * 900, 0)
            row.update(realized_maximum_declared_runtime_overrun_seconds=float(overrun.max()),
                       realized_total_declared_runtime_overrun_seconds=float(overrun.sum()),
                       realized_maximum_deadline_excess_seconds=float(deadline_excess.max()),
                       realized_true_seconds_completion_rate=float(np.mean(deadline_excess <= 1e-8)))
            resource_ok = bool(row.get("realized_completion_rate") == 1.
                and row.get("realized_runtime_declaration_violation_jobs") == 0
                and row.get("realized_gpu_capacity_violation", np.inf) <= 1e-6
                and row.get("realized_power_capacity_violation_mw", np.inf) <= 1e-6
                and row.get("realized_affine_network_violation_mw", np.inf) <= 1e-6)
            credit_ok = bool(row.get("realized_false_credit_within_tail_allowance") == True
                             and row.get("realized_accuracy_pass") == True)
            response_ok = bool(row.get("realized_response_pass") == True and row.get("realized_n1_feasible") == True)
            row["realized_economic_response_pass"] = bool(response_ok and row.get("realized_n1_positive_value_admitted") == True)
            row["capped_realized_economic_response_pass"] = bool(response_ok and award["purchased_quantity_certified"] and economics["positive_economic_admission"])
            row["realized_closed_meter_admitted"] = bool(row["final_scenario_contract_admitted"] and resource_ok and credit_ok and row["realized_economic_response_pass"])
            row["capped_realized_closed_meter_admitted"] = bool(row["capped_final_scenario_contract_admitted"] and resource_ok and credit_ok and row["capped_realized_economic_response_pass"])
        records.append(row)
    result = pd.DataFrame(records)
    result.to_csv(outdir / "closed_contract_results.csv", index=False)
    pd.DataFrame(scenario_records).to_csv(outdir / "quantity_capped_scenario_audit.csv", index=False)
    summary = dict(cells=len(result), original_planning_cells=len(plans), original_incremental_score_rows=len(scored),
                   restored_terminal_infeasible_rows=int((~result.original_incremental_score_row_present).sum()),
                   solver_feasible=int(result.success.eq(True).sum()),
                   workload_risk_admitted=int(result.planned_workload_risk_admitted.sum()),
                   full_original_scenario_admitted=int(result.final_scenario_contract_admitted.sum()),
                   full_capped_scenario_admitted=int(result.capped_final_scenario_contract_admitted.sum()),
                   full_original_realized_admitted=int(result.realized_closed_meter_admitted.sum()),
                   full_capped_realized_admitted=int(result.capped_realized_closed_meter_admitted.sum()),
                   capped_realized_economic_response_pass=int(result.capped_realized_economic_response_pass.sum()),
                   complete_label_cells=int(result.realized_label_coverage.eq(1).sum()),
                   decisions_reoptimized=False, risk_or_accuracy_budgets_changed=False,
                   original_uncapped_metrics_preserved=True,
                   closed_results_sha256=sha(outdir / "closed_contract_results.csv"),
                   capped_scenario_audit_sha256=sha(outdir / "quantity_capped_scenario_audit.csv"))
    dump(outdir / "closed_contract_summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(HERE / "results/final"))
    parser.add_argument("--labels", default=str(ROOT / "experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv"))
    args = parser.parse_args()
    audit(args.output, args.labels)
