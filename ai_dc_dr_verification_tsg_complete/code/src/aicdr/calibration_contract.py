"""Submission-only GPU calibration and independently authenticated contracts.

The public DCGM energy counter has a retention-window signature.  It is kept as
an audit field; it is never used as whole-job energy.  The replay energy is an
explicit reconstruction from the recorded average power and scheduler duration.
All regressors see the same submission metadata and historical training labels.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import OneHotEncoder, StandardScaler


SUBMISSION_COLUMNS = (
    "id_job", "id_user", "time_submit", "timelimit", "gres_req", "cpus_req",
    "mem_req", "partition", "constraints", "job_type",
)
NUMERIC_FEATURES = (
    "log_gpus", "log_limit_seconds", "unlimited", "log_cpus", "log_memory_mib",
    "submit_sin", "submit_cos", "week_sin", "week_cos",
)
CATEGORICAL_FEATURES = ("id_user", "partition", "constraints", "job_type")


@dataclass(frozen=True)
class CalibrationProtocol:
    origin_seconds: float = 21193772.0
    slot_seconds: int = 900
    train_days: int = 40
    calibration_inner_days: int = 28
    validation_days: int = 16
    horizon_days: int = 126
    # 300 W is the maximum listed V100 variant, not the former 1 kW/GPU.
    gpu_nameplate_watts: float = 300.0
    queue_allowance_slots: int = 24
    random_seed: int = 34017
    max_iter: int = 160
    learning_rate: float = 0.06
    max_leaf_nodes: int = 15
    min_samples_leaf: int = 40


def requested_gpu_count(value: Any) -> int:
    """Parse scheduler requests without looking at allocated GPUs or telemetry."""
    total = 0
    for part in str(value).split(","):
        match = re.fullmatch(r"gpu(?::[^:,]+)*:(\d+)", part.strip())
        if match:
            total += int(match.group(1))
    return total


def declared_runtime_seconds(values: np.ndarray | pd.Series) -> np.ndarray:
    """Slurm's integer time limit is in minutes; INFINITE/NO_VAL have no bound."""
    v = np.asarray(values, dtype=float)
    return np.where((v > 0) & (v < 4294967294), v * 60.0, np.nan)


