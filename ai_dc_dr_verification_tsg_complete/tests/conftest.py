"""Test-path setup for the source checkout."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "code/src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


@pytest.fixture(autouse=True)
def isolate_scipy_highs_scheduler():
    """Independent solver tests must not inherit another test's thread pool.

    HiGHS keeps a process-global scheduler. An unrelated prior SciPy call can
    establish a different thread count, causing a later explicit single-thread
    solve to return Not Set before optimization. The runtime recovery regression
    still deliberately changes the scheduler *within* its own test.
    """
    try:
        from scipy.optimize._highspy._core import _Highs
    except ImportError:
        # Earlier supported SciPy releases do not expose this global reset API.
        yield
        return
    _Highs.resetGlobalScheduler(True)
    try:
        yield
    finally:
        _Highs.resetGlobalScheduler(True)
