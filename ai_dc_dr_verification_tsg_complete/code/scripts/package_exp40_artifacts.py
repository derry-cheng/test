#!/usr/bin/env python3
"""Append frozen Exp40 archives without changing earlier storage entries."""
from __future__ import annotations

import json
from pathlib import Path

from package_nov29_artifacts import ROOT, gzip_file, sha, tar_bundle, upsert

CSV_PATHS = (
    "experiments/exp40_exact_value_contract/ac_native/planned/results/ac_cell_results.csv",
    "experiments/exp40_exact_value_contract/ac_native/planned/results/common_domain_manifest.csv",
    "experiments/exp40_exact_value_contract/ac_native/realized/results/ac_cell_results.csv",
    "experiments/exp40_exact_value_contract/ac_native/realized/results/common_domain_manifest.csv",
)


def main() -> None:
    for name in ("final_results/summary.json", "ac_native/all_offers/independent_offer_bridge.json"):
        if not (ROOT / "experiments/exp40_exact_value_contract" / name).exists():
            raise FileNotFoundError(f"Complete stable Exp40 evidence is required: {name}")
    path = ROOT / "artifacts/compact_results.json"
    manifest = json.loads(path.read_text())
    snapshot = ROOT / "artifacts/nov29/manifests/exp37_39.json"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    if not snapshot.exists():
        if any("exp40" in entry["path"] for entry in manifest["artifacts"]):
            raise ValueError("The previous storage manifest snapshot is missing")
        snapshot.write_bytes(path.read_bytes())
    previous = json.loads(snapshot.read_text())
    assert manifest["artifacts"][:len(previous["artifacts"])] == previous["artifacts"]
    assert manifest["bundles"][:len(previous["bundles"])] == previous["bundles"]
    original_archive_hashes = {entry["archive"]: sha(ROOT / entry["archive"])
                               for entry in previous["artifacts"] + previous["bundles"]}
    additions = [gzip_file(ROOT / name) for name in CSV_PATHS]
    bundle = tar_bundle("exp40_npz.tar.gz", "experiments/exp40_exact_value_contract")
    for entry in additions:
        upsert(manifest["artifacts"], entry, "path")
    upsert(manifest["bundles"], bundle, "archive")
    manifest["storage_history"] = [{"path": snapshot.relative_to(ROOT).as_posix(),
                                     "sha256": sha(snapshot),
                                     "scope": "Exact storage manifest before the frozen Exp40 extension"}]
    assert all(sha(ROOT / name) == value for name, value in original_archive_hashes.items())
    temporary = path.with_name(".compact_results.json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n")
    temporary.replace(path)
    print(json.dumps(dict(new_csv_files=len(additions), new_npz_members=len(bundle["members"]),
        new_original_bytes=sum(x["bytes"] for x in additions) + sum(x["bytes"] for x in bundle["members"]),
        new_archive_bytes=sum(x["archive_bytes"] for x in additions) + bundle["archive_bytes"],
        previous_archive_hashes_unchanged=True, total_gzip_files=len(manifest["artifacts"]),
        total_bundles=len(manifest["bundles"]), total_bundled_files=sum(len(x["members"]) for x in manifest["bundles"])), indent=2))


if __name__ == "__main__":
    main()
