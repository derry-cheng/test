#!/usr/bin/env python3
"""Score fair baselines against independently replayed fixed source work."""
from __future__ import annotations
import os
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
from pathlib import Path
from datetime import datetime, timezone
import json
import sys
import time
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code/src"))
from aicdr.calibration_contract import CalibrationProtocol, authorize_declaration, validate_declaration, source_sha256
from aicdr.verification_rebuild import fcfs_schedule, slot_profile, maximum_gpu_use, credit_metrics, tail_mean, fit_reference_weights, paired_bootstrap_intervals


def main() -> None:
    start = time.perf_counter()
    folder = Path(__file__).resolve().parent
    source = folder / "results/online_v3"
    out = folder / "results/paired_v3"
    out.mkdir(parents=True, exist_ok=True)
    cfg = CalibrationProtocol()
    protocol = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "online_v3 validation-selected forecasts",
        "scope": "GPU-only semi-synthetic paired replay, retrospective public data; no observed utility-event causal truth",
        "known_cohort": "Each source-day cohort is predeclared at a synthetic gate. Original within-day submission offsets define fixed release times. Source predictions were made before source outcomes; the replay controls only admission scheduling.",
        "paired_policy": "The same nonpreemptive FIFO scheduler, job IDs, requested GPUs, fixed reconstructed durations, and mean powers are used in both arms. Event arm pauses new starts during slots64-71; running jobs continue. Full work is completed in both arms.",
        "capacity_gpus_per_region": 224, "regions": 4,
        "geography": "Four hash-assigned synthetic pools, each224 GPUs; no claim of observed geographical transfers",
        "event_slots": [64,72], "slots_per_day": 96, "slot_seconds": 900,
        "calibration_days": [40,56], "calibration_label_cutoff_day": 56,
        "evaluation_days": [56,121], "extension_days": [121,125],
        "risk_tail_level": .9, "risk_budget_factors": [.5,.75,1.0], "primary_risk_factor": .75,
        "risk_budget_rule": "Mean and empirical CVaR budgets equal the stated factor times the MSE-pool validation risk; all factors retained. These are calibration policies, not claims of future probability coverage.",
        "baselines": ["Historical", "DeclarationRidge", "ExtraTrees", "PhysicalHGB", "SingleProjection", "TotalOnly", "Joint"],
        "F1": "continuous energy overlap:2*sum(min(paid,true))/(sum(paid)+sum(true)); no classification threshold",
        "bootstrap": {"resamples": 2000, "unit": "7-day moving block primary; iid-day sensitivity", "seed": 34017},
        "selection": "Only frozen validation predictions and completed validation outcomes fit risk weights; all evaluation days and every baseline are retained.",
    }
    pp = folder / "configs/paired_v3.json"
    if pp.exists():
        old = json.loads(pp.read_text())
        for key in ("event_slots", "capacity_gpus_per_region", "risk_budget_factors", "primary_risk_factor"):
            if old[key] != protocol[key]:
                raise RuntimeError("The paired protocol is already frozen")
    else:
        pp.write_text(json.dumps(protocol, indent=2) + "\n")
    selection = json.loads((source / "frozen_selection.json").read_text())
    manifests = {name: pd.read_csv(source / (name + "_job_manifest.csv")).set_index("id_job") for name in ["declaration_ridge", "extra_trees", "physical"]}
    manifest = pd.read_csv(source / "calibrated_job_manifest.csv").set_index("id_job")
    labels = pd.read_csv(source / "scoring_labels.csv").set_index("id_job")
    static = pd.read_csv(folder / "results/final/calibrated_job_manifest.csv").set_index("id_job")
    # Label availability is used for calibration and offline scoring coverage only.
    # Every forecasting manifest retains the full declaration population.
    coverage = []
    cohorts = {}
    for day in range(40,125):
        declared_ids = manifest.index[manifest.day == day]
        valid = labels.loc[declared_ids, "label_valid"].astype(bool)
        if day < 56:
            valid &= labels.loc[declared_ids, "time_end"] <= cfg.origin_seconds + 56*86400
        ids = declared_ids[valid.to_numpy()]
        cohorts[day] = ids
        coverage.append({"day": day, "declared_jobs": len(declared_ids), "scored_jobs": len(ids), "missing_or_not_yet_available": len(declared_ids)-len(ids)})
    pd.DataFrame(coverage).to_csv(out / "cohort_coverage.csv", index=False)

    # Historical conditional means use the same causally available job labels.
    historical = manifest.copy()
    for gate in sorted(manifest.fit_gate_day.unique()):
        window = selection["windows"][selection["forecast_core"]]
        eligible = (labels.day >= gate-window) & (labels.day < gate) & labels.label_valid & (labels.time_end <= cfg.origin_seconds + gate*86400)
        history = labels.loc[eligible].join(static[["requested_gpus"]], how="inner")
        runtime = float(history.actual_runtime_seconds.mean())
        energy_per_gpu = float((history.actual_energy_mwh/history.requested_gpus).mean())
        current = historical.fit_gate_day == gate
        limit = historical.loc[current,"runtime_upper_slots"].to_numpy()*cfg.slot_seconds
        duration = np.minimum(runtime, np.where(limit>0,limit,np.inf))
        energy = historical.loc[current,"requested_gpus"].to_numpy()*energy_per_gpu
        energy = np.minimum(energy, historical.loc[current,"power_upper_mw"].to_numpy()*duration/3600)
        historical.loc[current,"predicted_runtime_seconds"] = duration
        historical.loc[current,"predicted_energy_mwh"] = energy
    manifests["historical"] = historical
    basis_names = ["Historical", "DeclarationRidge", "ExtraTrees", "PhysicalHGB", "ZeroAnchor"]
    name_map = {"Historical":"historical", "DeclarationRidge":"declaration_ridge", "ExtraTrees":"extra_trees", "PhysicalHGB":"physical"}
    truth_no = []; truth_event = []; basis = []; audit_rows = []
    job_replay = []
    for day in range(40,125):
        ids = cohorts[day]
        meta = manifest.loc[ids]
        lab = labels.loc[ids]
        release = meta.time_submit.to_numpy()-cfg.origin_seconds-day*86400
        gpu = meta.requested_gpus.to_numpy(dtype=int)
        duration = lab.actual_runtime_seconds.to_numpy()
        energy = lab.actual_energy_mwh.to_numpy()
        no = np.zeros((4,96)); event = no.copy(); candidate = np.zeros((4,96,len(basis_names)))
        for region in range(4):
            idx = np.flatnonzero(meta.region.to_numpy()==region)
            if not len(idx):
                continue
            source_ids = np.asarray(ids)[idx]
            rr, dd, ee, gg = release[idx], duration[idx], energy[idx], gpu[idx]
            starts_no = fcfs_schedule(rr,dd,gg,source_ids,224)
            starts_event = fcfs_schedule(rr,dd,gg,source_ids,224,(64*900,72*900))
            no[region] = slot_profile(starts_no,dd,ee)
            event[region] = slot_profile(starts_event,dd,ee)
            completion = max(float(np.max(starts_no+dd)),float(np.max(starts_event+dd)))
            full_slots = int(np.ceil(completion/900))+1
            no_energy = float(slot_profile(starts_no,dd,ee,full_slots).sum()*.25)
            event_energy = float(slot_profile(starts_event,dd,ee,full_slots).sum()*.25)
            audit_rows.append({"day":day,"region":region,"jobs":len(idx),"source_work_energy_mwh":float(ee.sum()),
                               "no_event_full_energy_mwh":no_energy,"event_full_energy_mwh":event_energy,
                               "maximum_energy_conservation_error_mwh":max(abs(no_energy-ee.sum()),abs(event_energy-ee.sum())),
                               "no_event_max_gpus":maximum_gpu_use(starts_no,dd,gg),"event_max_gpus":maximum_gpu_use(starts_event,dd,gg),
                               "maximum_start_delay_seconds":float(np.max(starts_event-starts_no)),
                               "no_event_completed_jobs":len(idx),"event_completed_jobs":len(idx)})
            for ii, job in enumerate(source_ids):
                job_replay.append({"id_job":int(job),"day":day,"region":region,"no_event_start_seconds":starts_no[ii],"event_start_seconds":starts_event[ii],"actual_runtime_seconds":dd[ii],"actual_energy_mwh":ee[ii]})
            for k,name in enumerate(basis_names[:-1]):
                pred = manifests[name_map[name]].loc[source_ids]
                # A baseline sees only its forecast and authenticated job metadata.
                dr = pred.predicted_runtime_seconds.to_numpy()
                en = pred.predicted_energy_mwh.to_numpy()
                starts = fcfs_schedule(rr,dr,gg,source_ids,224)
                candidate[region,:,k] = slot_profile(starts,dr,en)
        truth_no.append(no); truth_event.append(event); basis.append(candidate)
    no = np.array(truth_no); event = np.array(truth_event); candidates=np.array(basis)
    audit = pd.DataFrame(audit_rows)
    audit.to_csv(out / "paired_work_and_capacity_audit.csv", index=False)
    pd.DataFrame(job_replay).to_csv(out / "paired_job_scoring.csv", index=False)
    if audit.maximum_energy_conservation_error_mwh.max()>1e-8 or max(audit.no_event_max_gpus.max(),audit.event_max_gpus.max())>224:
        raise RuntimeError("Paired workload conservation or resource check failed")
    event_no = no[:,:,64:72]; event_meter = event[:,:,64:72]; event_candidates=candidates[:,:,64:72]
    val = slice(0,16)
    single = fit_reference_weights(event_candidates[val],event_no[val],event_meter[val])
    learned={"SingleProjection":single}
    for factor in protocol["risk_budget_factors"]:
        mean_budget=single["calibration_mean_false_mwh"]*factor
        tail_budget=single["calibration_tail_false_mwh"]*factor
        learned[f"TotalOnly_{factor}"] = fit_reference_weights(event_candidates[val],event_no[val],event_meter[val],total_budget=mean_budget)
        learned[f"Joint_{factor}"] = fit_reference_weights(event_candidates[val],event_no[val],event_meter[val],total_budget=mean_budget,tail_budget=tail_budget)
    (out / "frozen_risk_weights.json").write_text(json.dumps({"basis":basis_names,"fits":learned,"note":"All finite-scenario fits precede evaluation scoring; no future probability guarantee."},indent=2)+"\n")
    estimates={name:candidates[...,i] for i,name in enumerate(basis_names[:-1])}
    estimates.update({name:np.tensordot(candidates,np.array(info["weights"]),axes=([-1],[0])) for name,info in learned.items()})
    rows=[]
    for method, estimate in estimates.items():
        for i,day in enumerate(range(40,125)):
            metrics=credit_metrics(estimate[i,:,64:72],event_no[i],event_meter[i])
            metrics.update({"method":method,"day":day,"split":"validation" if day<56 else "evaluation_retrospective" if day<121 else "extension_retrospective"})
            rows.append(metrics)
    daily=pd.DataFrame(rows);daily.to_csv(out / "daily_metrics.csv",index=False)
    summary=[]
    for split,lo,hi in [("validation",40,56),("evaluation_retrospective",56,121),("extension_retrospective",121,125)]:
        index=np.arange(lo-40,hi-40)
        for method,estimate in estimates.items():
            m=credit_metrics(estimate[index,:,64:72],event_no[index],event_meter[index])
            values=daily[(daily.method==method)&(daily.split==split)]
            summary.append({"method":method,"split":split,"days":len(index),"nrmse":m["nrmse"],
                            "mean_false_credit_mwh":values.false_credit_mwh.mean(),
                            "tail90_false_credit_mwh":tail_mean(values.false_credit_mwh.to_numpy()),
                            "mean_under_credit_mwh":values.under_credit_mwh.mean(),"f1":m["f1"],"precision":m["precision"],"recall":m["recall"],
                            "mean_paid_credit_mwh":values.paid_credit_mwh.mean(),"mean_true_response_mwh":values.true_response_mwh.mean(),
                            "defined_f1_days":int((values.zero_credit_pair==0).sum()),"zero_credit_days":int(values.zero_credit_pair.sum())})
    pd.DataFrame(summary).to_csv(out / "summary_metrics.csv",index=False)
    np.savez_compressed(out / "paired_profiles_scoring.npz",days=np.arange(40,125),no_event_truth=no,event_meter=event,basis_profiles=candidates,basis_names=np.array(basis_names),
                        **{name.replace(".","p"):value for name,value in estimates.items()})
    paired_bootstrap_intervals(daily,"Joint_0.75",["Historical","DeclarationRidge","ExtraTrees","PhysicalHGB","SingleProjection","TotalOnly_0.75"]).to_csv(out / "paired_confidence_intervals.csv",index=False)
    # Claims never supply post-authentication model inputs or predictions.
    trusted=manifest.reset_index().query("day == 88 and firm_eligible").copy()
    trusted=trusted[trusted.id_job.isin(labels.index[labels.label_valid])]
    audit_meter=np.zeros((4,96))
    def claimed_profile(frame):
        profile=np.zeros((4,96))
        for region in range(4):
            part=frame[frame.region==region]
            if part.empty:
                continue
            rr=(part.submit_slot.to_numpy()-88*96)*900
            dd=part.predicted_runtime_seconds.to_numpy()
            gg=part.requested_gpus.to_numpy(dtype=int)
            if np.any(gg>224):
                # This unvalidated claim cannot be placed on the physical pool.
                return np.full((4,96),np.nan)
            ss=fcfs_schedule(rr,dd,gg,part.id_job.to_numpy(),224)
            profile[region]=slot_profile(ss,dd,part.predicted_energy_mwh.to_numpy())
        return profile
    for region in range(4):
        part=trusted[trusted.region==region]
        if part.empty:
            continue
        lab=labels.loc[part.id_job]
        rr=(part.submit_slot.to_numpy()-88*96)*900
        ss=fcfs_schedule(rr,lab.actual_runtime_seconds.to_numpy(),part.requested_gpus.to_numpy(dtype=int),part.id_job.to_numpy(),224,(64*900,72*900))
        audit_meter[region]=slot_profile(ss,lab.actual_runtime_seconds.to_numpy(),lab.actual_energy_mwh.to_numpy())
    def paid_credit(frame):
        p=claimed_profile(frame)
        return float(np.maximum(p[:,64:72]-audit_meter[:,64:72],0).sum()*.25)
    honest_credit=paid_credit(trusted)
    honest=float(trusted.predicted_energy_mwh.sum()); attack=[]
    transforms={
        "runtime_limit_x2":lambda c:c.assign(runtime_upper_slots=c.runtime_upper_slots*2,predicted_runtime_seconds=c.predicted_runtime_seconds*2,predicted_energy_mwh=c.predicted_energy_mwh*2),
        "gpu_request_x2":lambda c:c.assign(requested_gpus=c.requested_gpus*2,predicted_energy_mwh=c.predicted_energy_mwh*2),
        "queue_window_plus8":lambda c:c.assign(queue_allowance_slots=c.queue_allowance_slots+8,deadline_slot=c.deadline_slot+8),
        "submit_time_minus8":lambda c:c.assign(submit_slot=c.submit_slot-8),
        "duplicate_job_identity":lambda c:pd.concat([c,c.iloc[:1]],ignore_index=True),
        "predicted_energy_x2":lambda c:c.assign(predicted_energy_mwh=c.predicted_energy_mwh*2),
        "predicted_power_x2":lambda c:c.assign(predicted_power_mw=c.predicted_power_mw*2),
        "raw_timelimit_x2":lambda c:c.assign(timelimit=c.timelimit*2),
    }
    for name,transform in transforms.items():
        claim=transform(trusted.copy(deep=True));valid,reason=validate_declaration(claim,trusted)
        if valid:
            canonical=authorize_declaration(claim,trusted);defended=float(canonical.predicted_energy_mwh.sum());defended_credit=paid_credit(canonical);status="canonicalized_issuer_values"
        else:
            defended=0.0;defended_credit=0.0;status="rejected"
        reserved=float(np.sum(np.maximum(claim.runtime_upper_slots.to_numpy(),0)*claim.requested_gpus.to_numpy())*.25)
        honest_reserved=float(np.sum(trusted.runtime_upper_slots*trusted.requested_gpus)*.25)
        attack.append({"attack":name,"accepted":valid,"status":status,"reason":reason,"unchecked_energy_budget_gain_mwh":float(claim.predicted_energy_mwh.sum()-honest),
                       "authorized_energy_budget_gain_mwh":defended-honest,"additional_reserved_gpu_hours":reserved-honest_reserved,
                       "honest_paid_credit_mwh":honest_credit,"unchecked_credit_gain_mwh":paid_credit(claim)-honest_credit,"authorized_credit_gain_mwh":defended_credit-honest_credit,
                       "scope":"post-issuance mutation; unapproved upstream service inflation requires independent issuer validation"})
    pd.DataFrame(attack).to_csv(out / "declaration_attack_audit.csv",index=False)
    if any(row["authorized_energy_budget_gain_mwh"]>1e-10 for row in attack):
        raise RuntimeError("An untrusted declaration changed the authorized energy budget")
    (out / "run.json").write_text(json.dumps({"elapsed_seconds":time.perf_counter()-start,"protocol_sha256":source_sha256(pp),"model_selection_sha256":source_sha256(source/"frozen_selection.json"),"cpu_threads":1,"paired_source_energy_conservation_max_error_mwh":float(audit.maximum_energy_conservation_error_mwh.max())},indent=2)+"\n")
    print(pd.DataFrame(summary).query("split == 'evaluation_retrospective'").to_string(index=False),flush=True)
    print(f"[100%] independent paired replay and declaration audit saved ({time.perf_counter()-start:.1f}s)",flush=True)


if __name__=="__main__":
    main()
