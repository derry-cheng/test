"""Expose uncapped, frozen-reference-intersection and procured-cap ledgers."""
from __future__ import annotations

from run import HERE, DT, np, pd, sha, dump
from run_variant import SUITES
from settlement_admission import capped_credit


def main():
    cells, phases, scenario_phases = [], [], []
    sources = {}
    for suite in ["final", "scale"] + SUITES:
        folder = HERE / "results" / suite
        path = folder / "strict_closed_contract_results.csv"
        if not path.exists():
            path = folder / "closed_contract_results.csv"
        table = pd.read_csv(path)
        sources[str(path.relative_to(HERE))] = sha(path)
        table["evidence_suite"] = suite
        table["global_cell"] = suite + "/" + table.cell
        table["full_strict_realized_admitted"] = table.get("strict_capped_realized_closed_meter_admitted", table.capped_realized_closed_meter_admitted).eq(True)
        cells.append(table)
        scenario_source = folder / "scenario_network_audit.csv"
        scenario_values = pd.read_csv(scenario_source)
        for _, row in table.iterrows():
            standard = dict(evidence_suite=suite, global_cell=row.global_cell, cell=row.cell,
                            day=row.day, regime=row.regime, method=row.method, cohort_jobs=row.cohort_jobs,
                            procured_quantity_mwh=row.service_commitment_mwh,
                            original_uncapped_f1=row.get("realized_f1", np.nan),
                            original_uncapped_false_credit_mwh=row.get("realized_false_credit_mwh", np.nan))
            trajectory = folder / "trajectories" / f"{row.cell}.npz"
            if not trajectory.exists():
                for stage in ["uncapped", "frozen_intersection", "procured_cap"]:
                    phases.append(dict(**standard, settlement_stage=stage, evaluated=False,
                                       reason="no feasible integer trajectory"))
                continue
            data = np.load(trajectory)
            pref = data["baseline_scenarios_mw"].mean(axis=0)
            estimate, event = data["estimated_baseline_mw"], data["event_mask"]
            for s, (truth, meter) in enumerate(zip(data["baseline_scenarios_mw"], data["returned_profiles_mw"])):
                original = scenario_values[(scenario_values.cell == row.cell) & (scenario_values.scenario == s)].iloc[0]
                award = capped_credit(estimate, pref, meter, event, row.service_commitment_mwh, truth)
                closed = capped_credit(estimate, pref, meter, event, award["closed_credit_mwh"], truth)
                quantities = [original.claimed_credit_mwh, award["closed_credit_mwh"], award["paid_quantity_mwh"]]
                losses = [original.false_credit_mwh, closed["paid_false_credit_mwh"], award["paid_false_credit_mwh"]]
                for stage, quantity, loss in zip(["uncapped", "frozen_intersection", "procured_cap"], quantities, losses):
                    payment = 10. * quantity
                    margin = original.n1_full_horizon_saving_usd - original.operator_cost_usd - payment
                    operator = original.operator_net_usd - original.payment_usd + payment
                    scenario_phases.append(dict(**standard, scenario=s, settlement_stage=stage,
                        paid_quantity_mwh=quantity, paid_false_credit_mwh=loss, payment_usd=payment,
                        full_recovery_generation_saving_usd=original.n1_full_horizon_saving_usd,
                        non_electric_resource_cost_usd=original.operator_cost_usd,
                        conservative_contract_margin_usd=margin, operator_net_usd=operator,
                        economic_gate=bool(original.n1_feasible and margin > 1e-8 and operator >= -1e-8),
                        quantity_gate=bool(quantity >= row.service_commitment_mwh - 1e-7)))
            actual_path = folder / "trajectories" / f"{row.cell}_realized.npz"
            if not actual_path.exists():
                for stage in ["uncapped", "frozen_intersection", "procured_cap"]:
                    phases.append(dict(**standard, settlement_stage=stage, evaluated=False,
                                       reason="incomplete held-out measurement coverage"))
                continue
            actual = np.load(actual_path)
            pref_actual = np.pad(pref, ((0, 0), (0, actual["returned_meter_mw"].shape[-1] - pref.shape[-1])))
            award = capped_credit(actual["estimated_baseline_mw"], pref_actual, actual["returned_meter_mw"], actual["event_mask"], row.service_commitment_mwh, actual["true_reference_mw"])
            closed = capped_credit(actual["estimated_baseline_mw"], pref_actual, actual["returned_meter_mw"], actual["event_mask"], award["closed_credit_mwh"], actual["true_reference_mw"])
            quantities = [row.realized_claimed_credit_mwh, award["closed_credit_mwh"], award["paid_quantity_mwh"]]
            losses = [row.realized_false_credit_mwh, closed["paid_false_credit_mwh"], award["paid_false_credit_mwh"]]
            for stage, quantity, loss in zip(["uncapped", "frozen_intersection", "procured_cap"], quantities, losses):
                payment = 10. * quantity
                margin = row.realized_n1_full_horizon_saving_usd - row.realized_operator_cost_usd - payment
                operator = row.realized_operator_net_usd - row.realized_payment_usd + payment
                phases.append(dict(**standard, settlement_stage=stage, evaluated=True,
                    paid_quantity_mwh=quantity, paid_false_credit_mwh=loss, payment_usd=payment,
                    full_recovery_generation_saving_usd=row.realized_n1_full_horizon_saving_usd,
                    non_electric_resource_cost_usd=row.realized_operator_cost_usd,
                    conservative_contract_margin_usd=margin, operator_net_usd=operator,
                    economic_gate=bool(row.realized_n1_feasible and margin > 1e-8 and operator >= -1e-8),
                    quantity_gate=bool(quantity >= row.service_commitment_mwh - 1e-7)))
    all_cells = pd.concat(cells, ignore_index=True)
    all_cells.to_csv(HERE / "results/all_contract_cells.csv", index=False)
    pd.DataFrame(phases).to_csv(HERE / "results/settlement_three_stage_cells.csv", index=False)
    pd.DataFrame(scenario_phases).to_csv(HERE / "results/settlement_three_stage_scenarios.csv", index=False)
    aggregate = all_cells.groupby(["evidence_suite", "method", "regime"], dropna=False).agg(
        cells=("cell", "size"), feasible=("success", lambda s:s.eq(True).sum()),
        complete_labels=("realized_label_coverage", lambda s:s.eq(1).sum()),
        scenario_admitted=("capped_final_scenario_contract_admitted", lambda s:s.eq(True).sum()),
        realized_admitted=("full_strict_realized_admitted", "sum"),
        original_f1=("realized_f1", "mean"),
        original_false_credit_mwh=("realized_false_credit_mwh", "mean"),
        gross_full_cycle_saving_usd=("realized_n1_full_horizon_saving_usd", "mean"),
        capped_net_value_usd=("capped_realized_conservative_contract_margin_usd", "mean"))
    aggregate.to_csv(HERE / "results/method_summary.csv")
    dump(HERE / "results/evidence_manifest.json", dict(cells=len(all_cells), settlement_cell_rows=len(phases),
         settlement_scenario_rows=len(scenario_phases), input_hashes=sources,
         all_cells_sha256=sha(HERE / "results/all_contract_cells.csv"),
         complete_realized_labels=int(all_cells.realized_label_coverage.eq(1).sum()),
         strict_realized_admissions=int(all_cells.full_strict_realized_admitted.sum()),
         scope="union of distinct retrospective protocols; paired comparisons must remain within the same suite/cohort/regime/request"))


if __name__ == "__main__":
    main()
