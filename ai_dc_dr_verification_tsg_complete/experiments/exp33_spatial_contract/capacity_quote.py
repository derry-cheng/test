"""Certify the requested eight max-min quote domains before any oracle search.

In the frozen normalized suites the baseline accuracy predicate is independent
of the offered quantity and the integer task schedule. Its violation proves
that the full quote domain is empty, even at zero quantity. Removing this gate
would change the contract, so no positive quote is manufactured by doing so.
"""
from run import HERE, pd, sha, dump


def main():
    records = []
    bounds = pd.read_csv(HERE / "results/service_capacity_upper_bound.csv")
    sources = {}
    for suite in ["normalized32_joint", "normalized64_joint"]:
        path = HERE / "results" / suite / "planning_results.csv"
        table = pd.read_csv(path)
        sources[suite] = sha(path)
        upper = float(bounds[bounds.suite == suite].service_upper_bound_mwh.min())
        for _, row in table.iterrows():
            excess = float(row.planned_baseline_mean_mse_mw2 - row.accuracy_budget_mw2)
            if excess <= 1e-10:
                raise RuntimeError("the constant accuracy certificate no longer applies; an exact feasibility-oracle quote search is required")
            records.append(dict(suite=suite, day=row.day, regime=row.regime, method=row.method,
                jobs=row.cohort_jobs, original_request_mwh=row.service_commitment_mwh,
                global_physical_service_upper_bound_mwh=upper,
                exact_baseline_mse_mw2=row.planned_baseline_mean_mse_mw2,
                unchanged_accuracy_budget_mw2=row.accuracy_budget_mw2,
                fixed_accuracy_constraint_excess_mw2=excess,
                quote_domain_empty=True, positive_quote_admissible=False,
                maximum_admissible_quote_mwh=None, optimization_gap=None,
                certificate="fixed baseline MSE exceeds the unchanged contract budget for every task schedule and every offered quantity",
                feasibility_oracle_calls=0, source_planning_sha256=sha(path)))
    folder = HERE / "results/capacity_quote"
    folder.mkdir(exist_ok=True)
    pd.DataFrame(records).to_csv(folder / "quote_domain_certificates.csv", index=False)
    dump(folder / "metadata.json", dict(cells=len(records), oracle_search_required=False,
        mathematical_reason="The frozen accuracy condition A(bhat)<=Bacc contains neither z nor Q. Here A(bhat)>Bacc in all eight cells, so the feasible set is empty and a max-min objective has no feasible optimizer. A zero commercial offer is not reported as a zero optimal physical capacity.",
        original_request_and_accuracy_budgets_unchanged=True, physical_capacity_bound_reported_separately=True,
        heldout_labels_used=False, input_hashes=sources,
        output_sha256=sha(folder / "quote_domain_certificates.csv")))


if __name__ == "__main__":
    main()