def metadata_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Closed whitelist: passing outcome columns cannot change features."""
    missing = set(SUBMISSION_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing submission fields: {sorted(missing)}")
    gpu = frame["gres_req"].map(requested_gpu_count).to_numpy(dtype=float)
    limit = declared_runtime_seconds(frame["timelimit"])
    seconds = frame["time_submit"].to_numpy(dtype=float)
    # Slurm stores MEM_PER_CPU in the high bit. Retain the magnitude only.
    memory = frame["mem_req"].fillna(0).map(lambda x: int(x) & ((1 << 63) - 1))
    out = pd.DataFrame(index=frame.index)
    out["log_gpus"] = np.log1p(gpu)
    out["log_limit_seconds"] = np.log1p(np.nan_to_num(limit, nan=0.0))
    out["unlimited"] = (~np.isfinite(limit)).astype(float)
    out["log_cpus"] = np.log1p(frame["cpus_req"].fillna(0).clip(lower=0))
    out["log_memory_mib"] = np.log1p(memory.astype(float))
    for name, period in (("submit", 86400.0), ("week", 604800.0)):
        out[name + "_sin"] = np.sin(2 * np.pi * seconds / period)
        out[name + "_cos"] = np.cos(2 * np.pi * seconds / period)
    for name in CATEGORICAL_FEATURES:
        out[name] = frame[name].fillna("missing").astype(str)
    return out


def _encoder() -> ColumnTransformer:
    return ColumnTransformer([
        ("num", StandardScaler(), list(NUMERIC_FEATURES)),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False),
         list(CATEGORICAL_FEATURES)),
    ])


class SubmissionCalibrator:
    """Conditional mean duration and energy, with a physical power constraint.

    Separate conditional means avoid substituting E[P]E[T] for E[PT].  Projection
    onto E <= G Pmax T then makes the exported energy-duration-power triplet
    internally consistent. Hyperparameters are fixed in CalibrationProtocol.
    """

    def __init__(self, protocol: CalibrationProtocol, model: str = "physical"):
        self.protocol = protocol
        self.model = model
        self.transform = _encoder()

    def fit(self, metadata: pd.DataFrame, labels: pd.DataFrame) -> "SubmissionCalibrator":
        if list(metadata.id_job.astype(str)) != list(labels.id_job.astype(str)):
            raise ValueError("Calibration metadata and labels must share ordered job IDs")
        cutoff = self.protocol.origin_seconds + self.protocol.train_days * 86400
        if np.any(metadata.time_submit >= cutoff) or np.any(labels.time_end > cutoff):
            raise ValueError("Training labels extend beyond the frozen availability cutoff")
        x = self.transform.fit_transform(metadata_features(metadata))
        y = np.column_stack((labels.actual_runtime_seconds, labels.actual_energy_mwh))
        self.models = []
        self.scales = []
        for j in range(2):
            if self.model == "declaration_ridge":
                model = Ridge(alpha=20.0)
                model.fit(x, np.log(np.maximum(y[:, j], 1e-12)))
                # Train-only Duan correction targets an arithmetic conditional mean.
                scale = float(np.mean(y[:, j] / np.exp(model.predict(x))))
            elif self.model == "extra_trees":
                model = ExtraTreesRegressor(
                    n_estimators=96, max_depth=18, min_samples_leaf=5,
                    max_features=0.9, n_jobs=1, random_state=self.protocol.random_seed,
                )
                scale = float(np.mean(y[:, j]))
                model.fit(x, y[:, j] / scale)
            elif self.model == "physical":
                model = HistGradientBoostingRegressor(
                    loss="poisson", max_iter=self.protocol.max_iter,
                    learning_rate=self.protocol.learning_rate,
                    max_leaf_nodes=self.protocol.max_leaf_nodes,
                    min_samples_leaf=self.protocol.min_samples_leaf,
                    l2_regularization=10.0, early_stopping=False,
                    random_state=self.protocol.random_seed,
                )
                scale = float(np.mean(y[:, j]))
                model.fit(x, y[:, j] / scale)
            else:
                raise ValueError(f"Unknown model {self.model}")
            self.models.append(model)
            self.scales.append(scale)
        self.training_job_ids = tuple(metadata.id_job.astype(str))
        return self

    def predict(self, metadata: pd.DataFrame) -> pd.DataFrame:
        x = self.transform.transform(metadata_features(metadata))
        values = []
        for model, scale in zip(self.models, self.scales):
            raw = model.predict(x)
            values.append(np.exp(np.clip(raw, -50, 30)) * scale
                          if self.model == "declaration_ridge" else raw * scale)
        raw_runtime = np.maximum(values[0], 1.0)
        raw_energy = np.maximum(values[1], 0.0)
        runtime = raw_runtime.copy()
        legal_limit = declared_runtime_seconds(metadata.timelimit)
        runtime = np.minimum(runtime, np.where(np.isfinite(legal_limit), legal_limit, np.inf))
        gpu = metadata.gres_req.map(requested_gpu_count).to_numpy(dtype=float)
        upper_energy = gpu * self.protocol.gpu_nameplate_watts * runtime / 3.6e9
        energy = np.clip(values[1], 0.0, upper_energy)
        slots = np.maximum(1, np.ceil(runtime / self.protocol.slot_seconds)).astype(int)
        return pd.DataFrame({
            "id_job": metadata.id_job.to_numpy(),
            "predicted_runtime_seconds": runtime,
            "predicted_runtime_slots": slots,
            "predicted_energy_mwh": energy,
            "predicted_power_mw": energy / (slots * self.protocol.slot_seconds / 3600),
            "predicted_active_power_mw": energy * 3600 / runtime,
            "raw_predicted_runtime_seconds": raw_runtime,
            "raw_predicted_energy_mwh": raw_energy,
        }, index=metadata.index)


def build_source_frames(scheduler: pd.DataFrame, dcgm: pd.DataFrame,
                        protocol: CalibrationProtocol) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Separate the complete declaration population from post-completion labels."""
    required = set(SUBMISSION_COLUMNS) | {"time_start", "time_end"}
    if not required <= set(scheduler):
        raise ValueError("Scheduler columns are incomplete")
    all_scheduler = scheduler.sort_values(["id_job", "time_submit"], kind="stable")
    duplicates = int(all_scheduler.id_job.duplicated().sum())
    all_scheduler = all_scheduler.drop_duplicates("id_job", keep="first").copy()
    gpu = all_scheduler.gres_req.map(requested_gpu_count)
    day = (all_scheduler.time_submit - protocol.origin_seconds) / 86400.0
    admissible = (gpu > 0) & (day >= 0) & (day < protocol.horizon_days)
    selected = all_scheduler.loc[admissible].sort_values(["time_submit", "id_job"]).reset_index(drop=True)
    metadata = selected[list(SUBMISSION_COLUMNS)].copy()
    metadata["requested_gpus"] = metadata.gres_req.map(requested_gpu_count)
    metadata["submit_slot"] = np.ceil((metadata.time_submit - protocol.origin_seconds) / protocol.slot_seconds).astype(int)
    metadata["day"] = np.floor((metadata.time_submit - protocol.origin_seconds) / 86400).astype(int)
    d = dcgm.drop_duplicates(["id_job", "Node", "gpu_id"]).copy()
    grouped = d.groupby("id_job").agg(
        telemetry_gpus=("gpu_id", "size"),
        telemetry_power_watts=("powerusage_watts_avg", "sum"),
        telemetry_execution_seconds=("totalexecutiontime_sec", "median"),
        raw_energy_counter_joules=("energyconsumed_joules", "sum"),
    )
    labels = selected[["id_job", "time_submit", "time_start", "time_end", "gres_req"]].merge(
        grouped, on="id_job", how="left", validate="one_to_one")
    labels["actual_runtime_seconds"] = labels.time_end - labels.time_start
    labels["actual_runtime_slots"] = np.maximum(1, np.ceil(labels.actual_runtime_seconds / protocol.slot_seconds))
    labels["actual_energy_mwh"] = labels.telemetry_power_watts * labels.actual_runtime_seconds / 3.6e9
    labels["actual_power_mw"] = labels.actual_energy_mwh / (labels.actual_runtime_slots * protocol.slot_seconds / 3600)
    requested = labels.gres_req.map(requested_gpu_count)
    labels["label_valid"] = (
        (labels.time_start >= labels.time_submit) & (labels.actual_runtime_seconds > 0)
        & (labels.telemetry_gpus == requested) & (labels.telemetry_power_watts > 0)
        & (labels.telemetry_power_watts <= requested * protocol.gpu_nameplate_watts)
    )
    labels["day"] = metadata.day.to_numpy()
    labels["reconstruction_assumption"] = "recorded GPU mean power held over scheduler duration"
    valid_dcgm = d[(d.powerusage_watts_avg > 0) & (d.totalexecutiontime_sec > 0)].copy()
    valid_dcgm["equivalent_counter_seconds"] = valid_dcgm.energyconsumed_joules / valid_dcgm.powerusage_watts_avg
    long = valid_dcgm[valid_dcgm.totalexecutiontime_sec >= 7200]
    finite = declared_runtime_seconds(selected.timelimit)
    realized = selected.time_end - selected.time_start
    audit = {
        "scheduler_rows": int(len(scheduler)), "duplicate_job_id_rows": duplicates,
        "declaration_population": int(len(metadata)), "scorable_jobs": int(labels.label_valid.sum()),
        "invalid_or_unavailable_labels": int((~labels.label_valid).sum()),
        "counter_interpretation": "Counter behavior is consistent with a retained window; the historical DCGM configuration is unavailable and whole-job totals are not directly observed.",
        "long_job_gpu_rows": int(len(long)),
        "long_job_counter_equivalent_seconds_quantiles": {
            str(q): float(long.equivalent_counter_seconds.quantile(q)) for q in (0.1, 0.5, 0.9, 0.99)
        },
        "counter_to_reconstructed_energy_ratio": float(
            labels.loc[labels.label_valid, "raw_energy_counter_joules"].sum()
            / (labels.loc[labels.label_valid, "actual_energy_mwh"].sum() * 3.6e9)),
        "time_limit_unit": "minutes (Slurm integer accounting field)",
        "runtime_above_minutes_limit_plus_60s": int(np.sum((realized > finite + 60) & np.isfinite(finite))),
        "runtime_above_legacy_seconds_limit_plus_60s": int(np.sum((realized > finite / 60 + 60) & np.isfinite(finite))),
        "gpu_power_nameplate_watts": protocol.gpu_nameplate_watts,
        "energy_scope": "GPU-only power-duration reconstruction; excludes CPU, cooling, and facility PUE",
    }
    return metadata, labels, audit


