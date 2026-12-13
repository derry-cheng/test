#!/usr/bin/env python3
"""Independent 15-minute reconstruction and measured-shape electrical replay."""
from common import *
import numpy as np,pandas as pd,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from aicdr.contract_v2.metering import interval_profile_w
from aicdr.metering_bounds import interval_energy_wh
R=O/'measured_replay';R.mkdir(exist_ok=True)
PROFILE_ROOT=P/'results/revision_r5/meter_envelopes'
D=P/'data/external/surf_lisa_sample'

def prepare():
    started=time.perf_counter();old=pd.read_csv(P/'results/revision_20261209/metering/job_ledger.csv')
    good=old[old.eligibility.eq('complete')].copy()
    cols=['node','timestamp','node_power_usage','nvidia_gpu_power_usage_milliwatts_sum']
    power=pd.concat([pd.read_parquet(f,columns=cols) for f in sorted(D.glob('power_shard*.parquet'))],ignore_index=True)
    power['time_s']=pd.to_datetime(power.timestamp,utc=True).astype('int64').to_numpy()/1e9
    power=power.sort_values(['node','time_s']).drop_duplicates(['node','time_s'])
    hist={n:(g.time_s.to_numpy(),g.node_power_usage.to_numpy(),g.nvidia_gpu_power_usage_milliwatts_sum.to_numpy()/1000) for n,g in power.groupby('node')}
    (R/'profiles').mkdir(exist_ok=True);records=[];gpu=[];max_parity=0.
    for r in good.to_dict('records'):
        t,pn,pg=hist[r['node']];p=pg if r['boundary']=='gpu' else pn
        left=pd.Timestamp(r['start_utc']).timestamp();right=pd.Timestamp(r['end_utc']).timestamp()
        measured,energy=interval_profile_w(t,p,left,right)
        whole=interval_energy_wh(t,p,left,right);last=interval_energy_wh(t,p,right-3600,right)*(right-left)/3600
        max_parity=max(max_parity,abs(energy.sum()-whole))
        variants={'full_job_flat':np.full(len(measured),whole/(len(measured)*.25)), 'last_hour_flat':np.full(len(measured),last/(len(measured)*.25))}
        tag=f"{r['job_id']}_{r['node']}_{r['boundary']}"
        np.savez_compressed(R/'profiles'/f'{tag}.npz',measured_w=measured,**{k+'_w':v for k,v in variants.items()},start_seconds=left,end_seconds=right,measured_wh=whole)
        if r['boundary']=='gpu':gpu.append(dict(tag=tag,job_id=int(r['job_id']),node=r['node'],duration_hours=r['duration_hours']))
        for name,pred in variants.items():
            err=pred-measured
            records.append(dict(job_id=int(r['job_id']),node=r['node'],boundary=r['boundary'],gpu_node=bool(r['gpu_node']),method=name,duration_hours=r['duration_hours'],slots=len(measured),measured_wh=whole,predicted_wh=float(pred.sum()*.25),interval_absolute_wh=float(abs(err).sum()*.25),interval_under_wh=float(np.maximum(-err,0).sum()*.25),interval_over_wh=float(np.maximum(err,0).sum()*.25),squared_power_error_w2=float((err**2).sum()),peak_measured_w=float(measured.max()),peak_reconstructed_w=float(pred.max()),max_ramp_error_w=float(abs(np.diff(np.r_[0,pred,0])-np.diff(np.r_[0,measured,0])).max())))
    frame=pd.DataFrame(records);frame.to_csv(R/'job_interval_metrics.csv',index=False);summary=[]
    for key,g in frame.groupby(['boundary','gpu_node','method']):
        summary.append(dict(boundary=key[0],gpu_node=key[1],method=key[2],jobs=len(g),slots=int(g.slots.sum()),energy_weighted_interval_error_percent=float(100*g.interval_absolute_wh.sum()/g.measured_wh.sum()),energy_weighted_under_percent=float(100*g.interval_under_wh.sum()/g.measured_wh.sum()),rmse_w=float(np.sqrt(g.squared_power_error_w2.sum()/g.slots.sum())),median_peak_ratio=float((g.peak_reconstructed_w/g.peak_measured_w).median()),p95_ramp_error_w=float(g.max_ramp_error_w.quantile(.95))))
    pd.DataFrame(summary).to_csv(R/'summary.csv',index=False)
    dump(R/'protocol_frozen.json',dict(complete_boundary_records=len(good),gpu_jobs=gpu,full_census_sha256=sha(P/'results/revision_20261209/metering/job_ledger.csv'),source_files={str(f.relative_to(P)):sha(f) for f in D.glob('power_shard*.parquet')},interval_seconds=900,max_gap_seconds=120,partial_bin='zero after scheduler end; full-slot averaging',network_scale=10000,network_case='case9',network_topologies=[-1],network_regime='nominal',event_slots=8,response='move the same measured age-profile from site0 to site1 with an eight-slot delay',counterfactual_scope='measured-profile replay, not an observed field DR intervention',all_28_gpu_jobs_retained=True,maximum_integral_parity_wh=max_parity,elapsed_seconds=time.perf_counter()-started,source_sha256=sha(__file__)))
    print(pd.DataFrame(summary).to_string(index=False),flush=True)


