#!/usr/bin/env python3
"""Frozen matched task/AC-policy contracts with complete returned witnesses.

The experiment is retrospective, uses original declaration-only cohorts, and
never reads scoring labels in the planning stage. Every declared cell remains
in the denominator. Positive commitments require the original accuracy budget.
"""
from __future__ import annotations
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','HIGHS_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import argparse,hashlib,json,sys,time,traceback,copy
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
sys.path[:0]=[str(P/'code/src'),str(P/'experiments/exp33_spatial_contract'),str(P/'vendor')]
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from aicdr.revision.causal_ac import verify_trajectory
from aicdr.nov29_value_contract import compile_schedule
from aicdr.certified_dispatch_contract import solve_redispatch_quote
from aicdr.nov29_contract import accuracy_domain_certificate
from aicdr.spatial_contract import replay_schedule,credit_metrics
from network import FrozenNetwork
O=P/'results/revision_20261208_r2/contracts'
METHODS=('JointFixed','JointSpatial','PooledFixed','PooledSpatial')

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def clean(x):
 if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
 if isinstance(x,(list,tuple)):return [clean(v) for v in x]
 if isinstance(x,np.ndarray):return clean(x.tolist())
 if isinstance(x,np.generic):return clean(x.item())
 if isinstance(x,float) and not np.isfinite(x):return None
 return x

def dump(path,x):Path(path).write_text(json.dumps(clean(x),indent=2,allow_nan=False)+'\n')
def protocol():return json.loads((O/'protocol.json').read_text())

def prepare():
 O.mkdir(parents=True,exist_ok=True)
 for s in ('cells','inputs','plans','electrical','realized','logs'):(O/s).mkdir(exist_ok=True)
 config=dict(days=list(range(56,121)),scale_days=[61,88,114],target_jobs=[8,32,64],regimes={'nominal':1.,'congested':.7},
  methods=list(METHODS),data_domains=['input_transfer','prepositioned'],service_scopes=['aggregate','site0'],
  quantity_mwh=.01,payment_per_mwh_usd=10.,minimum_margin_usd=1e-5,solver_seconds=20.,maximum_cut_iterations=10,
  participant_rule='all four sites for aggregate; predeclared internal site 0 (case9 bus5) for site0; no outcome-dependent site selection',
  task_deadlines='original frozen task deadlines, reservations and resource entitlements are unchanged',
  policy='fixed-start steady AC optimum when ramp-compatible; otherwise previous-state-initialized ramp-constrained policy, with common initial/terminal states',
  value_certificate='conic reference-cost lower bound minus feasible causal event-policy cost; no inflated reference-policy savings',
  power_factor=.95,ramp_fraction_per_slot=.12,dt_hours=.25,topologies=[-1,1,2,4,5,7,8],
  risk_budget='original validation-derived mean/tail rates times original common anchor energy, unchanged across matched methods',
  accuracy_budget='original all-site validation MSE budget, unchanged across methods/scopes',
  information_policy='planning input and code freeze before scoring labels are loaded',retrospective=True,prior_date_exposure=True,
  zero_migration_closure='check every returned spatial assignment against fixed-site rows without integer search before comparing counts',
  claimed_unseen_holdout=False,workers=4,threads=1,cpu_cap=20)
 inventory=[]
 for target in config['target_jobs']:
  days=config['days'] if target==8 else config['scale_days']
  for day in days:
   src=P/f'results/exp45_unified_contract/inputs/n{target}_day{day}.npz'
   item=dict(target_jobs=target,day=day,available=src.exists())
   if src.exists():
    dest=O/'inputs'/src.name;dest.write_bytes(src.read_bytes());item.update(path=str(dest.relative_to(P)),sha256=sha(dest))
   inventory.append(item)
 dump(O/'protocol.json',config);dump(O/'inventory.json',inventory)
 sources=[Path(__file__),P/'code/src/aicdr/certified_dispatch_contract.py',P/'code/src/aicdr/nov29_value_contract.py',P/'code/src/aicdr/spatial_contract.py']+list((P/'code/src/aicdr/revision').glob('*.py'))
 dump(O/'input_freeze.json',dict(protocol_sha256=sha(O/'protocol.json'),inventory_sha256=sha(O/'inventory.json'),sources={str(p.relative_to(P)):sha(p) for p in sources},fit_sha256=sha(P/'results/exp45_unified_contract/calibration_fits.json'),outcome_labels_read=False))

