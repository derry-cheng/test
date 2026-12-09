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
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent;sys.path[:0]=[str(P/'experiments/revision_20261208_r2'),str(H),str(P/'code/src'),str(P/'experiments/exp33_spatial_contract'),str(P/'vendor')]
from contract_panel import clean,dump,sha,save_paths
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from aicdr.revision.temporal_dispatch import TemporalDispatchOracle
from aicdr.certified_dispatch_contract import DispatchOracle,solve_redispatch_quote
from aicdr.nov29_value_contract import compile_schedule
from aicdr.nov29_contract import accuracy_domain_certificate
from network import FrozenNetwork
O=P/'results/revision_20261209/market_controls';SOURCE=P/'results/revision_20261208_r2/contracts'

_ORACLE_CACHE={}

def cell(spec):
 day,regime,data_domain,service_scope=spec;started=time.monotonic();cfg=json.loads((SOURCE/'protocol.json').read_text());old=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text());fit=json.loads((P/'results/exp45_unified_contract/calibration_fits.json').read_text())['8'];tag=f'n8_day{day}_{regime}_{data_domain}_{service_scope}'
 row=dict(target_jobs=8,day=day,regime=regime,data_domain=data_domain,service_scope=service_scope,method='DCMarketSpatial',offered_quantity_mwh=cfg['quantity_mwh'],commit_pre=False,comparison_scope='task-embedded native DC market-value control; common AC gate; not an unchanged reproduction of the source study')
 path=SOURCE/'inputs'/f'n8_day{day}.npz'
 if not path.exists():
  row['planning_status']='empty_declared_cohort';dump(O/'cells'/f'{tag}.json',dict(rows=[row],seconds=time.monotonic()-started));return tag,False
 z=dict(np.load(path));n=len(z['origin']);nt=len(z['event']);scale=10000.
 network=FrozenNetwork(z['event'],branch_rating_factor=cfg['regimes'][regime]);d=DispatchOracle(network);rates=network.system.gen[:,8]*.12/.25
 cache_key=(day,regime,sha(path))
 if cache_key not in _ORACLE_CACHE:
  _ORACLE_CACHE.clear()
  _ORACLE_CACHE[cache_key]={'dc':TemporalDispatchOracle(network,initial_generation_mw=d.dispatch(network.base_load[:,0])['pg'],terminal_generation_mw=d.dispatch(network.base_load[:,-1])['pg'],ramp_up_mw_per_hour=rates,ramp_down_mw_per_hour=rates),'ac':None}
 oracle=_ORACLE_CACHE[cache_key]['dc']
 cap=np.maximum(1,np.ceil(np.bincount(z['origin'],weights=z['requested_gpus'],minlength=4)*(1.5 if regime=='nominal' else 1.)))
 anchor=z['anchor'][:,z['event']].sum()*.25;bm=fit['mean_rate']*anchor;bt=fit['tail_rate']*anchor
 row.update(actual_jobs=n,physical_replication_factor=scale,input_sha256=sha(path),mean_risk_budget_mwh=bm,tail_risk_budget_mwh=bt)
 best=None;ac=_ORACLE_CACHE[cache_key]['ac'];logs=[]
 for variant in ('Joint','Pooled'):
  accuracy=accuracy_domain_certificate(z['reference_profiles'],z['event'],fit['accuracy_budget_mw2'],z['baseline_'+variant])
  if not accuracy['frozen_baseline_accuracy_pass']:
   logs.append(dict(variant=variant,domain='all',status='accuracy_domain_excluded',**accuracy));continue
  seed=None
  for scope in ('Fixed','Spatial'):
   kwargs=dict(reservation_runtime_slots=z['reservation'],transfer_delay_slots=old['transfer_delay_slots'] if data_domain=='input_transfer' else np.zeros((4,4),int),transfer_size_mib=z['requested_gpus']*old['transfer_mib_per_gpu'] if data_domain=='input_transfer' else np.zeros(n),link_capacity_mib=np.full((4,4),old['link_mib_per_slot']),power_capacity_mw=cap*.0003*scale,baseline_scenarios_mw=z['reference_profiles'],estimated_baseline_mw=z['baseline_'+variant],event_mask=z['event'],participating_sites=np.ones(4,bool) if service_scope=='aggregate' else np.array([True,False,False,False]),mean_false_credit_budget_mwh=bm,tail_false_credit_budget_mwh=bt,tail_level=.75,waiting_cost_per_gpu_slot=old['waiting_cost_per_native_gpu_slot_usd']*scale,migration_cost_per_mib=old['migration_cost_per_mib_usd']*scale)
   if scope=='Fixed':kwargs['allowed_sites']=np.eye(4,dtype=bool)[z['origin']]
   try:
    p=compile_schedule(np.zeros(n,int),z['deadline'],z['runtime'],z['origin'],z['requested_gpus'],z['power'],np.zeros((4,nt)),cap,**kwargs)
    info,w=solve_redispatch_quote(p,oracle,time_limit=20,price=10,fixed_quantity=cfg['quantity_mwh'],maximize_margin=True,minimum_margin=cfg['minimum_margin_usd'],incumbent_witness=seed,max_iterations=10)
    logs.append(dict(variant=variant,domain=scope,**info));seed=w
    if scope=='Fixed' or w is None:continue
    accuracy=accuracy_domain_certificate(z['reference_profiles'],z['event'],fit['accuracy_budget_mw2'],z['baseline_'+variant])
    if ac is None:
     ac=CertifiedACContractOracle(network,z['reference_profiles'],topologies=cfg['topologies'],power_factor=.95,ramp_fraction_per_slot=.12);_ORACLE_CACHE[cache_key]['ac']=ac
    values=[ac.scenario_trajectory(profile,s) for s,profile in enumerate(w['returned_profiles_mw'])]
    margin=min(-v['upper'] for v in values)-w['resource_cost_usd']-10*cfg['quantity_mwh']
    eligible=bool(accuracy['frozen_baseline_accuracy_pass'] and all(v.get('ac_policy_feasible',False) for v in values) and margin>0)
    if eligible and (best is None or margin>best['margin']):best=dict(variant=variant,margin=margin,w=w,values=values,accuracy=accuracy,info=info)
   except Exception as exc:logs.append(dict(variant=variant,domain=scope,error=str(exc)))
 row['planning_status']='no_verified_dc_market_commitment'
 if best is not None:
  b=best;row.update(**b['accuracy'],commit_pre=True,planning_status='returned_verified_witness',selected_policy='DC'+b['variant'],migrated_jobs=int(np.count_nonzero(b['w']['destinations']!=z['origin'])),minimum_policy_margin_usd=b['margin'],resource_cost_usd=b['w']['resource_cost_usd'])
  file=O/'plans'/f'{tag}_DCMarketSpatial.npz';np.savez_compressed(file,**z,estimated_baseline=z['baseline_'+b['variant']],gpu_capacity=cap,participants=np.ones(4,bool) if service_scope=='aggregate' else np.array([True,False,False,False]),**b['w']);row.update(plan_path=str(file.relative_to(P)),plan_sha256=sha(file))
  witnesses=[]
  for s,value in enumerate(b['values']):
   ep=O/'electrical'/f'{tag}_s{s}.npz';save_paths(ep,value['ac_paths']);witnesses.append(dict(path=str(ep.relative_to(P)),sha256=sha(ep)))
  row['electrical_witnesses']=witnesses
 row['elapsed_seconds']=time.monotonic()-started;row['planning_source_sha256']=sha(__file__);dump(O/'cells'/f'{tag}.json',dict(rows=[row],solver_logs=logs,seconds=row['elapsed_seconds']));return tag,row['commit_pre']


