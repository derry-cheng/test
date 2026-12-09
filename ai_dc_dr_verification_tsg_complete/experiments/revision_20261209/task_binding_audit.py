#!/usr/bin/env python3
"""Independent algebraic task-to-electricity and settlement reconstruction.

No optimizer or production schedule replay is called. All commitment rows are
retained; missing realized labels retain their recorded unavailable status.
"""
from __future__ import annotations
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'): os.environ[k]='1'
from pathlib import Path
import argparse, hashlib, json, time
import numpy as np
import pandas as pd
from pypower.case9 import case9
P=Path(__file__).resolve().parents[2]
BASE=P/'results/revision_20261208_r2/contracts'
OUT=P/'results/revision_20261209/task_binding'
TOPOLOGIES=(-1,1,2,4,5,7,8)

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def blocks(starts, sites, lengths, values, nt):
    out=np.zeros((4,nt),float)
    for start,site,length,value in zip(starts,sites,lengths,values):
        start,site,length=int(start),int(site),int(length)
        if not 0<=site<4 or start<0 or length<0 or start+length>nt:
            raise ArithmeticError('Task block outside declared site/horizon')
        out[site,start:start+length]+=value
    return out

def nodal(profile,event):
    native=case9()['bus'];factor=np.where(event,.8,.5)
    p=native[:,2,None]*factor; q=native[:,3,None]*factor
    buses=np.array([4,5,7,8]);np.add.at(p,buses,profile)
    np.add.at(q,buses,profile*np.tan(np.arccos(.95)))
    return np.c_[p.T,q.T]

def load_binding(path,expected,cache):
    h=hashlib.sha256(expected.tobytes()).hexdigest();key=(str(path),h)
    if key not in cache:
        with np.load(path) as w:
            cache[key]=max(float(np.max(abs(w[('intact' if t==-1 else f'outage{t}')+'_loads']-expected))) for t in TOPOLOGIES)
    return cache[key]