AUTHENTICATED_FIELDS = (
    "id_job", "submit_slot", "requested_gpus", "runtime_upper_slots",
    "queue_allowance_slots", "deadline_slot", "issuer_identity",
)


def entitlement_digest(frame: pd.DataFrame) -> str:
    if frame.id_job.astype(str).duplicated().any():
        raise ValueError("A stable job ID may appear only once in the entitlement ledger")
    canonical = frame[list(AUTHENTICATED_FIELDS)].sort_values("id_job").to_json(orient="records", double_precision=15)
    return hashlib.sha256(canonical.encode()).hexdigest()


def validate_declaration(claim: pd.DataFrame, authenticated: pd.DataFrame) -> tuple[bool, str]:
    """Compare against a separately issued immutable entitlement, not self-hashing."""
    if claim.id_job.astype(str).duplicated().any():
        return False, "duplicate_job_id"
    if authenticated.id_job.astype(str).duplicated().any():
        raise ValueError("Issuer ledger contains duplicate IDs")
    if set(claim.id_job.astype(str)) != set(authenticated.id_job.astype(str)):
        return False, "job_identity_set_changed"
    left = claim[list(AUTHENTICATED_FIELDS)].sort_values("id_job").reset_index(drop=True)
    right = authenticated[list(AUTHENTICATED_FIELDS)].sort_values("id_job").reset_index(drop=True)
    for name in AUTHENTICATED_FIELDS:
        if not left[name].equals(right[name]):
            return False, f"unauthorized_{name}"
    return True, "authenticated"