def main(workers):
 for name in ('cells','plans','electrical','selected_cells','selection_by_cell','realized','scored_cells'): (O/name).mkdir(parents=True,exist_ok=True)
 cfg=json.loads((SOURCE/'protocol.json').read_text());dump(O/'protocol.json',cfg)
 domains=[('input_transfer','site0'),('prepositioned','aggregate'),('prepositioned','site0')]
 specs=[(day,regime,domain,scope) for day in range(56,121) for regime in ('nominal','congested') for domain,scope in domains]
 freeze=dict(supplemental_conditions=len(specs),domains=domains,days=list(range(56,121)),regimes=['nominal','congested'],external_quantity_mwh=.01,source_sha256=sha(__file__),source_protocol_sha256=sha(SOURCE/'protocol.json'),source_doi='10.1016/j.apenergy.2022.119930',adaptation='Native temporal DC market objective; same indivisible tasks, credit-risk, accuracy, causal AC and settlement gates',prior_date_exposure=True,unseen_holdout=False,cpu_workers=workers,threads=1)
 dump(O/'protocol_freeze.json',freeze)
 todo=[s for s in specs if not (O/'cells'/f'n8_day{s[0]}_{s[1]}_{s[2]}_{s[3]}.json').exists()];done=len(specs)-len(todo)
 groups={}
 for spec in todo:groups.setdefault(spec[:2],[]).append(spec)
 with ProcessPoolExecutor(max_workers=workers,max_tasks_per_child=1) as pool:
  for f in as_completed([pool.submit(cell_group,ss) for ss in groups.values()]):
   for tag,c in f.result():
    done+=1;print('planning',done,'/',len(specs),round(100*done/len(specs),1),'%',tag,'commit',c,flush=True)
 import score_contracts as scorer
 for s in specs:
  name=f'n8_day{s[0]}_{s[1]}_{s[2]}_{s[3]}.json';src=O/'cells'/name;obj=json.loads(src.read_text());dest=O/'selected_cells'/name;dump(dest,dict(rows=obj['rows'],source_cell_sha256=sha(src)))
  dump(O/'selection_by_cell'/name,dict(cells={name:sha(dest)},scoring_code_sha256=sha(scorer.__file__),selected_before_label_read=True,precommit_inputs_only=True))
 dump(O/'planning_freeze.json',dict(cells={p.name:sha(p) for p in sorted((O/'cells').glob('*.json'))},scoring_inputs_frozen=True))
 names=[p.name for p in sorted((O/'selected_cells').glob('*.json'))];todo=[n for n in names if not (O/'scored_cells'/n).exists()];done=len(names)-len(todo)
 with ProcessPoolExecutor(max_workers=workers,max_tasks_per_child=1) as pool:
  for f in as_completed([pool.submit(score_one,n) for n in todo]):
   name,n,settled=f.result();done+=1;print('settlement',done,'/',len(names),round(100*done/len(names),1),'%',name,'settled',settled,flush=True)
 rows=[r for f in sorted((O/'scored_cells').glob('*.json')) for r in json.loads(f.read_text())['rows']]
 pd.DataFrame([{k:v for k,v in r.items() if k not in ('electrical_witnesses','policy_family')} for r in rows]).to_csv(O/'scored_offers.csv',index=False)
 print('Completed',len(rows),'matched controls',flush=True)

def cell_group(specs):
 return [cell(s) for s in specs]

def score_one(name):
 import score_contracts as scorer
 scorer.O=O
 return scorer.score_cell(name)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3);a=p.parse_args()
 if not 1<=a.workers<=4:raise ValueError('Use at most four single-thread workers')
 main(a.workers)
