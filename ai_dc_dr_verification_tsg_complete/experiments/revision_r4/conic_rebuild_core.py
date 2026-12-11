#!/usr/bin/env python3
"""Recompute and persist all unique conic cost witnesses for audited AC paths."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,time,hashlib
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.revision.ac_relaxation import ACRelaxation
from aicdr.revision.dual_verifier import verify_conic_cost_dual
from pypower.case9 import case9
from pypower.idx_brch import RATE_A,BR_STATUS
O=P/'results/revision_r4/reverified_core/conic_certificates';O.mkdir(parents=True,exist_ok=True)

def main():
 start=time.perf_counter();evidence=pd.read_csv(P/'results/revision_r4/reverified_core/electrical_verification.csv');unique=evidence.drop_duplicates('trajectory_sha256');records=[];total=0;paths=[]
 for (regime,topology),group in unique.groupby(['regime','topology']):
  name=f'{regime}_topology{topology}';output=O/(name+'.npz');catalog={};trajectory_maps=[]
  for r in group.itertuples(index=False):
   with np.load(P/r.path) as z:
    prefix='intact' if topology==-1 else f'outage{topology}';loads=z[prefix+'_loads'];pg=z[prefix+'_pg'];c=case9()['gencost'][:,4:7];cost=.25*(c[:,0]*pg*pg+c[:,1]*pg+c[:,2]).sum(axis=1);indices=[]
    for load,upper in zip(loads,cost):
     key=np.ascontiguousarray(load).tobytes()
     if key not in catalog:catalog[key]=[len(catalog),load.copy(),float(upper)]
     else:catalog[key][2]=min(catalog[key][2],float(upper))
     indices.append(catalog[key][0])
    trajectory_maps.append((r.path,r.trajectory_sha256,indices,float(cost.sum())))
  print('Conic catalog',name,'unique loads',len(catalog),'paths',len(group),flush=True)
  c=case9();c['branch'][:,RATE_A]*=1. if regime=='nominal' else .7
  if topology>=0:c['branch'][topology,BR_STATUS]=0
  model=ACRelaxation(c,1);loads=np.stack([v[1] for v in catalog.values()]);upper=np.array([v[2] for v in catalog.values()]);duals=[];lower=[];correction=[];parity=[]
  for i,load in enumerate(loads):
   cert=model.solve(load[None]);independent=verify_conic_cost_dual(model,load[None],cert.dual)
   if independent['lower_cost_usd']>upper[i]+2e-5:raise ArithmeticError('Conic lower cost exceeds feasible AC witness')
   duals.append(cert.dual);lower.append(independent['lower_cost_usd']);correction.append(independent['residual_correction_usd']);parity.append(abs(independent['lower_cost_usd']-cert.lower_cost_usd))
  np.savez_compressed(output,loads=loads,dual=np.stack(duals),lower_cost_usd=np.asarray(lower),feasible_cost_upper_usd=upper,residual_correction_usd=np.asarray(correction),generator_cost=c['gencost'])
  for path,digest,indices,cost in trajectory_maps:paths.append(dict(path=path,trajectory_sha256=digest,regime=regime,topology=int(topology),reference_cost_lower_usd=float(np.asarray(lower)[indices].sum()),feasible_policy_cost_usd=cost,intervals=len(indices)))
  total+=len(loads);records.append(dict(regime=regime,topology=int(topology),unique_loads=len(loads),complete_paths=len(group),minimum_primal_dual_slack_usd=float((upper-np.asarray(lower)).min()),maximum_independent_recompute_difference_usd=max(parity),certificate_file=str(output.relative_to(P)),certificate_sha256=hashlib.sha256(output.read_bytes()).hexdigest()))
  (O/'progress.json').write_text(json.dumps(dict(completed_networks=len(records),total_networks=14,unique_loads_completed=total),indent=2))
 pd.DataFrame(paths).to_csv(O/'trajectory_cost_bounds.csv',index=False);pd.DataFrame(records).to_csv(O/'network_summary.csv',index=False)
 result=dict(unique_load_certificates=total,network_domains=len(records),complete_paths=len(paths),maximum_independent_recompute_difference_usd=max(r['maximum_independent_recompute_difference_usd'] for r in records),minimum_lower_vs_feasible_slack_usd=min(r['minimum_primal_dual_slack_usd'] for r in records),elapsed_seconds=time.perf_counter()-start,all_duals_persisted=True,independent_dual_verifier_calls=total,global_ac_optimality_claimed=False)
 (O/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