def electrical(spec):
    from network import FrozenNetwork
    from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
    from aicdr.revision.causal_ac import verify_trajectory
    tag=spec['tag'];z=np.load(PROFILE_ROOT/'profiles'/'gpu'/spec['node']/f'{tag}.npz');profiles=[z['measured_w'],z['full_job_flat_w'],z['last_hour_flat_w']]
    names=['measured','full_job_flat','last_hour_flat'];nt=len(profiles[0])+8
    event=np.zeros(nt,bool);event[:8]=True;net=FrozenNetwork(event,branch_rating_factor=1.)
    ref=np.zeros((3,4,nt));ev=np.zeros_like(ref)
    for s,p in enumerate(profiles):ref[s,0,:len(p)]=p*.01;ev[s,1,8:8+len(p)]=p*.01
    started=time.perf_counter();oracle=CertifiedACContractOracle(net,ref,topologies=[-1],power_factor=.95,ramp_fraction_per_slot=.12)
    records=[];arrays={}
    for s,name in enumerate(names):
        v=oracle.scenario_trajectory(ev[s],s);rp=oracle.reference_paths[s][-1];ep=v['ac_paths'][-1]
        for kind,path in [('reference',rp),('event',ep)]:
            for field,val in path['witness'].items():arrays[f'{name}_{kind}_{field}']=val
            for field in ['loads','initial','terminal','ramp_rates']:arrays[f'{name}_{kind}_{field}']=path[field]
        records.append(dict(**spec,method=name,slots=nt,local_delivery_mwh=float(ref[s,0,:8].sum()*.25),whole_job_energy_mwh=float(ref[s].sum()*.25),conservative_saving_usd=float(-v['upper']),reference_lower_cost_usd=float(rp['lower']),event_feasible_cost_usd=float(ep['cost_upper']),complete_electrical_pass=bool(v['ac_policy_feasible']),maximum_nodal_residual_mva=float(ep['metrics']['maximum_nodal_residual_mva']),maximum_dc_network_residual=float(v['max_network_residual']),maximum_event_generation_change_mw=float(np.abs(np.diff(np.vstack([ep['initial'],ep['witness']['pg'],ep['terminal']]),axis=0)).max()),seconds=time.perf_counter()-started))
    (R/'electrical').mkdir(exist_ok=True);np.savez_compressed(R/'electrical'/f'{tag}.npz',**arrays)
    dump(R/'electrical'/f'{tag}.json',records)
    return tag,time.perf_counter()-started


def run_electrical():
    cfg=json.loads((R/'protocol_frozen.json').read_text());todo=[x for x in cfg['gpu_jobs'] if not (R/'electrical'/f"{x['tag']}.json").exists()];done=28-len(todo)
    with ProcessPoolExecutor(max_workers=2) as ex:
        fs=[ex.submit(electrical,x) for x in todo]
        for f in as_completed(fs):
            tag,seconds=f.result();done+=1;print('measured electrical',done,'/28',round(100*done/28,1),'%',tag,round(seconds,2),'s',flush=True)
    records=[]
    for spec in cfg['gpu_jobs']:records.extend(json.loads((R/'electrical'/f"{spec['tag']}.json").read_text()))
    df=pd.DataFrame(records);df.to_csv(R/'electrical_metrics.csv',index=False)
    base=df[df.method.eq('measured')].set_index('job_id');paired=[]
    for method,g in df[df.method.ne('measured')].groupby('method'):
        g=g.set_index('job_id').loc[base.index]
        paired.append(dict(method=method,jobs=len(g),complete_electrical_paths=int(g.complete_electrical_pass.sum()),energy_difference_mwh=float((g.local_delivery_mwh-base.local_delivery_mwh).sum()),median_absolute_delivery_error_percent=float(100*((g.local_delivery_mwh-base.local_delivery_mwh).abs()/base.local_delivery_mwh).median()),sum_conservative_savings_usd=float(g.conservative_saving_usd.sum()),measured_sum_conservative_savings_usd=float(base.conservative_saving_usd.sum()),sum_absolute_savings_error_usd=float((g.conservative_saving_usd-base.conservative_saving_usd).abs().sum()),maximum_nodal_residual_mva=float(g.maximum_nodal_residual_mva.max())))
    pd.DataFrame(paired).to_csv(R/'electrical_summary.csv',index=False);print(pd.DataFrame(paired).to_string(index=False),flush=True)

if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('stage',choices=['prepare','electrical','all']);args=a.parse_args()
    if args.stage in ('prepare','all'):prepare()
    if args.stage in ('electrical','all'):run_electrical()