def save_paths(path,paths):
 arrays={}
 for topology,record in paths.items():
  prefix='intact' if topology==-1 else f'outage{topology}'
  arrays.update({f'{prefix}_{k}':np.asarray(v) for k,v in record['witness'].items()})
  for k in ('loads','initial','terminal','ramp_rates'):arrays[f'{prefix}_{k}']=np.asarray(record[k])
 np.savez_compressed(path,**arrays)

def cell(spec):
 target,day,regime=spec;begin=time.monotonic();cfg=protocol();tag=f'n{target}_day{day}_{regime}';rows=[];programs={};witnesses={};infos={};exact_program_cache={}
 path=O/'inputs'/f'n{target}_day{day}.npz'
 base=dict(target_jobs=target,day=day,regime=regime,offered_quantity_mwh=cfg['quantity_mwh'])
 def empty(reason,error=''):
  for domain in cfg['data_domains']:
   for scope in cfg['service_scopes']:
    for method in METHODS:rows.append(dict(**base,data_domain=domain,service_scope=scope,method=method,commit_pre=False,planning_status=reason,detail=error))
 if not path.exists():
  empty('empty_declared_cohort');dump(O/'cells'/f'{tag}.json',dict(rows=rows,seconds=time.monotonic()-begin));return tag,len(rows),0
 z=dict(np.load(path));n=len(z['origin']);nt=len(z['event']);k=80000/target;base.update(actual_jobs=n,physical_replication_factor=k,input_sha256=sha(path))
 fit=json.loads((P/'results/exp45_unified_contract/calibration_fits.json').read_text())[str(target)]
 old=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
 network=FrozenNetwork(z['event'],branch_rating_factor=cfg['regimes'][regime]);cap=np.maximum(1,np.ceil(np.bincount(z['origin'],weights=z['requested_gpus'],minlength=4)*(1.5 if regime=='nominal' else 1.)))
 anchor=float(z['anchor'][:,z['event']].sum()*.25);bm=fit['mean_rate']*anchor;bt=fit['tail_rate']*anchor
 try:
  oracle=CertifiedACContractOracle(network,z['reference_profiles'],topologies=cfg['topologies'],power_factor=cfg['power_factor'],ramp_fraction_per_slot=cfg['ramp_fraction_per_slot'])
 except Exception as exc:
  empty('reference_certificate_unavailable',str(exc));dump(O/'cells'/f'{tag}.json',dict(rows=rows,seconds=time.monotonic()-begin));return tag,len(rows),0
 initialization=time.monotonic()-begin
 for s,paths in enumerate(oracle.reference_paths):save_paths(O/'electrical'/f'{tag}_reference_s{s}.npz',paths)
 for domain in cfg['data_domains']:
  for scope in cfg['service_scopes']:
   participants=np.ones(4,bool) if scope=='aggregate' else np.array([True,False,False,False]);group={}
   for method in METHODS:
    variant='Joint' if method.startswith('Joint') else 'Pooled';estimate=z['baseline_'+variant]
    accuracy=accuracy_domain_certificate(z['reference_profiles'],z['event'],fit['accuracy_budget_mw2'],estimate)
    row=dict(**base,data_domain=domain,service_scope=scope,method=method,mean_risk_budget_mwh=bm,tail_risk_budget_mwh=bt,commit_pre=False,**accuracy)
    volume=z['requested_gpus']*old['transfer_mib_per_gpu'] if domain=='input_transfer' else np.zeros(n)
    delays=old['transfer_delay_slots'] if domain=='input_transfer' else np.zeros((4,4),int)
    kw=dict(reservation_runtime_slots=z['reservation'],transfer_delay_slots=delays,transfer_size_mib=volume,link_capacity_mib=np.full((4,4),old['link_mib_per_slot']),power_capacity_mw=cap*.0003*k,baseline_scenarios_mw=z['reference_profiles'],estimated_baseline_mw=estimate,event_mask=z['event'],participating_sites=participants,mean_false_credit_budget_mwh=bm,tail_false_credit_budget_mwh=bt,tail_level=.75,waiting_cost_per_gpu_slot=old['waiting_cost_per_native_gpu_slot_usd']*k,migration_cost_per_mib=old['migration_cost_per_mib_usd']*k)
    if method.endswith('Fixed'):kw['allowed_sites']=np.eye(4,dtype=bool)[z['origin']]
    p=None;w=None;info={};key=None
    try:
     compiled=time.monotonic();p=compile_schedule(np.zeros(n,int),z['deadline'],z['runtime'],z['origin'],z['requested_gpus'],z['power'],np.zeros((4,nt)),cap,**kw)
     row['compilation_seconds']=time.monotonic()-compiled
     seed=group.get(variant+'Fixed',{}).get('w') if method.endswith('Spatial') else None
     signature=hashlib.sha256()
     for a in (p.matrix.data,p.matrix.indices,p.matrix.indptr,p.lower,p.upper,p.variable_lower,p.variable_upper,p.integer,p.resource,p.references,p.estimate,p.service_mask,p.runtime,p.power):
      a=np.ascontiguousarray(a);signature.update(str((a.shape,a.dtype.str)).encode());signature.update(a.tobytes())
     key=signature.hexdigest()
     if key in exact_program_cache:
      cached_info,w=exact_program_cache[key];original_info=copy.deepcopy(cached_info);info={**original_info,'elapsed_seconds':0.,'reused_exact_program':True,'original_program_seconds':original_info['elapsed_seconds']}
     else:
      info,w=solve_redispatch_quote(p,oracle,time_limit=cfg['solver_seconds'],price=cfg['payment_per_mwh_usd'],fixed_quantity=cfg['quantity_mwh'],maximize_margin=True,minimum_margin=cfg['minimum_margin_usd'],incumbent_witness=seed,max_iterations=cfg['maximum_cut_iterations'],absolute_gap=1e-4)
      exact_program_cache[key]=(info,w)
     row['program_sha256']=key
     group[method]=dict(program=p,w=w,info=copy.deepcopy(info),row=row,key=key)
     row.update({a:v for a,v in info.items() if a not in ('history','guarantee')})
     row['planning_status']='returned_verified_witness' if w is not None else ('outer_master_infeasible' if info['status']==2 else 'no_verified_incumbent')
     row['commit_pre']=bool(w is not None and accuracy['frozen_baseline_accuracy_pass'])
     # A zero-migration spatial incumbent belongs to the fixed-site model.
     if w is not None and method.endswith('Spatial') and np.array_equal(w['destinations'],z['origin']):
      restricted=group[variant+'Fixed'];oldw=restricted['w']
      closed,cw=solve_redispatch_quote(restricted['program'],oracle,time_limit=.001,price=cfg['payment_per_mwh_usd'],fixed_quantity=cfg['quantity_mwh'],maximize_margin=True,minimum_margin=cfg['minimum_margin_usd'],incumbent_witness=w,max_iterations=0)
      if cw is None:raise ArithmeticError('Zero-migration incumbent did not validate in the nested fixed domain')
      if oldw is None or cw['minimum_native_margin_usd']>oldw['minimum_native_margin_usd']+1e-8:
       restricted['w']=cw;restricted['row'].update(commit_pre=bool(accuracy['frozen_baseline_accuracy_pass']),planning_status='restricted_witness_closed',restricted_witness_retained=True,feasible=True)
       # Preserve the fixed model's original upper bound and runtime.
       restricted['info']['objective_lower']=cw['minimum_native_margin_usd']
     dump(O/'logs'/f'{tag}_{domain}_{scope}_{method}.json',info)
    except Exception as exc:
     row.update(planning_status='verified_witness_closure_unavailable' if w is not None else 'solver_or_certificate_unavailable',detail=str(exc),commit_pre=bool(w is not None and accuracy['frozen_baseline_accuracy_pass']));group[method]=dict(program=p,w=w,info=info,row=row,key=key)
   # Close the expanded domain even when a solver call or a reused cache entry
   # has not returned its own incumbent. Validation itself performs no search.
   for variant in ('Joint','Pooled'):
    fixed=group[variant+'Fixed'];spatial=group[variant+'Spatial'];fw=fixed['w'];sw=spatial['w']
    if fw is not None and spatial['program'] is not None and (sw is None or fw['minimum_native_margin_usd']>sw['minimum_native_margin_usd']+1e-8):
     close,cw=solve_redispatch_quote(spatial['program'],oracle,time_limit=.001,price=cfg['payment_per_mwh_usd'],fixed_quantity=cfg['quantity_mwh'],maximize_margin=True,minimum_margin=cfg['minimum_margin_usd'],incumbent_witness=fw,max_iterations=0)
     if cw is None:raise ArithmeticError('Verified restricted incumbent lost by expanded model')
     spatial['w']=cw;spatial['row'].update(commit_pre=bool(spatial['row']['frozen_baseline_accuracy_pass']),planning_status='expanded_witness_closed',restricted_witness_retained=True,feasible=True)
   for returned in group.values():
    if returned['w'] is not None:
     bestinfo=copy.deepcopy(returned['info']);bestinfo.update(feasible=True,objective_lower=returned['w']['minimum_native_margin_usd'])
     hi=bestinfo.get('objective_upper');gap=None if hi is None else max(0.,hi-bestinfo['objective_lower'])
     bestinfo.update(absolute_gap=gap,optimal=gap is not None and gap<=1e-4)
     for key in ('objective_lower','absolute_gap','optimal'):returned['row'][key]=bestinfo[key]
     exact_program_cache[returned['key']]=(bestinfo,returned['w'])
   for method,returned in group.items():
    row=returned['row'];w=returned['w'];variant='Joint' if method.startswith('Joint') else 'Pooled';name=f'{tag}_{domain}_{scope}_{method}'
    if w is not None:
     row.update(migrated_jobs=int(np.count_nonzero(w['destinations']!=z['origin'])),minimum_policy_margin_usd=w['minimum_native_margin_usd'],resource_cost_usd=w['resource_cost_usd'])
     file=O/'plans'/f'{name}.npz'
     np.savez_compressed(file,**z,estimated_baseline=z['baseline_'+variant],gpu_capacity=cap,participants=participants,**w)
     row.update(plan_path=str(file.relative_to(P)),plan_sha256=sha(file))
     electrical=[]
     for s,profile in enumerate(w['returned_profiles_mw']):
      value=oracle.scenario_trajectory(profile,s);ep=O/'electrical'/f'{name}_s{s}.npz';save_paths(ep,value['ac_paths']);electrical.append(dict(path=str(ep.relative_to(P)),sha256=sha(ep)))
     row['electrical_witnesses']=electrical
    rows.append(row)
 timing=dict(seconds=time.monotonic()-begin,oracle_initialization_seconds=initialization,ac_calls=oracle.ac_calls,soc_calls=oracle.soc_calls,ac_seconds=oracle.ac_seconds,soc_seconds=oracle.soc_seconds,exact_path_reuses=oracle.exact_path_reuses,steady_states=len(oracle.steady_cache),original_intervals=nt,actual_jobs=n)
 dump(O/'cells'/f'{tag}.json',dict(rows=rows,timing=timing));return tag,len(rows),sum(r['commit_pre'] for r in rows)

