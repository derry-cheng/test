#!/usr/bin/env python3
"""Capture the completed retrospective native-cost evidence without refreezing it."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def entry(path):
    return dict(path=str(path.relative_to(ROOT)), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)


def main():
    target = HERE / "retrospective_finalization.json"
    if target.exists():
        raise FileExistsError("Completed evidence already has a finalization capture")
    code = set(HERE.rglob("*.py")) | {ROOT / "code/src/aicdr/nov29_value_contract.py",
        ROOT / "tests/test_nov29_value_contract.py", ROOT / "code/scripts/package_exp40_artifacts.py"}
    inputs, outputs, protocols = set(), set(), {HERE / "protocol.json", HERE / "planning_ac_quotation/protocol.json",
                                              HERE / "planning_ac_quotation/exposure_scope.json"}
    for directory in ["results", "planning_ac_quotation", "scoring", "ac_native", "final_results"]:
        outputs.update(p for p in (HERE / directory).rglob("*") if p.is_file() and p.suffix in {".json", ".csv", ".npz"})
    for path in list(outputs):
        if path.suffix != ".json":
            continue
        document = json.loads(path.read_text())
        if not isinstance(document, dict):
            continue
        mapping = document.get("source_sha256", {})
        if not isinstance(mapping, dict):
            continue
        for name, expected in mapping.items():
            source = ROOT / name
            if not source.is_file():
                raise FileNotFoundError(source)
            if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Source hash changed: {name}")
            if source.suffix == ".py":
                code.add(source)
            elif source not in outputs and source not in protocols:
                inputs.add(source)
    for kind in ["native_value", "ac", "scoring"]:
        code.add(ROOT / f"reports/reproducibility/audit_exp40_{kind}.py")
    for kind in ["planning", "planned_ac", "realized_ac", "scoring"]:
        outputs.add(ROOT / f"reports/reproducibility/nov29_exp40_independent_{kind}.json")
    outputs.add(ROOT / "reports/review/nov29_exp40_independent_review.md")
    outputs.add(ROOT / "reports/reproducibility/nov29_exp40_storage_roundtrip.json")
    inputs.add(ROOT / "artifacts/compact_results.json")
    storage = json.loads((ROOT / "artifacts/compact_results.json").read_text())
    # Every newly introduced package is an additional transport copy; the
    # scientific records above continue to bind their original file bytes.
    for path in (ROOT / "artifacts/nov29").glob("exp40*"):
        if path.is_file():
            outputs.add(path)
    document = dict(finalized_at_utc=datetime.now(timezone.utc).isoformat(),
        scope="Retrospective finalization after all native-cost planning, AC verification, fixed-rule quotations and actual scoring. Original forty actual outcomes were independently inspected before the eight additional quotations were finalized; their function used only planning inputs.",
        capture_after_execution=True, preregistration=False, original_frozen_files_unchanged=True,
        code_records=[entry(p) for p in sorted(code)], input_records=[entry(p) for p in sorted(inputs)],
        protocol_records=[entry(p) for p in sorted(protocols)], output_records=[entry(p) for p in sorted(outputs)],
        final_counts=json.loads((HERE / "final_results/summary.json").read_text()) | {"source_sha256": "See source records above", "output_sha256": "See output records above"})
    target.write_text(json.dumps(document, indent=2, allow_nan=False)+"\n")
    print(json.dumps({name: len(document[name]) for name in ["code_records", "input_records", "protocol_records", "output_records"]}))


if __name__ == "__main__":
    main()
