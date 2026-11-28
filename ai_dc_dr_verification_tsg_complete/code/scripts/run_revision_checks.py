#!/usr/bin/env python3
"""Run current regression tests and the saved-evidence audit in one thread.

This command never launches experiment reconstruction. It uses this Python
interpreter and resolves the project independently of the caller's cwd.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def _source_hashes(root: Path) -> dict[str, str]:
    # Load through the same explicitly configured source root as pytest.
    sys.path.insert(0, str(root / "code/src"))
    from aicdr.nov29_release import test_source_hashes
    return test_source_hashes(root)


def run_current_tests(root: Path, environment: dict[str, str]) -> int:
    """Persist actual output and the exact source bytes tested in this run."""
    output = root / "reports/reproducibility"
    output.mkdir(parents=True, exist_ok=True)
    log_path = output / "nov29_pytest.log"
    command = [sys.executable, "-m", "pytest", "-q", "tests", "code/tests"]
    before = _source_hashes(root)
    started = datetime.now(timezone.utc).isoformat()
    with log_path.open("w") as log:
        process = subprocess.Popen(command, cwd=root, env=environment,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, bufsize=1)
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        returncode = process.wait()
    after = _source_hashes(root)
    manifest = dict(command=command, cwd=str(root), started_at_utc=started,
                    completed_at_utc=datetime.now(timezone.utc).isoformat(),
                    returncode=returncode, log_sha256=hashlib.sha256(log_path.read_bytes()).hexdigest(),
                    source_sha256=before, source_unchanged_during_tests=before == after,
                    source_changes=sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)),
                    test_roots=["tests", "code/tests"], numerical_threads=1)
    (output / "nov29_pytest_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if before != after and returncode == 0:
        print("Source changed during pytest; rerun against the final source bytes.", flush=True)
        return 1
    return returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tests-only", action="store_true", help="run tests without the release audit")
    mode.add_argument("--audit-only", action="store_true", help="audit saved evidence without running tests")
    args = parser.parse_args()
    project_root = args.root.resolve()
    if not (project_root / "code/src/aicdr").is_dir():
        parser.error("--root must identify the project containing code/src/aicdr")
    environment = os.environ.copy()
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                 "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS",
                 "HIGHS_NUM_THREADS"):
        environment[name] = "1"
    environment["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    locations = [str(project_root / "code/src"), str(project_root / "vendor")]
    if environment.get("PYTHONPATH"):
        locations.append(environment["PYTHONPATH"])
    environment["PYTHONPATH"] = os.pathsep.join(locations)
    if hasattr(os, "sched_getaffinity") and hasattr(os, "sched_setaffinity"):
        allowed = sorted(os.sched_getaffinity(0))
        if allowed:
            os.sched_setaffinity(0, {allowed[0]})
    try:
        print("Verifying and restoring losslessly packaged generated results.", flush=True)
        subprocess.run([sys.executable, "code/scripts/restore_compact_artifacts.py", "--root", str(project_root)],
                       cwd=project_root, env=environment, check=True)
        if not args.audit_only:
            print("Running current regression tests with one numerical thread.", flush=True)
            code = run_current_tests(project_root, environment)
            if code:
                return code
        if not args.tests_only:
            print("Auditing current saved evidence and documentation.", flush=True)
            subprocess.run([sys.executable, "-m", "aicdr.nov29_release", "--root", str(project_root), "--strict"],
                           cwd=project_root, env=environment, check=True)
    except subprocess.CalledProcessError as error:
        return int(error.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
