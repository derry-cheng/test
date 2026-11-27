#!/usr/bin/env python3
"""State-conditioned v4 on exactly the same paired outcomes and event policy."""
from __future__ import annotations
import os
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"
from pathlib import Path
from datetime import datetime,timezone
import json
import sys
import time
import hashlib
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"code/src"))
from aicdr.calibration_contract import CalibrationProtocol,build_source_frames,source_sha256,declared_runtime_seconds
from aicdr.state_conditioned import ConditionalWorkCurve,observe_gate,empirical_conditional_curve,occupied_fraction
from aicdr.verification_rebuild import fcfs_schedule,slot_profile,credit_metrics,tail_mean,fit_reference_weights,paired_bootstrap_intervals


def main():
    started=time.perf_counter();folder=Path(__file__).resolve().parent
    source=folder/"results/online_v3";previous=folder/"results/paired_v3";out=folder/"results/state_v4"
    out.mkdir(parents=True,exist_ok=True);cfg=CalibrationProtocol()
    protocol={
        "frozen_at_utc":datetime.now(timezone.utc).isoformat(),
        "scope":"retrospective state-conditioned comparison on the identical paired_v3 scoring outcomes; no new holdout claim",
        "fixed_outcome_file_sha256":source_sha256(previous/"paired_profiles_scoring.npz"),
        "observations":"At the gate, all methods receive the same current active/pending/completed status, active-job elapsed time and simulated instantaneous GPU power. The power observation follows the explicit constant-power replay assumption and is not a new raw pre-event DCGM measurement.",
        "forbidden_features":"future completion time, realized remaining duration, future meter, or paired no-event future trajectory",
        "running_forecast":"Conditional service-survival curve fitted only from jobs completed before the weekly gate; current observed power multiplies the curve. The real future running trajectory is never subtracted.",
        "pending_forecast":"Conditional E[P/G * occupancy_k | submission metadata], with8 future15-minute bins. ExtraTrees leaf averages preserve nonnegative nonincreasing power curves.",
        "history_window_days":14,"update_period_days":7,
        "pending_resource_rule":"All methods share the authenticated GPU/time-limit reservation envelope. Active jobs reserve remaining declared runtime, bounded by event horizon; unlimited jobs reserve the whole event. Pending jobs use the same authorized upper envelopes for the fixed FCFS reference forecast.",
        "event_slots":[64,72],"capacity_per_region":224,
        "conditional_curve_trees":64,"max_depth":16,"min_samples_leaf":10,"max_features":.8,
        "validation_days":[40,56],"validation_label_cutoff_day":56,"evaluation_days":[56,121],"extension_days":[121,125],
        "risk_factors":[.5,.75,1.0],"primary_factor":.75,"tail_level":.9,
        "zero_anchor":"Statistical conservative credit-reference option; it is not a completed-work dispatch witness. Positive operational service is evaluated separately in Exp33.",
        "F1":"continuous energy overlap; double-zero denominator is undefined and reported separately",
        "uncertainty":"2000 paired7-day moving-block bootstrap replicates; iid-day sensitivity retained",
        "no_evaluation_selection":"Model/horizon/event population/risk factors frozen before v4 outcomes; no refit to evaluation scores",
    }
    pp=folder/"configs/state_v4.json"
    if pp.exists():
        old=json.loads(pp.read_text())
        if any(old[k]!=protocol[k] for k in ["history_window_days","risk_factors","event_slots","conditional_curve_trees"]):
            raise RuntimeError("State-conditioned protocol already frozen")
    else:pp.write_text(json.dumps(protocol,indent=2)+"\n")
    scheduler=pd.read_csv(ROOT/"data/raw/mit_supercloud/scheduler_data.csv")
    dcgm=pd.read_csv(ROOT/"data/raw/mit_supercloud/dcgm_verified_full.csv")
    metadata,labels,_=build_source_frames(scheduler,dcgm,cfg)
    metadata=metadata.set_index("id_job",drop=False);labels=labels.set_index("id_job",drop=False)
    manifest=pd.read_csv(source/"calibrated_job_manifest.csv").set_index("id_job")
    manifests={name:pd.read_csv(source/(name+"_job_manifest.csv")).set_index("id_job") for name in ["declaration_ridge","extra_trees","physical"]}
    static={"declaration_ridge":pd.read_csv(folder/"results/final/ridge_job_manifest.csv").set_index("id_job"),
            "physical":pd.read_csv(folder/"results/final/calibrated_job_manifest.csv").set_index("id_job")}
    # ExtraTrees has no earlier fitted artifact; its historical residual baseline
    # uses the same available static physical forecast before source day40.
    static["extra_trees"]=static["physical"]
    replay=pd.read_csv(previous/"paired_job_scoring.csv")
    original=np.load(previous/"paired_profiles_scoring.npz")
    truth=original["no_event_truth"][:,:,64:72];meter=original["event_meter"][:,:,64:72]
    names=["HistoricalState","DeclarationRidgeState","ExtraTreesState","PhysicalHGBState","ConditionalWorkCurve","MeterPersistence","ZeroAnchor"]
    basis=np.zeros((85,4,8,len(names)));fit_rows=[];observation_rows=[]
    pending_cube=np.zeros((len(manifest),len(names),8))
    gates=sorted(manifest.fit_gate_day.unique());gate_models={};gate_samples={}
    for gate in gates:
        cutoff=cfg.origin_seconds+int(gate)*86400
        eligible=(labels.day>=gate-14)&(labels.day<gate)&labels.label_valid&(labels.time_end<=cutoff)
        ids=labels.index[eligible]
        t0=time.perf_counter()
        model=ConditionalWorkCurve(cutoff).fit(metadata.loc[ids],labels.loc[ids])
        gate_models[int(gate)]=model
        samples={"historical":labels.loc[ids,"actual_runtime_seconds"].to_numpy(),
                 "historical_per_gpu_power":float(np.mean(labels.loc[ids,"actual_energy_mwh"].to_numpy()*3.6e9/labels.loc[ids,"actual_runtime_seconds"].to_numpy()/metadata.loc[ids,"requested_gpus"].to_numpy()))}
        for name in manifests:
            past=pd.concat([static[name][static[name].day<40],manifests[name]],axis=0)
            available=ids.intersection(past.index)
            samples[name]=labels.loc[available,"actual_runtime_seconds"].to_numpy()/past.loc[available,"predicted_runtime_seconds"].to_numpy()
        gate_samples[int(gate)]=samples
        current_ids=manifest.index[manifest.fit_gate_day==gate]
        position=manifest.index.get_indexer(current_ids)
        current_meta=metadata.loc[current_ids]
        pending_cube[position,4,:]=model.pending_power_watts_per_gpu(current_meta)
        pending_cube[position,0,:]=empirical_conditional_curve(samples["historical"],np.ones(len(current_ids)),np.zeros(len(current_ids)))*samples["historical_per_gpu_power"]
        for k,name in enumerate(["declaration_ridge","extra_trees","physical"],start=1):
            p=manifests[name].loc[current_ids];scale=p.predicted_runtime_seconds.to_numpy()
            fraction=empirical_conditional_curve(samples[name],scale,np.zeros(len(current_ids)))
            pw=p.predicted_energy_mwh.to_numpy()*3.6e9/scale/current_meta.requested_gpus.to_numpy()
            pending_cube[position,k,:]=fraction*pw[:,None]
        pending_cube[position,5,:]=pending_cube[position,2,:]
        limit=declared_runtime_seconds(current_meta.timelimit)
        cap=300*occupied_fraction(np.where(np.isfinite(limit),limit,np.inf),np.zeros(len(limit)))
        pending_cube[position]=np.minimum(pending_cube[position],cap[:,None,:])
        fit_rows.append({"gate_day":int(gate),"history_days":14,"completed_training_jobs":len(ids),"age_conditioned_samples":model.training_age_samples,
                         "last_label_available_seconds":float(labels.loc[ids,"time_end"].max()),"cutoff_seconds":cutoff,
                         "training_ids_sha256":hashlib.sha256(np.asarray(ids,dtype=np.int64).tobytes()).hexdigest(),"fit_seconds":time.perf_counter()-t0})
        print(f"gate{int(gate)}: {len(ids)}completed jobs, {model.training_age_samples}age samples ({time.perf_counter()-t0:.1f}s)",flush=True)
    for day in range(40,125):
        jobs=replay[replay.day==day].copy();ids=jobs.id_job.to_numpy()
        meta=metadata.loc[ids];contract=manifest.loc[ids]
        gate=int(contract.fit_gate_day.iloc[0]);model=gate_models[gate];samples=gate_samples[gate]
        obs=observe_gate(ids,jobs.no_event_start_seconds.to_numpy(),jobs.actual_runtime_seconds.to_numpy(),jobs.actual_energy_mwh.to_numpy(),64*900)
        for i,j in enumerate(ids):
            observation_rows.append({"id_job":int(j),"day":day,"active_at_gate":bool(obs.active[i]),"pending_at_gate":bool(obs.pending[i]),
                                     "elapsed_seconds":float(obs.elapsed_seconds[i]),"simulated_observed_power_mw":float(obs.observed_power_mw[i])})
        for region in range(4):
            region_mask=contract.region.to_numpy()==region
            active=np.flatnonzero(region_mask&obs.active);pending=np.flatnonzero(region_mask&obs.pending)
            a_ids=ids[active];p_ids=ids[pending]
            # No realized remaining duration or future departure appears below.
            if len(active):
                power=obs.observed_power_mw[active];elapsed=obs.elapsed_seconds[active]
                per_gpu=power*1e6/contract.loc[a_ids,"requested_gpus"].to_numpy()
                curve=model.active_survival(metadata.loc[a_ids],elapsed,per_gpu)
                basis[day-40,region,:,4]+=(power[:,None]*curve).sum(axis=0)
                hist=empirical_conditional_curve(samples["historical"],np.ones(len(active)),elapsed)
                basis[day-40,region,:,0]+=(power[:,None]*hist).sum(axis=0)
                for k,name in enumerate(["declaration_ridge","extra_trees","physical"],start=1):
                    scale=manifests[name].loc[a_ids,"predicted_runtime_seconds"].to_numpy()
                    curve=empirical_conditional_curve(samples[name],scale,elapsed)
                    basis[day-40,region,:,k]+=(power[:,None]*curve).sum(axis=0)
                basis[day-40,region,:,5]+=power.sum()
            if not len(pending):continue
            # Reserve currently active resources using only signed bounds.
            upper=contract.loc[a_ids,"runtime_upper_slots"].to_numpy()*900
            active_reserve=np.where(upper>0,np.maximum(1.,upper-obs.elapsed_seconds[active]),7200.)
            active_reserve=np.minimum(active_reserve,7200.)
            pp_upper=contract.loc[p_ids,"runtime_upper_slots"].to_numpy()*900
            pending_reserve=np.where(pp_upper>0,np.minimum(pp_upper,7200.),7200.)
            release=np.maximum(0.,contract.loc[p_ids,"time_submit"].to_numpy()-cfg.origin_seconds-day*86400-64*900)
            all_release=np.r_[np.zeros(len(active)),release]
            all_duration=np.r_[active_reserve,pending_reserve]
            all_gpu=np.r_[contract.loc[a_ids,"requested_gpus"].to_numpy(),contract.loc[p_ids,"requested_gpus"].to_numpy()].astype(int)
            all_ids=np.r_[-np.arange(1,len(active)+1),p_ids]
            dispatch=fcfs_schedule(all_release,all_duration,all_gpu,all_ids,224)[len(active):]
            p_index=manifest.index.get_indexer(p_ids)
            pending_power={k:pending_cube[p_index,k,:] for k in range(6)}
            gpu=contract.loc[p_ids,"requested_gpus"].to_numpy()
            for k,power_curve in pending_power.items():
                ss=(dispatch[:,None]+np.arange(8)[None,:]*900).reshape(-1)
                ee=(power_curve*gpu[:,None]*900/3.6e9).reshape(-1)
                basis[day-40,region,:,k]+=slot_profile(ss,np.full(len(ss),900.),ee,slots=8)
    pd.DataFrame(fit_rows).to_csv(out/"fit_availability_audit.csv",index=False)
    pd.DataFrame(observation_rows).to_csv(out/"gate_observations.csv",index=False)
    single=fit_reference_weights(basis[:16],truth[:16],meter[:16]);fits={"SingleProjection":single}
    for factor in protocol["risk_factors"]:
        mean=single["calibration_mean_false_mwh"]*factor;tail=single["calibration_tail_false_mwh"]*factor
        fits[f"TotalOnly_{factor}"]=fit_reference_weights(basis[:16],truth[:16],meter[:16],total_budget=mean)
        fits[f"Joint_{factor}"]=fit_reference_weights(basis[:16],truth[:16],meter[:16],total_budget=mean,tail_budget=tail)
    rank=int(np.linalg.matrix_rank(basis[:16].reshape(-1,len(names))))
    (out/"frozen_risk_weights.json").write_text(json.dumps({"basis_names":names,"candidate_rank":rank,"fits":fits,
        "zero_anchor_interpretation":"statistical reference only; no claim of completed-work feasibility"},indent=2)+"\n")
    # The same shared placement makes the aggregate mixture exactly linear at
    # job level. This export is a forecast interface, never replacement work.
    export=manifest.reset_index()[["id_job","day","fit_gate_day","requested_gpus","runtime_upper_slots"]].copy()
    export["covers_declared_runtime"]=export.runtime_upper_slots.between(1,8)
    for label,curve in [("core",pending_cube[:,4,:]),
                        ("joint",np.tensordot(pending_cube,np.array(fits["Joint_0.75"]["weights"]),axes=([1],[0])))]:
        mw=curve*export.requested_gpus.to_numpy()[:,None]/1e6
        for slot in range(8):export[f"{label}_power_mw_{slot}"]=mw[:,slot]
        export[f"{label}_energy_first2h_mwh"]=mw.sum(axis=1)*.25
    export.to_csv(out/"pending_job_curves.csv",index=False)
    val_ids=pd.read_csv(source/"calibration_profiles_jobs.csv").id_job
    export[export.id_job.isin(val_ids)].to_csv(out/"calibration_pending_job_curves.csv",index=False)
    (out/"curve_interface.json").write_text(json.dumps({"file":"pending_job_curves.csv","units":"MW job total; eight15-minute bins after job start",
        "semantics":"Conditional expected GPU load for pending jobs. Actual job work/runtime stays in the independent execution model and scoring labels.",
        "core":"ConditionalWorkCurve", "joint":"exact job-level projection of Joint_0.75 weights", "protocol_sha256":source_sha256(pp),
        "curve_sha256":source_sha256(out/"pending_job_curves.csv"),"calibration_curve_sha256":source_sha256(out/"calibration_pending_job_curves.csv")},indent=2)+"\n")
    forecasts={name:basis[...,k] for k,name in enumerate(names[:-1])}
    forecasts.update({name:np.tensordot(basis,np.array(fit["weights"]),axes=([-1],[0])) for name,fit in fits.items()})
    rows=[];summary=[]
    for method,forecast in forecasts.items():
        for i,day in enumerate(range(40,125)):
            metric=credit_metrics(forecast[i],truth[i],meter[i]);metric.update({"method":method,"day":day,"split":"validation" if day<56 else "evaluation_retrospective" if day<121 else "extension_retrospective"});rows.append(metric)
    daily=pd.DataFrame(rows);daily.to_csv(out/"daily_metrics.csv",index=False)
    for split,lo,hi in [("validation",40,56),("evaluation_retrospective",56,121),("extension_retrospective",121,125)]:
        index=np.arange(lo-40,hi-40)
        for method,forecast in forecasts.items():
            m=credit_metrics(forecast[index],truth[index],meter[index]);values=daily[(daily.method==method)&(daily.split==split)]
            summary.append({"method":method,"split":split,"days":len(index),"nrmse":m["nrmse"],"mean_false_credit_mwh":values.false_credit_mwh.mean(),
                            "tail90_false_credit_mwh":tail_mean(values.false_credit_mwh.to_numpy()),"mean_under_credit_mwh":values.under_credit_mwh.mean(),
                            "f1":m["f1"],"precision":m["precision"],"recall":m["recall"],"mean_paid_credit_mwh":values.paid_credit_mwh.mean(),
                            "mean_true_response_mwh":values.true_response_mwh.mean(),"defined_f1_days":int((values.zero_credit_pair==0).sum()),"zero_credit_days":int(values.zero_credit_pair.sum())})
    pd.DataFrame(summary).to_csv(out/"summary_metrics.csv",index=False)
    paired_bootstrap_intervals(daily,"Joint_0.75",["HistoricalState","DeclarationRidgeState","ExtraTreesState","PhysicalHGBState","ConditionalWorkCurve","MeterPersistence","SingleProjection","TotalOnly_0.75"]).to_csv(out/"paired_confidence_intervals.csv",index=False)
    np.savez_compressed(out/"state_conditioned_profiles.npz",days=np.arange(40,125),no_event_truth=truth,event_meter=meter,basis_profiles=basis,basis_names=np.array(names),
                        **{name.replace(".","p"):value for name,value in forecasts.items()})
    (out/"run.json").write_text(json.dumps({"elapsed_seconds":time.perf_counter()-started,"cpu_threads":1,"protocol_sha256":source_sha256(pp),
        "identical_outcomes_to_paired_v3":bool(np.array_equal(truth,original["no_event_truth"][:,:,64:72]) and np.array_equal(meter,original["event_meter"][:,:,64:72])),
        "candidate_rank":rank,"all_realized_future_durations_confined_to_sensor_emulator_and_scoring":True},indent=2)+"\n")
    print(pd.DataFrame(summary).query("split=='evaluation_retrospective'").to_string(index=False),flush=True)
    print(f"[100%] state-conditioned v4 complete ({time.perf_counter()-started:.1f}s)",flush=True)


if __name__=="__main__":main()