def plan(workers=4):
 cfg=protocol();freeze=json.loads((O/'input_freeze.json').read_text())
 for path,digest in freeze['sources'].items():
  if sha(P/path)!=digest:raise ValueError('Frozen planning source changed: '+path)
 inventory=json.loads((O/'inventory.json').read_text());specs=[(v['target_jobs'],v['day'],r) for v in inventory for r in cfg['regimes']]
 done=[s for s in specs if (O/'cells'/f'n{s[0]}_day{s[1]}_{s[2]}.json').exists()];todo=[s for s in specs if s not in done];count=len(done)
 print('Planning cells',len(specs),'already completed',count,flush=True)
 for offset in range(0,len(todo),workers*4):
  with ProcessPoolExecutor(max_workers=min(workers,4)) as pool:
   futures=[pool.submit(cell,s) for s in todo[offset:offset+workers*4]]
   for f in as_completed(futures):
    name,rows,commit=f.result();count+=1
    print('contract',count,'/',len(specs),round(100*count/len(specs),1),'%',name,'offers',rows,'precommit',commit,flush=True)
 records=[];timing=[]
 for path in sorted((O/'cells').glob('*.json')):
  x=json.loads(path.read_text());records+=x['rows'];timing.append(dict(cell=path.stem,**x.get('timing',dict(seconds=x.get('seconds')))))
 pd.DataFrame([{k:v for k,v in r.items() if k!='electrical_witnesses'} for r in records]).to_csv(O/'planning.csv',index=False);pd.DataFrame(timing).to_csv(O/'timing.csv',index=False)
 dump(O/'decisions_frozen.json',dict(planning_sha256=sha(O/'planning.csv'),input_freeze_sha256=sha(O/'input_freeze.json'),cells={p.name:sha(p) for p in sorted((O/'cells').glob('*.json'))},outcome_labels_read=False,offers=len(records),precommit=sum(r['commit_pre'] for r in records)))

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['prepare','plan']);parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
 if args.stage=='prepare':prepare()
 else:plan(args.workers)
