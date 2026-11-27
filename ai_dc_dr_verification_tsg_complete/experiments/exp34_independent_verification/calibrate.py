#!/usr/bin/env python3
"""Rebuild calibration from public raw inputs without outcome-feature leakage."""
from __future__ import annotations

import os
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code/src"))
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error
from aicdr.calibration_contract import (
    CalibrationProtocol, SubmissionCalibrator, build_source_frames,
    make_manifest, source_sha256, entitlement_digest,
)


def main() -> None:
    start = time.perf_counter()
    protocol = CalibrationProtocol()
    folder = Path(__file__).resolve().parent
    out = folder / "results/final"
    out.mkdir(parents=True, exist_ok=True)
    scheduler_path = ROOT / "data/raw/mit_supercloud/scheduler_data.csv"
    dcgm_path = ROOT / "data/raw/mit_supercloud/dcgm_verified_full.csv"
    protocol_record = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "settings": asdict(protocol),
        "sources": {str(p.relative_to(ROOT)): source_sha256(p) for p in (scheduler_path, dcgm_path)},
        "scope": "Retrospective revised protocol on previously inspected public source data; no prospective untouched holdout claim.",
        "partition": "0-39 train (completed before cutoff); 40-55 model validation; 56-120 retrospective evaluation; 121-124 trace extension; day125 incomplete and excluded from daily replay",
        "selection": "all valid GPU submissions, independent of telemetry availability; scoring population and attrition are reported separately",
        "models": ["historical", "declaration_ridge", "physical"],
        "same_information": "job ID, user ID, submission time, declared GPUs/time limit/CPU/memory, partition, constraints, job type; no actual start/end, allocation, state, utilization, or outcome features",
        "model_selection": "fixed hyperparameters, no evaluation-based tuning; both learned models retained",
        "references": {
            "time_unit": "https://slurm.schedmd.com/sacct.html",
            "counter_retention": "https://docs.nvidia.com/datacenter/dcgm/latest/reference/command-line-reference/dcgmi/dcgmi-stats.html",
            "source": "https://github.com/lbaolin/HPCA22_SuperCloud",
            "v100_nameplate": "https://images.nvidia.com/content/technologies/volta/pdf/tesla-volta-v100-datasheet-letter-fnl-web.pdf",
        },
    }
    # Written before fitting or scoring; reruns require the same numerical settings.
    protocol_path = folder / "configs/protocol.json"
    if protocol_path.exists():
        old = json.loads(protocol_path.read_text())
        if old["settings"] != protocol_record["settings"]:
            raise RuntimeError("Create an explicit protocol revision before changing frozen settings")
        protocol_record = old
    else:
        protocol_path.write_text(json.dumps(protocol_record, indent=2) + "\n")
    print("[10%] frozen protocol and source hashes", flush=True)
    scheduler = pd.read_csv(scheduler_path)
    dcgm = pd.read_csv(dcgm_path)
    metadata, labels, audit = build_source_frames(scheduler, dcgm, protocol)
    labels.to_csv(out / "scoring_labels.csv", index=False)
    cutoff = protocol.origin_seconds + protocol.train_days * 86400
    valid = labels.label_valid.to_numpy()
    train = valid & (metadata.day < protocol.train_days) & (labels.time_end <= cutoff)
    validation = valid & (metadata.day >= protocol.train_days) & (metadata.day < protocol.train_days + protocol.validation_days)
    evaluation = valid & (metadata.day >= 56) & (metadata.day < 121)
    extension = valid & (metadata.day >= 121) & (metadata.day < 125)
    masks = {"train": train, "validation": validation, "evaluation_retrospective": evaluation, "extension_retrospective": extension}
    audit["split_jobs"] = {k: int(np.sum(v)) for k, v in masks.items()}
    (out / "unit_and_source_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print("[20%] labels and units audited: " + str(audit["split_jobs"]), flush=True)
    rows = []
    for name in ("declaration_ridge", "physical"):
        fitted = SubmissionCalibrator(protocol, name).fit(metadata.loc[train], labels.loc[train])
        predicted = fitted.predict(metadata)
        manifest = make_manifest(metadata, predicted, protocol)
        dest = "calibrated_job_manifest.csv" if name == "physical" else "ridge_job_manifest.csv"
        manifest.to_csv(out / dest, index=False)
        joblib.dump(fitted, out / (name + "_model.joblib"), compress=3)
        for split, mask in masks.items():
            for target, actual, forecast in (
                ("runtime_seconds", "actual_runtime_seconds", "predicted_runtime_seconds"),
                ("energy_mwh", "actual_energy_mwh", "predicted_energy_mwh"),
            ):
                truth = labels.loc[mask, actual].to_numpy()
                estimate = predicted.loc[mask, forecast].to_numpy()
                rows.append({"method": name, "split": split, "target": target, "jobs": len(truth),
                             "mae": mean_absolute_error(truth, estimate),
                             "rmse": mean_squared_error(truth, estimate) ** .5,
                             "normalized_rmse_by_mean": mean_squared_error(truth, estimate) ** .5 / np.mean(truth),
                             "aggregate_prediction_to_label_ratio": float(np.sum(estimate) / np.sum(truth))})
        if name == "physical":
            signed = manifest.loc[manifest.firm_eligible, :]
            (out / "entitlement_digest.json").write_text(json.dumps({
                "sha256": entitlement_digest(signed), "eligible_jobs": len(signed),
                "issuer": "separate scheduler-admission emulator; no real cryptographic attestation in this public trace",
            }, indent=2) + "\n")
        print(f"[{'40' if name == 'declaration_ridge' else '65'}%] {name} manifest available", flush=True)
    # Prequential residuals use a smaller historical prefix, never validation/evaluation.
    inner_cutoff = protocol.origin_seconds + protocol.calibration_inner_days * 86400
    inner_train = valid & (metadata.day < protocol.calibration_inner_days) & (labels.time_end <= inner_cutoff)
    inner_cal = valid & (metadata.day >= protocol.calibration_inner_days) & (metadata.day < protocol.train_days) & (labels.time_end <= cutoff)
    inner = SubmissionCalibrator(protocol).fit(metadata.loc[inner_train], labels.loc[inner_train])
    inner_prediction = inner.predict(metadata.loc[inner_cal])
    residual = pd.DataFrame({
        "id_job": metadata.loc[inner_cal, "id_job"].to_numpy(),
        "runtime_ratio": labels.loc[inner_cal, "actual_runtime_seconds"].to_numpy() / inner_prediction.predicted_runtime_seconds.to_numpy(),
        "energy_ratio": labels.loc[inner_cal, "actual_energy_mwh"].to_numpy() / np.maximum(inner_prediction.predicted_energy_mwh.to_numpy(), 1e-12),
    })
    residual.to_csv(out / "training_prequential_residuals.csv", index=False)
    quantiles = [0.01, .05, .1, .25, .5, .75, .9, .95, .99]
    scenario = {name: {str(q): float(residual[name].quantile(q)) for q in quantiles} for name in ("runtime_ratio", "energy_ratio")}
    scenario.update({"calibration_jobs": len(residual), "source": "predictions from train days0-27 for completed jobs days28-39", "guarantee": "finite deterministic scenario set only; no exchangeability or future coverage claim"})
    (out / "training_scenarios.json").write_text(json.dumps(scenario, indent=2) + "\n")
    pd.DataFrame(rows).to_csv(out / "calibration_metrics.csv", index=False)
    pd.DataFrame({"id_job": metadata.id_job, "label_valid": valid, **{k: np.asarray(v) for k, v in masks.items()}}).to_csv(out / "split_membership.csv", index=False)
    (out / "calibration_run.json").write_text(json.dumps({"elapsed_seconds": time.perf_counter() - start, "protocol_sha256": source_sha256(protocol_path), "cpu_threads": 1}, indent=2) + "\n")
    print(f"[100%] calibrated manifests, residual scenarios and audit saved ({time.perf_counter()-start:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
