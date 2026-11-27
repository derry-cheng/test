"""Physical-unit regressions and rejection of pre-correction workload caches."""
from pathlib import Path

import numpy as np
import pandas as pd

from aicdr.data import (
    WORKLOAD_SCHEMA_VERSION, _declared_runtime_slots,
    _predict_submission_fractions, load_workload,
)


def test_slurm_time_limits_are_minutes_and_unlimited_is_separate() -> None:
    values = np.asarray([240, 720, 1, 16, 4294967294, 4294967295])
    slots, unlimited = _declared_runtime_slots(values, 900, 128)
    np.testing.assert_array_equal(slots, [16, 48, 1, 2, 128, 128])
    np.testing.assert_array_equal(unlimited, [False, False, False, False, True, True])


def test_workload_loader_rejects_legacy_archive_by_default(tmp_path: Path) -> None:
    path = tmp_path / "historical.npz"
    np.savez(path, arrivals_mwh=np.ones((2, 1, 1)))
    with np.testing.assert_raises_regex(ValueError, "legacy or incompatible Slurm"):
        load_workload(path)
    np.testing.assert_array_equal(
        load_workload(path, allow_legacy=True)["arrivals_mwh"], np.ones((2, 1, 1))
    )


def test_workload_loader_requires_matching_schema_and_minute_unit(tmp_path: Path) -> None:
    path = tmp_path / "current.npz"
    np.savez(path, preprocessing_schema_version=np.asarray(WORKLOAD_SCHEMA_VERSION),
             slurm_timelimit_unit=np.asarray("minutes"), arrivals_mwh=np.ones((1, 1, 1)))
    assert load_workload(path)["arrivals_mwh"].shape == (1, 1, 1)
    np.savez(path, preprocessing_schema_version=np.asarray(WORKLOAD_SCHEMA_VERSION),
             slurm_timelimit_unit=np.asarray("seconds"), arrivals_mwh=np.ones((1, 1, 1)))
    with np.testing.assert_raises_regex(ValueError, "legacy or incompatible Slurm"):
        load_workload(path)


def test_legacy_fraction_coefficients_cannot_use_corrected_runtime_features() -> None:
    with np.testing.assert_raises_regex(ValueError, "legacy or incompatible Slurm"):
        _predict_submission_fractions(pd.DataFrame(), {"model_type": "historical"})
