#!/usr/bin/env python3
"""Matched native-DC market-value control with exact tasks and common AC scoring.

This is a task-embedded adaptation of space-time market clearing, not a claim
that the source paper used this task trace or native quadratic case9 costs.
Only the value oracle changes: temporal DC quotation, followed by the identical
pre-outcome AC/meter/task gate. Both calibrated references are evaluated.
"""
from __future__ import annotations
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import sys,json,time,hashlib,argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent;sys.path[:0]=[str(H),str(P/'code/src'),str(P/'experiments/exp33_spatial_contract'),str(P/'vendor')]
from contract_panel import clean,dump,sha,save_paths
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from aicdr.revision.temporal_dispatch import TemporalDispatchOracle
from aicdr.certified_dispatch_contract import DispatchOracle,solve_redispatch_quote
from aicdr.nov29_value_contract import compile_schedule
from aicdr.nov29_contract import accuracy_domain_certificate
from network import FrozenNetwork
O=P/'results/revision_20261208_r2/dc_baseline';SOURCE=P/'results/revision_20261208_r2/contracts'

def cell(spec):
 day,regime=spec;started=time.monotonic();cfg=json.loads((SOURCE/'protocol.json').read_text());old=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text());fit=json.loads((P/'results/exp45_unified_contract/calibration_fits.json').read_text())['8'];tag=f'n8_day{day}_{regime}'
 row=dict(target_jobs=8,day=day,regime=regime,data_domain='input_transfer',service_scope='aggregate',method='DCMarketSpatial',offered_quantity_mwh=cfg['quantity_mwh'],commit_pre=False,comparison_scope='task-embedded native DC market-value control; common AC gate; not an unchanged reproduction of the source study')
 path=SOURCE/'inputs'/f'n8_day{day}.npz'
 if not path.exists():
  row['planning_status']='empty_declared_cohort';dump(O/'cells'/f'{tag}.json',dict(rows=[row],seconds=time.monotonic()-started));return tag,False
 z=dict(np.load(path));n=len(z['origin']);nt=len(z['event']);scale=10000.
 network=FrozenNetwork(z['event'],branch_rating_factor=cfg['regimes'][regime]);d=DispatchOracle(network);rates=network.system.gen[:,8]*.12/.25
 oracle=TemporalDispatchOracle(network,initial_generation_mw=d.dispatch(network.base_load[:,0])['pg'],terminal_generation_mw=d.dispatch(network.base_load[:,-1])['pg'],ramp_up_mw_per_hour=rates,ramp_down_mw_per_hour=rates)
 cap=np.maximum(1,np.ceil(np.bincount(z['origin'],weights=z['requested_gpus'],minlength=4)*(1.5 if regime=='nominal' else 1.)))
 anchor=z['anchor'][:,z['event']].sum()*.25;bm=fit['mean_rate']*anchor;bt=fit['tail_rate']*anchor
 row.update(actual_jobs=n,physical_replication_factor=scale,input_sha256=sha(path),mean_risk_budget_mwh=bm,tail_risk_budget_mwh=bt)
 best=None;ac=None;logs=[]
 for variant in ('Joint','Pooled'):
  seed=None
  for scope in ('Fixed','Spatial'):
   kwargs=dict(reservation_runtime_slots=z['reservation'],transfer_delay_slots=old['transfer_delay_slots'],transfer_size_mib=z['requested_gpus']*old['transfer_mib_per_gpu'],link_capacity_mib=np.full((4,4),old['link_mib_per_slot']),power_capacity_mw=cap*.0003*scale,baseline_scenarios_mw=z['reference_profiles'],estimated_baseline_mw=z['baseline_'+variant],event_mask=z['event'],participating_sites=np.ones(4,bool),mean_false_credit_budget_mwh=bm,tail_false_credit_budget_mwh=bt,tail_level=.75,waiting_cost_per_gpu_slot=old['waiting_cost_per_native_gpu_slot_usd']*scale,migration_cost_per_mib=old['migration_cost_per_mib_usd']*scale)
   if scope=='Fixed':kwargs['allowed_sites']=np.eye(4,dtype=bool)[z['origin']]
   try:
    p=compile_schedule(np.zeros(n,int),z['deadline'],z['runtime'],z['origin'],z['requested_gpus'],z['power'],np.zeros((4,nt)),cap,**kwargs)
    info,w=solve_redispatch_quote(p,oracle,time_limit=20,price=10,fixed_quantity=cfg['quantity_mwh'],maximize_margin=True,minimum_margin=cfg['minimum_margin_usd'],incumbent_witness=seed,max_iterations=10)
    logs.append(dict(variant=variant,domain=scope,**info));seed=w
    if scope=='Fixed' or w is None:continue
    accuracy=accuracy_domain_certificate(z['reference_profiles'],z['event'],fit['accuracy_budget_mw2'],z['baseline_'+variant])
    if ac is None:ac=CertifiedACContractOracle(network,z['reference_profiles'],topologies=cfg['topologies'],power_factor=.95,ramp_fraction_per_slot=.12)
    values=[ac.scenario_trajectory(profile,s) for s,profile in enumerate(w['returned_profiles_mw'])]
    margin=min(-v['upper'] for v in values)-w['resource_cost_usd']-10*cfg['quantity_mwh']
    eligible=bool(accuracy['frozen_baseline_accuracy_pass'] and all(v.get('ac_policy_feasible',False) for v in values) and margin>0)
    if eligible and (best is None or margin>best['margin']):best=dict(variant=variant,margin=margin,w=w,values=values,accuracy=accuracy,info=info)
   except Exception as exc:logs.append(dict(variant=variant,domain=scope,error=str(exc)))
 row['planning_status']='no_verified_dc_market_commitment'
 if best is not None:
  b=best;row.update(**b['accuracy'],commit_pre=True,planning_status='returned_verified_witness',selected_policy='DC'+b['variant'],migrated_jobs=int(np.count_nonzero(b['w']['destinations']!=z['origin'])),minimum_policy_margin_usd=b['margin'],resource_cost_usd=b['w']['resource_cost_usd'])
  file=O/'plans'/f'{tag}_DCMarketSpatial.npz';np.savez_compressed(file,**z,estimated_baseline=z['baseline_'+b['variant']],gpu_capacity=cap,participants=np.ones(4,bool),**b['w']);row.update(plan_path=str(file.relative_to(P)),plan_sha256=sha(file))
  witnesses=[]
  for s,value in enumerate(b['values']):
   ep=O/'electrical'/f'{tag}_s{s}.npz';save_paths(ep,value['ac_paths']);witnesses.append(dict(path=str(ep.relative_to(P)),sha256=sha(ep)))
  row['electrical_witnesses']=witnesses
 row['elapsed_seconds']=time.monotonic()-started;dump(O/'cells'/f'{tag}.json',dict(rows=[row],solver_logs=logs,seconds=row['elapsed_seconds']));return tag,row['commit_pre']

