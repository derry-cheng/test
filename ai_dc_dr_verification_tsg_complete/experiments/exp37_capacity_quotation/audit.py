"""Independent numeric reconstruction and capacity witness rerun."""
from __future__ import annotations
import importlib.util
import json
import os
from pathlib import Path
import sys
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'code/src'),str(ROOT/'vendor')]
spec=importlib.util.spec_from_file_location('quotation_runner',HERE/'run.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
import numpy as np
import pandas as pd
from aicdr.spatial_contract import solve_spatial_contract


def independent_profile(starts,destinations,runtime,power,nt,nr=4):
    t=np.arange(nt)[None,:]
    occupied=(t>=np.asarray(starts)[:,None])&(t<(np.asarray(starts)+runtime)[:,None])
    return np.stack([(occupied*power[:,None]*(destinations==d)[:,None]).sum(axis=0) for d in range(nr)])


def main():
    out=HERE/'results/independent_audit';out.mkdir(parents=True,exist_ok=True)
    (out/'capacity_witnesses').mkdir(exist_ok=True)
    protocol=json.loads((HERE/'protocol.json').read_text())
    capacity_checks=[];errors=[];profile_count=0;max_profile=0.;max_energy=0.;max_risk=0.;max_resource=0.
    frozen_capacity_count=0;max_frozen_capacity_error=0.
    for suite in protocol['source_suites']:
        src,cfg,budget,alljobs,curves,scenarios=runner.inputs(suite)
        folder=HERE/'results'/suite
        frozen=json.loads((folder/'decisions_frozen.json').read_text())
        if runner.sha(folder/'planning_results.csv') != frozen['planning_results_sha256']:
            errors.append(f'{suite}: planning hash mismatch')
        if runner.sha(folder/'capacity_results.csv') != frozen['capacity_results_sha256']:
            errors.append(f'{suite}: capacity hash mismatch')
        plans=pd.read_csv(folder/'planning_results.csv').set_index('cell')
        capacity=pd.read_csv(folder/'capacity_results.csv')
        for path in (folder/'capacity_trajectories').glob('*.npz'):
            frozen_capacity_count+=1
            if runner.sha(path)!=frozen['capacity_trajectory_hashes'][path.name]:
                errors.append(f'{suite}/{path.name}: capacity trajectory hash mismatch')
            z=np.load(path);nt=len(z['event_mask']);event=z['event_mask']
            reconstructed=np.stack([independent_profile(z['starts'],z['destinations'],r,p,nt)
                                   for r,p in zip(z['runtime_scenarios'],z['power_scenarios_mw'])])
            q=float(((z['baseline_scenarios_mw']-reconstructed)[:,:,event].sum(axis=(1,2))*.25).min())
            residual=max(float(abs(reconstructed-z['returned_profiles_mw']).max()),
                         abs(q-float(z['robust_response_mwh'])),abs(q-float(z['response_upper_bound_mwh'])))
            max_frozen_capacity_error=max(max_frozen_capacity_error,residual)
            if residual>1e-7:
                errors.append(f'{suite}/{path.name}: frozen capacity witness mismatch')
        for path in (folder/'trajectories').glob('*.npz'):
            if path.stem.endswith('_realized'):
                continue
            if runner.sha(path)!=frozen['trajectory_hashes'][path.name]:
                errors.append(f'{suite}/{path.name}: trajectory hash mismatch')
            z=np.load(path);row=plans.loc[path.stem];profile_count+=1
            nt=len(z['event_mask']);event=z['event_mask'];risk=[]
            for s,(runtime,power) in enumerate(zip(z['runtime_scenarios'],z['power_scenarios_mw'])):
                p=independent_profile(z['starts'],z['destinations'],runtime,power,nt)
                max_profile=max(max_profile,float(abs(p-z['returned_profiles_mw'][s]).max()))
                max_energy=max(max_energy,abs(float(p.sum()*.25)-float((runtime*power).sum()*.25)))
                qhat=np.maximum(z['estimated_baseline_mw'][:,event]-p[:,event],0.)
                q0=np.maximum(z['baseline_scenarios_mw'][s][:,event]-p[:,event],0.)
                risk.append(float(np.maximum(qhat-q0,0.).sum()*.25))
            max_risk=max(max_risk,abs(float(np.mean(risk))-row.planned_mean_false_credit_mwh),
                         abs(float(np.sort(risk)[-2:].mean())-row.planned_tail_false_credit_mwh))
            resource=independent_profile(z['starts'],z['destinations'],z['reservation_runtime'],z['requested_gpus'],nt)
            max_resource=max(max_resource,float(np.maximum(resource-z['gpu_capacity'][:,None],0.).max()))
        for _,cr in capacity[capacity.solver_called.eq(True)].iterrows():
            jobs=alljobs[alljobs.cohort_day==cr.day].reset_index(drop=True)
            gate=int(jobs.gate_slot.iloc[0]);deadline=jobs.deadline_slot.to_numpy(int)-gate;nt=int(deadline.max())
            event=np.arange(nt)<8;origin=jobs.region.to_numpy(int);gpus=jobs.requested_gpus.to_numpy(float)
            reserve=jobs.allocation_runtime_slots.to_numpy(int);k=cfg['benchmark_replication_factor']
            runtime,power=runner.scenario_arrays(jobs,scenarios,cfg)
            refs=np.stack([independent_profile(np.zeros(len(jobs),int),origin,r,p,nt) for r,p in zip(runtime,power)])
            estimate=runner.curve_baseline(jobs,curves,cfg['estimator'],nt,k)
            anchor=runner.curve_baseline(jobs,curves,'core',nt,k)
            energy=float(anchor[:,event].sum()*.25)
            regime=next(r for r in cfg['regimes'] if r['name']==cr.regime)
            network=runner.FrozenNetwork(event,branch_rating_factor=regime['branch_rating_factor'],
                background_event=cfg['network_background_load_event_factor'],background_recovery=cfg['network_background_load_recovery_factor'],
                site_buses=cfg['network_site_bus_internal_indices'])
            matrix,limits,cost=network.affine_rows()
            reference_gpu=independent_profile(np.zeros(len(jobs),int),origin,reserve,gpus,nt)
            cap=np.maximum(1.,np.ceil(reference_gpu.max(axis=1)*regime['gpu_capacity_factor']))
            result=solve_spatial_contract(np.zeros(len(jobs),int),deadline,runtime,origin,gpus,power,cost,cap,
                reservation_runtime_slots=reserve,transfer_delay_slots=cfg['transfer_delay_slots'],
                transfer_size_mib=gpus*cfg['transfer_mib_per_gpu'],link_capacity_mib=np.full((4,4),cfg['link_mib_per_slot']),
                power_capacity_mw=cap*.0003*k,baseline_scenarios_mw=refs,estimated_baseline_mw=estimate,event_mask=event,
                tail_level=cfg['risk_tail_level'],network_matrix=matrix,network_limits=limits,
                waiting_cost_per_gpu_slot=cfg['waiting_cost_per_native_gpu_slot_usd']*k,
                migration_cost_per_mib=cfg['migration_cost_per_mib_usd']*k,time_limit=60.,maximize_response=True,
                mean_false_credit_budget_mwh=budget['mean_rate']*energy,tail_false_credit_budget_mwh=budget['tail_rate']*energy,
                allowed_sites=np.eye(4,dtype=bool)[origin] if cr.method=='temporal_risk' else None)
            record=dict(suite=suite,day=int(cr.day),regime=cr.regime,method=cr.method,status=result.status,
                        original_status=int(cr.status),same_status=result.status==cr.status,
                        response_mwh=result.robust_response_mwh,response_upper_bound_mwh=result.response_upper_bound_mwh)
            if not record['same_status']:
                errors.append(f'{suite}/{cr.day}/{cr.regime}/{cr.method}: changed solver status')
            if result.success:
                profiles=np.stack([independent_profile(result.starts,result.destinations,r,p,nt) for r,p in zip(runtime,power)])
                q=float(((refs-profiles)[:,:,event].sum(axis=(1,2))*.25).min())
                difference=max(abs(q-result.robust_response_mwh),abs(q-float(cr.robust_response_mwh)),
                               abs(q-result.response_upper_bound_mwh))
                record.update(independently_reconstructed_response_mwh=q,capacity_certificate_error_mwh=difference)
                if difference>1e-7:
                    errors.append(f'{suite}/{cr.day}/{cr.regime}/{cr.method}: capacity certificate mismatch')
                witness=out/'capacity_witnesses'/f'{suite}_day{int(cr.day)}_{cr.regime}_{cr.method}.npz'
                np.savez_compressed(witness,job_ids=jobs.id_job.to_numpy(),starts=result.starts,destinations=result.destinations,
                    runtimes=runtime,powers=power,baseline_scenarios_mw=refs,returned_profiles_mw=profiles,
                    deadline=deadline,reservation=reserve,gpu_capacity=cap,event_mask=event)
                record['witness_sha256']=runner.sha(witness)
            capacity_checks.append(record)
    pd.DataFrame(capacity_checks).to_csv(out/'capacity_rerun_checks.csv',index=False)
    labels=pd.read_csv(ROOT/'experiments/exp34_independent_verification/results/online_v3/calibration_profiles_jobs.csv')
    freeze_time=21193772+56*86400
    summary=dict(capacity_reruns=len(capacity_checks),saved_capacity_witnesses=sum('witness_sha256' in r for r in capacity_checks),
        frozen_capacity_witnesses_verified=frozen_capacity_count,maximum_frozen_capacity_certificate_error=max_frozen_capacity_error,
        original_offer_trajectories_reconstructed=profile_count,maximum_profile_residual_mw=max_profile,
        maximum_energy_residual_mwh=max_energy,maximum_false_credit_residual_mwh=max_risk,
        maximum_resource_capacity_violation=max_resource,
        validation_labels=len(labels),validation_gate_seconds=freeze_time,
        latest_validation_completion_seconds=int(labels.time_end.max()),postfreeze_validation_labels=int((labels.time_end>freeze_time).sum()),
        errors=errors,passed=not errors and max_profile<1e-10 and max_energy<1e-10 and max_risk<1e-10 and max_resource<1e-10)
    runner.dump(out/'summary.json',summary);print(json.dumps(summary,indent=2))
    if not summary['passed']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
