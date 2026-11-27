#!/usr/bin/env python3
"""Frozen validation selection and causal, weekly calibration for all baselines.

This is a declared retrospective protocol revision. Earlier static evaluation
results are retained. Evaluation outcomes do not choose a window or estimator.
Previously completed jobs become available at the next weekly gate, equally for
all methods, as in an online deployment.
"""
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
import hashlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code/src"))
import numpy as np
import pandas as pd
from aicdr.calibration_contract import CalibrationProtocol, SubmissionCalibrator, build_source_frames, make_manifest, source_sha256


def main() -> None:
    started = time.perf_counter()
    folder = Path(__file__).resolve().parent
    out = folder / "results/online_v3"
    out.mkdir(parents=True, exist_ok=True)
    protocol = CalibrationProtocol()
    revision = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "retrospective causal online replay; initial static evaluation had already been inspected",
        "window_candidates_days": [14, 28, 40], "update_period_days": 7,
        "validation_days": [40, 56], "evaluation_days": [56, 121], "extension_days": [121, 125],
        "methods": ["declaration_ridge", "extra_trees", "physical"],
        "fit_rule": "At each gate include only jobs submitted in the chosen trailing window and completed before gate; metadata and label whitelist identical for all methods.",
        "selection": "For each estimator select trailing window with minimum validation energy squared error; choose forecast core from ExtraTrees and physical HGB by the same validation criterion. No evaluation-based selection.",
        "validation_label_availability": "Only validation jobs completed by day56 enter model/window selection, risk calibration, or residual scenarios.",
        "previous_results": "results/final and results/online_v2 retained in full; v2 selection included 176 validation jobs completed after day56 and is diagnostic only",
        "cache_rule": "A v2 forecast is reused only when its trailing window equals the corrected v3 validation choice; these fits already use only labels completed before each gate. No evaluation outcome is used by this cache rule.",
        "settings": asdict(protocol),
    }
    pp = folder / "configs/online_v3.json"
    if pp.exists():
        previous = json.loads(pp.read_text())
        for key in ("window_candidates_days", "update_period_days", "validation_days", "methods", "settings"):
            if previous[key] != revision[key]:
                raise RuntimeError("Online revision is already frozen")
    else:
        pp.write_text(json.dumps(revision, indent=2) + "\n")
    s = pd.read_csv(ROOT / "data/raw/mit_supercloud/scheduler_data.csv")
    d = pd.read_csv(ROOT / "data/raw/mit_supercloud/dcgm_verified_full.csv")
    metadata, labels, audit = build_source_frames(s, d, protocol)
    labels.to_csv(out / "scoring_labels.csv", index=False)
    (out / "unit_and_source_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    valid = labels.label_valid.to_numpy()
    rows = []
    validation_predictions = {}
    fit_log = []

    def fit_predict(method: str, window: int, gate: int, stop: int) -> pd.DataFrame:
        cutoff = protocol.origin_seconds + gate * 86400
        train = valid & (metadata.day >= gate - window) & (metadata.day < gate) & (labels.time_end <= cutoff)
        predict = (metadata.day >= gate) & (metadata.day < stop)
        p = replace(protocol, train_days=gate)
        t0 = time.perf_counter()
        model = SubmissionCalibrator(p, method).fit(metadata.loc[train], labels.loc[train])
        pred = model.predict(metadata.loc[predict])
        pred["day"] = metadata.loc[predict, "day"]
        pred["label_valid"] = labels.loc[predict, "label_valid"]
        pred["actual_energy_mwh"] = labels.loc[predict, "actual_energy_mwh"]
        pred["actual_runtime_seconds"] = labels.loc[predict, "actual_runtime_seconds"]
        pred["fit_gate_day"] = gate
        pred["fit_history_days"] = window
        ids = metadata.loc[train, "id_job"].to_numpy(dtype=np.int64).tobytes()
        fit_log.append({"method": method, "window": window, "gate": gate, "stop": stop, "jobs": int(train.sum()),
                        "last_label_available_seconds": float(labels.loc[train, "time_end"].max()),
                        "fit_job_ids_sha256": hashlib.sha256(ids).hexdigest(), "seconds": time.perf_counter() - t0})
        return pred

    for method in revision["methods"]:
        for window in revision["window_candidates_days"]:
            chunks = [fit_predict(method, window, gate, min(gate + 7, 56)) for gate in (40, 47, 54)]
            pred = pd.concat(chunks).sort_index()
            available_ids = labels.loc[labels.time_end <= protocol.origin_seconds + 56 * 86400, "id_job"]
            usable = pred.label_valid & pred.id_job.isin(available_ids)
            y = pred.loc[usable, "actual_energy_mwh"].to_numpy()
            yhat = pred.loc[usable, "predicted_energy_mwh"].to_numpy()
            rmse = float(np.sqrt(np.mean((y-yhat)**2)))
            rows.append({"method": method, "window_days": window, "validation_energy_rmse": rmse,
                         "validation_energy_mae": float(np.mean(np.abs(y-yhat))), "validation_jobs": len(y)})
            validation_predictions[(method, window)] = pred
            print(f"validation {method} window={window} RMSE={rmse:.8f}", flush=True)
    selection = pd.DataFrame(rows)
    selection.to_csv(out / "validation_window_selection.csv", index=False)
    chosen = {method: int(selection.loc[selection.method == method].sort_values(["validation_energy_rmse", "window_days"]).iloc[0].window_days)
              for method in revision["methods"]}
    core_candidates = selection[(selection.method != "declaration_ridge") & selection.apply(lambda r: r.window_days == chosen[r.method], axis=1)]
    core = str(core_candidates.sort_values("validation_energy_rmse").iloc[0].method)
    (out / "frozen_selection.json").write_text(json.dumps({"windows": chosen, "forecast_core": core, "selection_metric": "validation_energy_rmse", "protocol_sha256": source_sha256(pp)}, indent=2) + "\n")
    print(f"[50%] frozen validation selection: {chosen}, core={core}", flush=True)
    metrics = []
    for method in revision["methods"]:
        window = chosen[method]
        chunks = [validation_predictions[(method, window)]]
        cache_folder = folder / "results/online_v2"
        cache_selection = json.loads((cache_folder / "frozen_selection.json").read_text()) if (cache_folder / "frozen_selection.json").exists() else {}
        if cache_selection.get("windows", {}).get(method) == window:
            cached = pd.read_csv(cache_folder / (method + "_job_manifest.csv"))
            cached = cached[cached.day >= 56].set_index("id_job")
            index = metadata.index[metadata.id_job.isin(cached.index)]
            cached = cached.loc[metadata.loc[index, "id_job"]].reset_index()
            cached.index = index
            for col in ("actual_energy_mwh", "actual_runtime_seconds", "label_valid"):
                cached[col] = labels.loc[index, col]
            chunks.append(cached[["id_job", "day", "label_valid", "actual_energy_mwh", "actual_runtime_seconds", "fit_gate_day", "fit_history_days",
                                  *[col for col in cached if col.startswith("predicted_") or col.startswith("raw_predicted_")]]])
            old_log = pd.read_csv(cache_folder / "fit_availability_audit.csv")
            selected_log = old_log[(old_log.method == method) & (old_log.window == window) & (old_log.gate >= 56)].copy()
            selected_log["cache_source"] = "online_v2_identical_causal_fit"
            fit_log.extend(selected_log.to_dict(orient="records"))
        else:
            for gate in range(56, 126, 7):
                chunks.append(fit_predict(method, window, gate, min(gate+7, 126)))
        pred = pd.concat(chunks).sort_index()
        forecast_cols = [x for x in pred if x.startswith("predicted_") or x.startswith("raw_predicted_")]
        manifest = make_manifest(metadata.loc[pred.index], pred[["id_job", *forecast_cols]], protocol)
        manifest["fit_gate_day"] = pred.fit_gate_day.to_numpy()
        manifest["fit_history_days"] = pred.fit_history_days.to_numpy()
        manifest.to_csv(out / (method + "_job_manifest.csv"), index=False)
        if method == core:
            manifest.to_csv(out / "calibrated_job_manifest.csv", index=False)
            available_ids = labels.loc[labels.time_end <= protocol.origin_seconds + 56 * 86400, "id_job"]
            validation = pred[(pred.day >= 40) & (pred.day < 56) & pred.label_valid & pred.id_job.isin(available_ids)]
            validation.to_csv(out / "validation_job_predictions.csv", index=False)
            cal_manifest = manifest[manifest.id_job.isin(validation.id_job)].merge(
                labels[["id_job", "actual_runtime_slots", "actual_runtime_seconds", "actual_energy_mwh", "actual_power_mw", "time_end", "label_valid"]],
                on="id_job", validate="one_to_one")
            cal_manifest.to_csv(out / "calibration_profiles_jobs.csv", index=False)
            day = validation.groupby("day")[["actual_energy_mwh", "predicted_energy_mwh", "actual_runtime_seconds", "predicted_runtime_seconds"]].sum()
            day["energy_ratio"] = day.actual_energy_mwh / day.predicted_energy_mwh
            day["runtime_ratio"] = day.actual_runtime_seconds / day.predicted_runtime_seconds
            day.to_csv(out / "validation_daily_residuals.csv")
            q = [.01, .05, .1, .25, .5, .75, .9, .95, .99]
            scenarios = {name: {str(v): float(day[name].quantile(v)) for v in q} for name in ["energy_ratio", "runtime_ratio"]}
            scenarios.update({"source": "validation days40-55 daily aggregates, all forecasts fit before each gate, labels completed before day56", "scale": "aggregate day, not individual job quantiles", "guarantee": "finite empirical scenarios only"})
            (out / "training_scenarios.json").write_text(json.dumps(scenarios, indent=2) + "\n")
        for split, lo, hi in [("validation",40,56), ("evaluation_retrospective",56,121), ("extension_retrospective",121,125)]:
            sub = pred[(pred.day >= lo) & (pred.day < hi) & pred.label_valid]
            for target, actual, forecast in [("energy_mwh","actual_energy_mwh","predicted_energy_mwh"),("runtime_seconds","actual_runtime_seconds","predicted_runtime_seconds")]:
                y = sub[actual].to_numpy(); yh = sub[forecast].to_numpy()
                metrics.append({"method": method, "split": split, "target": target, "jobs": len(y), "mae": np.mean(np.abs(y-yh)), "rmse": np.sqrt(np.mean((y-yh)**2)), "normalized_rmse_by_mean": np.sqrt(np.mean((y-yh)**2))/np.mean(y), "aggregate_prediction_to_label_ratio": np.sum(yh)/np.sum(y)})
        print(f"[online] {method} complete", flush=True)
    pd.DataFrame(metrics).to_csv(out / "calibration_metrics.csv", index=False)
    pd.DataFrame(fit_log).to_csv(out / "fit_availability_audit.csv", index=False)
    (out / "run.json").write_text(json.dumps({"elapsed_seconds": time.perf_counter()-started, "cpu_threads": 1}, indent=2) + "\n")
    print(f"[100%] online calibration complete ({time.perf_counter()-started:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
