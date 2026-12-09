"""Compatibility entrypoint for the active reproducibility workflow."""
from pathlib import Path
import subprocess, sys
raise SystemExit(subprocess.call(["bash", str(Path(__file__).with_name("run_revision.sh")), *sys.argv[1:]]))