def main(include_market=False):
    begin=time.perf_counter();OUT.mkdir(parents=True,exist_ok=True)
    old=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
    labels_path=P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'
    labels=pd.read_csv(labels_path).set_index('id_job',verify_integrity=True)
    folders=[BASE/'scored_cells']
    if include_market:
        extra=P/'results/revision_20261209/market_closure/scored_cells'
        if len(list(extra.glob('*.json')))!=520:raise ValueError('All 520 closed market controls required')
        folders.append(extra)
    rows=[dict(r,source_cell=f.name) for folder in folders for f in sorted(folder.glob('*.json')) for r in json.loads(f.read_text())['rows'] if not (include_market and folder==folders[0] and r['method']=='DCMarketSpatial')]
    plans={};cache={};records=[];errors=[];inputs={}
    for ri,r in enumerate(rows):
        if not r.get('commit_pre'):continue
        name=r['plan_path']
        if name not in plans:
            plans[name]={k:v for k,v in np.load(P/name).items()}
        z=plans[name];n=len(z['origin']);nt=len(z['event']);scale=r['physical_replication_factor']
        inp=BASE/'inputs'/f"n{r['target_jobs']}_day{r['day']}.npz"
        if str(inp) not in inputs:inputs[str(inp)]=(sha(inp),dict(np.load(inp)))
        ih,iz=inputs[str(inp)]
        assert ih==r['input_sha256'] and sha(P/name)==r['plan_sha256']
        for field in ('job_ids','origin','requested_gpus','reservation','deadline','raw_limit_seconds','runtime','power','reference_profiles','event','anchor','basis','baseline_Pooled','baseline_Joint'):
            np.testing.assert_array_equal(z[field],iz[field],err_msg='Frozen task field changed: '+field)
        if n!=len(set(z['job_ids'].tolist())):raise ArithmeticError('Duplicate task identity')
        variants=[v for v in ('Joint','Pooled') if np.array_equal(z['estimated_baseline'],z['baseline_'+v])]
        if not variants:raise ArithmeticError('Baseline differs from frozen candidate')
        starts=z['starts'];dest=z['destinations'];origin=z['origin'];event=z['event']
        participants=np.ones(4,bool) if r['service_scope']=='aggregate' else np.array([1,0,0,0],bool)
        np.testing.assert_array_equal(participants,z['participants'])
        mask=participants[:,None]&event[None,:]
        deadline=bool(np.all(starts+z['reservation']<=z['deadline']))
        runtimes=bool(np.all(z['runtime']<=z['reservation'][None,:]))
        occupancy=blocks(starts,dest,z['reservation'],z['requested_gpus'],nt)
        gpu=float(np.maximum(occupancy-z['gpu_capacity'][:,None],0).max())
        delay=np.asarray(old['transfer_delay_slots']) if r['data_domain']=='input_transfer' else np.zeros((4,4),int)
        volume=z['requested_gpus']*old['transfer_mib_per_gpu'] if r['data_domain']=='input_transfer' else np.zeros(n)
        transfer=np.zeros((4,4,nt));transfer_ok=True
        for j,(s,d,t) in enumerate(zip(origin,dest,starts)):
            lag=int(delay[s,d]);transfer_ok &= bool(t>=lag)
            if s!=d and volume[j]>0:
                if lag<=0:transfer_ok=False
                else:transfer[s,d,t-lag:t]+=volume[j]/lag
        bandwidth=float(np.maximum(transfer-old['link_mib_per_slot'],0).max())
        cost=float(np.dot(starts,z['requested_gpus'])*old['waiting_cost_per_native_gpu_slot_usd']*scale+volume[origin!=dest].sum()*old['migration_cost_per_mib_usd']*scale)
        cost_error=max(abs(cost-r['resource_cost_usd']),abs(cost-float(z['resource_cost_usd'])))
        reconstruction=0.;energy=0.;loads_error=0.;max_power=0.;false=[];q=[];payment=[]
        for s,(rt,pw) in enumerate(zip(z['runtime'],z['power'])):
            b=blocks(np.zeros(n,int),origin,rt,pw,nt);m=blocks(starts,dest,rt,pw,nt)
            reconstruction=max(reconstruction,float(abs(m-z['returned_profiles_mw'][s]).max()),float(abs(b-z['reference_profiles'][s]).max()))
            energy=max(energy,float(abs(b.sum()-m.sum())*.25))
            max_power=max(max_power,float(np.maximum(m-z['gpu_capacity'][:,None]*.0003*scale,0).max()))
            claimed=np.maximum(z['estimated_baseline']-m,0);true=np.maximum(b-m,0)
            false.append(float(np.maximum(claimed-true,0)[mask].sum()*.25));q.append(float((b-m)[mask].sum()*.25))
            ceiling=np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0))
            payment.append(float(np.maximum(ceiling-m,0)[mask].sum()*.25))
            witnesses=r.get('electrical_witnesses',[])
            if len(witnesses)!=len(z['runtime']):raise ArithmeticError('Planning electrical scenario missing')
            loads_error=max(loads_error,load_binding(P/witnesses[s]['path'],nodal(m,event),cache))
        k=int(np.ceil(.25*len(false)));risk_mean=float(np.mean(false));risk_tail=float(np.mean(sorted(false,reverse=True)[:k]))
        acc=float(((z['reference_profiles'][:,:,event]-z['estimated_baseline'][None,:,event])**2).mean())
        residual=max(0.,risk_mean-r['mean_risk_budget_mwh'],risk_tail-r['tail_risk_budget_mwh'],acc-r['accuracy_budget_mw2'],r['offered_quantity_mwh']-min(q),r['offered_quantity_mwh']-min(payment))
        plan_pass=bool(deadline and runtimes and transfer_ok and max(gpu,bandwidth,cost_error,reconstruction,energy,loads_error,max_power,residual)<2e-6)
        result=dict(source_cell=r['source_cell'],method=r['method'],plan_path=name,plan_sha256=r['plan_sha256'],actual_jobs=n,scenarios=len(false),baseline_candidates='|'.join(variants),migrated_jobs=int(np.count_nonzero(origin!=dest)),planning_pass=plan_pass,maximum_profile_error_mw=reconstruction,maximum_energy_residual_mwh=energy,maximum_electrical_load_binding_error_mva=loads_error,resource_cost_error_usd=cost_error,maximum_planning_residual=residual,zero_migration_fixed_domain_valid=bool(plan_pass and np.array_equal(origin,dest)),realized_checked=False)
        if r.get('realized_score_available'):
            y=labels.loc[z['job_ids']];rt=y.actual_runtime_slots.to_numpy(int);pw=y.actual_power_mw.to_numpy()*scale;seconds=y.actual_runtime_seconds.to_numpy()
            b=blocks(np.zeros(n,int),origin,rt,pw,nt);m=blocks(starts,dest,rt,pw,nt)
            ceiling=np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0));credit=np.maximum(ceiling-m,0);total=float(credit[mask].sum()*.25)
            paid=min(r['offered_quantity_mwh'],total);alpha=0. if total<=0 else paid/total
            excess=float(np.maximum(alpha*credit-np.maximum(b-m,0),0)[mask].sum()*.25)
            physical=float((b-m)[mask].sum()*.25);mse=float(((z['estimated_baseline']-b)[:,event]**2).mean())
            occ=blocks(starts,dest,rt,z['requested_gpus'],nt)
            physical_pass=bool(np.all(seconds<=z['raw_limit_seconds']+60+1e-8) and np.all(starts*900+seconds<=z['deadline']*900+1e-8) and np.all(occ<=z['gpu_capacity'][:,None]+1e-8) and np.all(m<=z['gpu_capacity'][:,None]*.0003*scale+1e-8) and transfer_ok and bandwidth<=1e-8 and physical>=r['offered_quantity_mwh']-1e-7)
            metrics=dict(realized_signed_response_mwh=physical,realized_paid_mwh=paid,realized_pay_excess_mwh=excess,realized_mse_mw2=mse,full_cycle_energy_residual_mwh=float(abs(b.sum()-m.sum())*.25),realized_migrated_energy_mwh=float(np.sum(rt[origin!=dest]*pw[origin!=dest])*.25))
            err=max(abs(v-r[key]) for key,v in metrics.items());score_pass=err<2e-6 and physical_pass==r['physical_service_delivered']
            for key,profile in [('realized_ac_path',m),('realized_reference_ac_path',b)]:
                if r.get(key):loads_error=max(loads_error,load_binding(P/r[key],nodal(profile,event),cache))
            settled=bool(physical_pass and paid>=r['offered_quantity_mwh']-1e-7 and mse<=r['accuracy_budget_mw2']+1e-9 and r.get('realized_electrical_pass',False) and r.get('realized_net_margin_usd',-np.inf)>0)
            score_pass=score_pass and settled==r['settled'] and loads_error<2e-6
            result.update(realized_checked=True,realized_pass=bool(score_pass),maximum_realized_metric_error=err,maximum_electrical_load_binding_error_mva=loads_error)
            if not score_pass:errors.append(r['source_cell']+' '+r['method']+' realized')
        if not plan_pass:errors.append(r['source_cell']+' '+r['method']+' planning')
        records.append(result)
        if len(records)%200==0: print('Algebraic commitment bindings',len(records),flush=True)
    df=pd.DataFrame(records);df.to_csv(OUT/'task_network_bindings.csv',index=False)
    summary=dict(offers=len(rows),commitments=len(records),unique_plan_files=len(plans),realized_records_checked=int(df.realized_checked.sum()),planning_scenarios_reconstructed=int(df.scenarios.sum()),unique_load_path_bindings=len(cache),zero_migration_commitments=int(df.zero_migration_fixed_domain_valid.sum()),maximum_profile_error_mw=float(df.maximum_profile_error_mw.max()),maximum_electrical_load_binding_error_mva=float(df.maximum_electrical_load_binding_error_mva.max()),maximum_realized_metric_error=float(df.maximum_realized_metric_error.max()),error_count=len(errors),errors=errors,include_market=include_market,elapsed_seconds=time.perf_counter()-begin,source_sha256=sha(__file__),labels_sha256=sha(labels_path),independent_optimizer_free_reconstruction=True)
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2),flush=True)
    if errors:raise ArithmeticError('Independent task-to-settlement binding failed')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--include-market',action='store_true');main(ap.parse_args().include_market)