def authorize_declaration(claim: pd.DataFrame, authenticated: pd.DataFrame) -> pd.DataFrame:
    """Return issuer-owned inputs; untrusted predictions and metadata are ignored.

    The verifier must call this function before prediction or dispatch. Merely
    checking identity fields and then using the claimant's remaining columns
    would leave an injection channel through runtime/power/model features.
    """
    valid, reason = validate_declaration(claim, authenticated)
    if not valid:
        raise ValueError(reason)
    return authenticated.sort_values("id_job").reset_index(drop=True).copy(deep=True)


def make_manifest(metadata: pd.DataFrame, prediction: pd.DataFrame,
                  protocol: CalibrationProtocol) -> pd.DataFrame:
    frame = metadata[["id_job", "time_submit", "submit_slot", "day", "requested_gpus", "timelimit"]].copy()
    seconds = declared_runtime_seconds(metadata.timelimit)
    finite = np.isfinite(seconds)
    frame["runtime_upper_slots"] = np.where(finite, np.ceil(seconds / protocol.slot_seconds), -1).astype(int)
    frame["declared_runtime_slots"] = frame.runtime_upper_slots
    frame["firm_eligible"] = finite
    frame["queue_allowance_slots"] = protocol.queue_allowance_slots
    frame["deadline_slot"] = np.where(finite, frame.submit_slot + frame.runtime_upper_slots + protocol.queue_allowance_slots, -1)
    frame["power_upper_mw"] = frame.requested_gpus * protocol.gpu_nameplate_watts / 1e6
    frame["issuer_identity"] = "independent_scheduler_admission_emulator_v1"
    frame["region"] = frame.id_job.map(lambda v: int(hashlib.sha256(str(v).encode()).hexdigest()[:8], 16) % 4)
    for name in prediction:
        if name != "id_job":
            frame[name] = prediction[name].to_numpy()
    frame["entitlement_scope"] = "synthetic signed admission policy; trace scheduler submission is the fixed source"
    return frame


def source_sha256(path: Any) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()
