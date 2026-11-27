#!/usr/bin/env python3
"""Run current regression tests and the saved-evidence audit in one thread.

This command never launches experiment reconstruction. It uses this Python
interpreter and resolves the project independently of the caller's cwd.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys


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
            subprocess.run([sys.executable, "-m", "pytest", "-q", "tests", "code/tests"],
                           cwd=project_root, env=environment, check=True)
        if not args.tests_only:
            print("Auditing current saved evidence and documentation.", flush=True)
            subprocess.run([sys.executable, "-m", "aicdr.revision_release", "--root", str(project_root), "--strict"],
                           cwd=project_root, env=environment, check=True)
    except subprocess.CalledProcessError as error:
        return int(error.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