def main(workers):
 for name in ('cells','plans','electrical'): (O/name).mkdir(parents=True,exist_ok=True)
 dump(O/'protocol.json',dict(days=list(range(56,121)),regimes=['nominal','congested'],service_scope='aggregate',data_domain='input_transfer',methods=['DCMarketSpatial'],value_model='native temporal DC quotation, exact task/risk constraints, identical AC policy gate',baseline_family=['Joint','Pooled'],external_quantity_mwh=.01,source_doi='10.1016/j.apenergy.2022.119930',adaptation='indivisible GPU tasks; same empirical credit-risk budgets; native quadratic grid costs',reproduces_original_paper_unchanged=False,heldout_labels_read=False,source_sha256=sha(__file__),input_protocol_sha256=sha(SOURCE/'protocol.json')))
 specs=[(day,regime) for day in range(56,121) for regime in ('nominal','congested')];done=sum((O/'cells'/f'n8_day{d}_{r}.json').exists() for d,r in specs);specs=[(d,r) for d,r in specs if not (O/'cells'/f'n8_day{d}_{r}.json').exists()]
 for off in range(0,len(specs),workers*4):
  with ProcessPoolExecutor(max_workers=workers) as pool:
   for f in as_completed([pool.submit(cell,s) for s in specs[off:off+workers*4]]):
    tag,c=f.result();done+=1;print('DC market',done,'/130',round(done/130*100,1),'%',tag,'precommit',c,flush=True)
 rows=[r for f in sorted((O/'cells').glob('*.json')) for r in json.loads(f.read_text())['rows']]
 pd.DataFrame([{k:v for k,v in r.items() if k!='electrical_witnesses'} for r in rows]).to_csv(O/'planning.csv',index=False)
 dump(O/'decisions_frozen.json',dict(protocol_sha256=sha(O/'protocol.json'),planning_sha256=sha(O/'planning.csv'),cells={p.name:sha(p) for p in sorted((O/'cells').glob('*.json'))},source_sha256=sha(__file__),outcome_labels_read=False,offers=len(rows)))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=2);args=p.parse_args()
 if not 1<=args.workers<=4:raise ValueError('At most four single-thread workers')
 main(args.workers)
