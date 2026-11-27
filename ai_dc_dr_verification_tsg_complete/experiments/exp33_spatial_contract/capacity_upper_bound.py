"""An independent physical upper bound on globally delivered event service."""
from __future__ import annotations

import json
from pathlib import Path

from run import HERE, ROOT, DT, pd, np, sha, dump, scenario_arrays


def main():
    source = ROOT / "experiments/exp34_independent_verification/results/online_v3/training_scenarios.json"
    scenarios = json.loads(source.read_text())
    records = []
    for suite in ["scale", "normalized32_core", "normalized32_joint", "normalized64_core", "normalized64_joint"]:
        folder = HERE / "results" / suite
        cfg = json.loads((folder / "protocol_freeze.json").read_text())["protocol"]
        jobs_all = pd.read_csv(folder / "all_cohort_jobs.csv")
        jobs_all = jobs_all[jobs_all.cohort_day == 88]
        groups = jobs_all.groupby("requested_jobs_per_origin") if suite == "scale" else [(cfg["jobs_per_origin_site"], jobs_all)]
        for size, jobs in groups:
            runtime, power = scenario_arrays(jobs, scenarios, cfg)
            reserve = jobs.runtime_upper_slots.to_numpy(int) if suite == "scale" else jobs.allocation_runtime_slots.to_numpy(int)
            latest_start = jobs.deadline_slot.to_numpy(int) - jobs.gate_slot.to_numpy(int) - reserve
            event_slots = cfg["event_duration_slots"]
            original_overlap = np.minimum(runtime, event_slots)
            minimum_overlap = np.minimum(runtime, np.maximum(event_slots - latest_start, 0)[None, :])
            upper = ((original_overlap - minimum_overlap) * power).sum(axis=1) * DT
            request = .1 * float((original_overlap * power).sum(axis=1).min() * DT)
            for scenario, bound in enumerate(upper):
                records.append(dict(suite=suite, jobs=len(jobs), jobs_per_origin=size, scenario=scenario,
                                    frozen_request_mwh=request, service_upper_bound_mwh=float(bound),
                                    necessarily_infeasible=bool(bound < request - 1e-8),
                                    source_jobs_sha256=sha(folder / "all_cohort_jobs.csv"),
                                    scenario_source_sha256=sha(source)))
    output = HERE / "results/service_capacity_upper_bound.csv"
    pd.DataFrame(records).to_csv(output, index=False)
    dump(HERE / "results/service_capacity_upper_bound.json", dict(
        expression="U_s = dt * sum_j P_sj * (min(R_sj,L) - min(R_sj,max(0,L-(deadline_j-reservation_j))))",
        proof="Every task starts no later than deadline minus its reserved runtime. For an event beginning at the gate, its event overlap decreases monotonically with its start time. The expression grants every task its latest start and ignores resource, transfer, network and credit restrictions. It is therefore an upper bound on globally delivered service in each scenario. Migration preserves the global event-energy sum.",
        consequence="Any scenario upper bound below the unchanged request proves the full contract infeasible independently of solver speed or grid population scaling.",
        heldout_labels_used=False, rows=len(records), csv_sha256=sha(output)))


if __name__ == "__main__":
    main()
