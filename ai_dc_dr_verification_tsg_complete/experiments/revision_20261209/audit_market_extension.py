#!/usr/bin/env python3
"""Independently certify the strengthened 520-condition DC comparison.

Hash-bound core dual witnesses are reused by exact physical load arrays; new
loads receive stored independently checked dual multipliers. Every original
chronological trajectory and both boundary transitions remain verified.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,time
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.revision.cached_verifier import CachedTrajectoryVerifier
from aicdr.revision.ac_relaxation import ACRelaxation
from aicdr.revision.dual_verifier import verify_conic_cost_dual
from pypower.case9 import case9
from pypower.idx_brch import RATE_A,BR_STATUS
R=P/'results/revision_20261209';O=R/'market_audit';TOP=(-1,1,2,4,5,7,8)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 start=time.perf_counter();O.mkdir(exist_ok=True);rows=[];paths={};hashes={};records=[];bounds={};metadata={};cache={};verifier=CachedTrajectoryVerifier()
 freeze=json.loads((R/'market_closure/selection_frozen.json').read_text())
 for f in sorted((R/'market_closure/scored_cells').glob('*.json')):
  if sha(R/'market_closure/selected_cells'/f.name)!=freeze['cells'][f.name]:raise ValueError('Frozen selection changed')
  for r in json.loads(f.read_text())['rows']:
   rows.append(dict(r,source_cell=f.name))
   if not r.get('commit_pre'):continue
   if sha(P/r['plan_path'])!=r['plan_sha256']:raise ValueError('Task witness changed')
   items=list(r.get('electrical_witnesses',[]))
   for pk,hk in [('realized_ac_path','realized_ac_sha256'),('realized_reference_ac_path','realized_reference_ac_sha256')]:
    if r.get(pk):items.append(dict(path=r[pk],sha256=r[hk]))
   for x in items:
    name=x['path'];hashes.setdefault(name,sha(P/name))
    if hashes[name]!=x['sha256']:raise ValueError('Electrical witness changed')
    paths[name]=r['regime']
 if len(rows)!=520:raise ValueError('Incomplete strengthened comparator')
 costs=case9()['gencost'][:,4:7];network_rows=pd.read_csv(R/'conic_certificates/network_summary.csv');network_records=[];total_loads=0;new_total=0
 for regime in ('nominal','congested'):
  selected=[name for name,rg in paths.items() if rg==regime]
  for topology in TOP:
   prefix='intact' if topology==-1 else f'outage{topology}';core=network_rows[network_rows.regime.eq(regime)&network_rows.topology.eq(topology)].iloc[0]
   corefile=P/core.certificate_file
   if sha(corefile)!=core.certificate_sha256:raise ValueError('Core dual certificate changed')
   with np.load(corefile) as z:lower_by_load={x.tobytes():float(v) for x,v in zip(z['loads'],z['lower_cost_usd'])}
   case=case9();case['branch'][:,RATE_A]*=1. if regime=='nominal' else .7
   if topology>=0:case['branch'][topology,BR_STATUS]=0
   model=None;new=[];seenloads=set();unique_paths=set()
   for name in selected:
    with np.load(P/name) as z:vals={k:z[f'{prefix}_{k}'] for k in ('loads','voltage','pg','qg','initial','terminal','ramp_rates')}
    h=hashlib.sha256(str((regime,topology)).encode())
    for v in vals.values():h.update(str((v.shape,v.dtype.str)).encode());h.update(np.ascontiguousarray(v).tobytes())
    digest=h.hexdigest();reused=digest in cache
    if not reused:
     m=verifier.verify(case,vals['loads'],vals['voltage'],vals['pg'],vals['qg'],initial_generation_mw=vals['initial'],terminal_generation_mw=vals['terminal'],ramp_up_mw_per_hour=vals['ramp_rates'],ramp_down_mw_per_hour=vals['ramp_rates'],dt_hours=.25)
     if not m['certificate_success']:raise ArithmeticError('Full market trajectory failed independent physics')
     lower=[]
     for load in vals['loads']:
      key=load.tobytes();seenloads.add(key)
      if key not in lower_by_load:
       if model is None:model=ACRelaxation(case,1)
       result=model.solve(load[None]);check=verify_conic_cost_dual(model,load[None],result.dual)
       lower_by_load[key]=check['lower_cost_usd'];new.append((load.copy(),result.dual.copy(),check['lower_cost_usd']))
      lower.append(lower_by_load[key])
     lower=float(np.sum(lower));upper=float(m['generation_cost_usd'])
     if lower>upper+2e-5:raise ArithmeticError('Lower bound exceeds feasible trajectory cost')
     cache[digest]=(m,lower,upper)
    m,lower,upper=cache[digest];unique_paths.add(digest);bounds[name,topology]=(lower,upper)
    metadata[name,topology]=(vals['initial'].copy(),vals['terminal'].copy(),vals['ramp_rates'].copy())
    records.append(dict(path=name,regime=regime,topology=topology,trajectory_sha256=digest,exact_reused=reused,reference_cost_lower_usd=lower,feasible_policy_cost_usd=upper,**m))
   if new:
    file=O/f'{regime}_topology{topology}_new_duals.npz';np.savez_compressed(file,loads=np.stack([v[0] for v in new]),dual=np.stack([v[1] for v in new]),lower_cost_usd=np.array([v[2] for v in new]))
   total_loads+=len(seenloads);new_total+=len(new);network_records.append(dict(regime=regime,topology=topology,distinct_loads=len(seenloads),new_stored_duals=len(new),distinct_paths=len(unique_paths),core_certificate=core.certificate_file,core_sha256=core.certificate_sha256))
   print('Market audit',regime,topology,'paths',len(unique_paths),'new duals',len(new),flush=True)
 reconciliation=[];max_boundary=0.
 for r in rows:
  if not r.get('realized_electrical_pass'):continue
  diffs=[]
  for topology in TOP:
   a,b=r['realized_reference_ac_path'],r['realized_ac_path'];diffs.append(bounds[a,topology][0]-bounds[b,topology][1]-1e-6)
   for x,y in zip(metadata[a,topology],metadata[b,topology]):max_boundary=max(max_boundary,float(abs(x-y).max()))
  saving=min(diffs);net=saving-r['resource_cost_usd']-10*r['realized_paid_mwh'];err=max(abs(saving-r['realized_conservative_ac_saving_usd']),abs(net-r['realized_net_margin_usd']))
  if err>2e-5 or (r['settled'] and net<=0):raise ArithmeticError('Market conservative settlement value mismatch')
  reconciliation.append(dict(source_cell=r['source_cell'],conservative_saving_usd=saving,net_margin_usd=net,maximum_difference_usd=err,settled=r['settled']))
 if max_boundary>1e-10:raise ArithmeticError('Reference/event endpoint obligations differ')
 pd.DataFrame(records).to_csv(O/'electrical_verification.csv',index=False);pd.DataFrame(network_records).to_csv(O/'network_summary.csv',index=False);pd.DataFrame(reconciliation).to_csv(O/'cost_reconciliation.csv',index=False)
 summary=dict(offers=520,committed=sum(bool(r['commit_pre']) for r in rows),settled=sum(bool(r['settled']) for r in rows),electrical_files=len(paths),path_references=len(records),distinct_complete_paths=len(cache),distinct_load_certificates=total_loads,new_stored_dual_certificates=new_total,cost_comparisons=len(reconciliation),maximum_cost_difference_usd=max(x['maximum_difference_usd'] for x in reconciliation),maximum_reference_event_boundary_difference_mw=max_boundary,all_checks_pass=True,elapsed_seconds=time.perf_counter()-start,source_sha256=sha(__file__),selection_frozen_sha256=sha(R/'market_closure/selection_frozen.json'))
 (O/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
