#!/usr/bin/env python3
"""Matched risk mechanisms with frozen full-method procurement quantities."""
from __future__ import annotations
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','HIGHS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,importlib.util,time,shutil
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent;O=P/'results/exp50_matched_mechanisms';O.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('matched_source',P/'experiments/exp45_unified_contract/run.py');src=importlib.util.module_from_spec(spec);spec.loader.exec_module(src)
SOURCE=src.O
PROTOCOL=json.loads((H/'protocol.json').read_text())
WORKERS=int(os.environ.get('MATCHED_WORKERS','2'))
if not 1<=WORKERS<=4:raise ValueError('At most four single-thread workers')
sha,dump=src.sha,src.dump

def worker(condition):
    day,regime_name=condition;began=time.monotonic()
    original=pd.read_csv(SOURCE/'scored_offers.csv');parent=original[(original.target_jobs==8)&(original.day==day)&original.regime.eq(regime_name)&original.method.eq('JointSpatial')].iloc[0].to_dict()
    quantity=float(parent['offered_quantity_mwh']);records=[]
    path=SOURCE/'inputs'/f'n8_day{day}.npz'
    if not path.exists() or quantity<=1e-8:
        for method in PROTOCOL['methods']:
            r={k:parent[k] for k in ['target_jobs','day','regime','actual_jobs','replication','offered_quantity_mwh']};r.update(method=method,stage='offer',feasible=False,status='no_positive_common_quote',planned_contract_admitted=False);records.append(r)
        return records,dict(day=day,regime=regime_name,seconds=time.monotonic()-began)
    z=dict(np.load(path));cfg=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text());fit=json.loads((SOURCE/'calibration_fits.json').read_text())['8']
    k=10000.;nt=len(z['event']);n=len(z['job_ids']);gpus=z['requested_gpus'];origin=z['origin'];regime=next(r for r in cfg['regimes'] if r['name']==regime_name)
    cap=np.maximum(1,np.ceil(np.bincount(origin,weights=gpus,minlength=4)*regime['gpu_capacity_factor']))
    network=src.FrozenNetwork(z['event'],branch_rating_factor=regime['branch_rating_factor'],background_event=cfg['network_background_load_event_factor'],background_recovery=cfg['network_background_load_recovery_factor'],site_buses=cfg['network_site_bus_internal_indices']);oracle=src.DispatchOracle(network)
    e=float(z['anchor'][:,z['event']].sum()*.25);bm=fit['mean_rate']*e;bt=fit['tail_rate']*e
    seed=dict(np.load(P/parent['trajectory_path'])) if isinstance(parent.get('trajectory_path'),str) else None
    for method in PROTOCOL['methods']:
        estimate=z['baseline_Pooled' if method=='PooledSpatial' else 'baseline_Joint'];cert=src.accuracy_domain_certificate(z['reference_profiles'],z['event'],fit['accuracy_budget_mw2'],estimate)
        kwargs=dict(reservation_runtime_slots=z['reservation'],transfer_delay_slots=cfg['transfer_delay_slots'],transfer_size_mib=gpus*cfg['transfer_mib_per_gpu'],link_capacity_mib=np.full((4,4),cfg['link_mib_per_slot']),power_capacity_mw=cap*.0003*k,baseline_scenarios_mw=z['reference_profiles'],estimated_baseline_mw=estimate,event_mask=z['event'],tail_level=cfg['risk_tail_level'],waiting_cost_per_gpu_slot=cfg['waiting_cost_per_native_gpu_slot_usd']*k,migration_cost_per_mib=cfg['migration_cost_per_mib_usd']*k)
        if method in ('MeanOnlySpatial','PooledSpatial'):kwargs['mean_false_credit_budget_mwh']=bm
        if method in ('TailOnlySpatial','PooledSpatial'):kwargs['tail_false_credit_budget_mwh']=bt
        program=src.compile_schedule(np.zeros(n,int),z['deadline'],z['runtime'],origin,gpus,z['power'],np.zeros((4,nt)),cap,**kwargs)
        info,w=src.solve_redispatch_quote(program,oracle,price=10.,time_limit=PROTOCOL['solver_seconds'],fixed_quantity=quantity,maximize_margin=True,minimum_margin=.01,incumbent_witness=seed if method!='PooledSpatial' else None)
        history=info.pop('history');tag=f'n8_day{day}_{regime_name}_{method}';dump(O/'solver_logs'/f'{tag}.json',dict(history=history,**info))
        r=dict(target_jobs=8,day=day,regime=regime_name,method=method,stage='offer',actual_jobs=n,replication=k,offered_quantity_mwh=quantity,mean_risk_budget_mwh=bm,tail_risk_budget_mwh=bt,baseline_sha256=src.array_sha(estimate),input_sha256=sha(path),**cert,**info,planned_contract_admitted=False)
        if w is not None:
            out=O/'trajectories'/f'{tag}.npz';np.savez_compressed(out,**z,estimated_baseline=estimate,gpu_capacity=cap,**w)
            r.update(trajectory_path=str(out.relative_to(P)),trajectory_sha256=sha(out),planned_contract_admitted=bool(cert['frozen_baseline_accuracy_pass']),minimum_native_margin_usd=w['minimum_native_margin_usd'],resource_cost_usd=w['resource_cost_usd'])
        records.append(r)
    return records,dict(day=day,regime=regime_name,seconds=time.monotonic()-began)

def main():
    for name in ('trajectories','solver_logs','realized'): (O/name).mkdir(exist_ok=True)
    if not (O/'inputs').exists():(O/'inputs').symlink_to('../exp45_unified_contract/inputs',target_is_directory=True)
    dump(O/'inputs_frozen.json',dict(protocol_sha256=sha(H/'protocol.json'),source_sha256=sha(Path(__file__)),parent_decisions_sha256=sha(SOURCE/'decisions_frozen.json'),parent_scores_sha256=sha(SOURCE/'scored_offers.csv'),all_days_declared=True,prior_test_exposure=True))
    jobs=[(day,r) for day in range(56,121) for r in PROTOCOL['regimes']];records=[];timing=[]
    if (O/'timing.csv').exists():
        timing=pd.read_csv(O/'timing.csv').to_dict('records');records=pd.read_csv(O/'planning_results.csv').to_dict('records');done={(int(x['day']),x['regime']) for x in timing};jobs=[x for x in jobs if x not in done]
    for offset in range(0,len(jobs),WORKERS*3):
        with ProcessPoolExecutor(max_workers=WORKERS) as pool:
            fs=[pool.submit(worker,j) for j in jobs[offset:offset+WORKERS*3]]
            for f in as_completed(fs):
                rr,t=f.result();records.extend(rr);timing.append(t);pd.DataFrame(records).to_csv(O/'planning_results.csv',index=False);pd.DataFrame(timing).to_csv(O/'timing.csv',index=False)
                print('Matched mechanisms',len(timing),'/ 130',round(100*len(timing)/130,1),'%',t,flush=True)
    dump(O/'decisions_frozen.json',dict(planning_sha256=sha(O/'planning_results.csv'),input_freeze_sha256=sha(O/'inputs_frozen.json'),trajectory_hashes={p.name:sha(p) for p in (O/'trajectories').glob('*.npz')},workers=WORKERS,threads=1))
    src.O=O;src.HERE=H;src.score()
if __name__=='__main__':main()
