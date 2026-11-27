"""Score all frozen variants, including suites with no feasible trajectories."""
from __future__ import annotations

import argparse
import json
from types import SimpleNamespace

from run import ROOT, HERE, pd, np, sha, dump, score
from run_variant import SUITES, strict_seconds_audit
from settlement_admission import audit


def run_all(labels, stage):
    for suite in SUITES:
        out = HERE / "results" / suite
        if stage == "score":
            plans = pd.read_csv(out / "planning_results.csv")
            paths = list((out / "trajectories").glob("*.npz"))
            if not paths:
                # An empty feasible set is an observed result with the full
                # predeclared denominator, not a missing output file.
                plans["realized_label_coverage"] = np.nan
                plans["scoring_status"] = "no feasible integer trajectory; held-out metrics undefined"
                plans.to_csv(out / "scored_results.csv", index=False)
                pd.DataFrame(columns=["cell", "scenario"]).to_csv(out / "scenario_network_audit.csv", index=False)
                dump(out / "scoring_manifest.json", dict(cells=len(plans), feasible_trajectories=0,
                     source_decisions_sha256=sha(out / "decisions_frozen.json"),
                     scored_results_sha256=sha(out / "scored_results.csv"),
                     scored_utc=pd.Timestamp.utcnow().isoformat()))
            else:
                score(SimpleNamespace(output=str(out), labels=labels))
            print(json.dumps(dict(stage="variant_scoring_complete", suite=suite, cells=len(plans))), flush=True)
        else:
            audit(out, labels)
            strict_seconds_audit(suite, labels)
            print(json.dumps(dict(stage="variant_strict_audit_complete", suite=suite)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["score", "audit"], required=True)
    parser.add_argument("--labels", default=str(ROOT / "experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv"))
    args = parser.parse_args()
    run_all(args.labels, args.stage)
