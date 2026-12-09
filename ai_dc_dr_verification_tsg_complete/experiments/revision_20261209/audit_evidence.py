#!/usr/bin/env python3
"""Fresh validation of all frozen R2 evidence, with explicit paired denominators."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,time,hashlib
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.revision.cached_verifier import CachedTrajectoryVerifier
from aicdr.revision.grouped_risk import certify_grouped_paid_risk
from pypower.case9 import case9
from pypower.idx_brch import RATE_A,BR_STATUS
O=P/'results/revision_20261209/evidence';O.mkdir(parents=True,exist_ok=True)
SOURCE=P/'results/revision_20261208_r2/contracts'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def finite(v):return float(v) if np.isfinite(v) else None

def main():
 begin=time.perf_counter();cells=sorted((SOURCE/'scored_cells').glob('*.json'));rows=[];hash_checks=0;errors=[];seen_hash={};paths={}
 for cell in cells:
  x=json.loads(cell.read_text());sf=json.loads((SOURCE/'selection_by_cell'/cell.name).read_text())
  if sha(SOURCE/'selected_cells'/cell.name)!=sf['cells'][cell.name]:errors.append('selection '+cell.name)
  for r in x['rows']:
   r['source_cell']=cell.name;rows.append(r)
   for pathkey,hashkey in [('plan_path','plan_sha256'),('realized_ac_path','realized_ac_sha256'),('realized_reference_ac_path','realized_reference_ac_sha256')]:
    if r.get(pathkey):
     name=r[pathkey];digest=seen_hash.setdefault(name,sha(P/name));hash_checks+=1
     if digest!=r[hashkey]:errors.append('hash '+name)
     if pathkey!='plan_path':paths[name]=r['regime']
   if r.get('commit_pre'):
    for w in r.get('electrical_witnesses',[]):
     name=w['path'];digest=seen_hash.setdefault(name,sha(P/name));hash_checks+=1
     if digest!=w['sha256']:errors.append('hash '+name)
     paths[name]=r['regime']
 df=pd.DataFrame(rows);df.drop(columns=['electrical_witnesses','policy_family'],errors='ignore').to_csv(O/'scored_offers.csv',index=False)
 if errors:raise ArithmeticError(str(errors[:10]))
 print('Frozen rows',len(df),'committed',int(df.commit_pre.sum()),'settled',int(df.settled.sum()),'hash checks',hash_checks,flush=True)
 verifier=CachedTrajectoryVerifier();records=[];cache={};costs={};topologies=(-1,1,2,4,5,7,8);array_count=0
 for index,(name,regime) in enumerate(sorted(paths.items()),1):
  with np.load(P/name) as z:
   for topology in topologies:
    pre='intact' if topology==-1 else f'outage{topology}';get=lambda k:z[f'{pre}_{k}'];h=hashlib.sha256(str((regime,topology)).encode())
    vals={k:get(k) for k in ['loads','voltage','pg','qg','initial','terminal','ramp_rates']}
    for a in vals.values():a=np.ascontiguousarray(a);h.update(str((a.shape,a.dtype.str)).encode());h.update(a.tobytes())
    digest=h.hexdigest();reused=digest in cache
    if not reused:
     c=case9();c['branch'][:,RATE_A]*=1. if regime=='nominal' else .7
     if topology>=0:c['branch'][topology,BR_STATUS]=0
     m=verifier.verify(c,vals['loads'],vals['voltage'],vals['pg'],vals['qg'],initial_generation_mw=vals['initial'],terminal_generation_mw=vals['terminal'],ramp_up_mw_per_hour=vals['ramp_rates'],ramp_down_mw_per_hour=vals['ramp_rates'],dt_hours=.25)
     cache[digest]=m
    m=cache[digest];records.append(dict(path=name,topology=topology,regime=regime,trajectory_sha256=digest,intervals=len(vals['loads']),exact_reused=reused,**m));costs[name,topology]=m['generation_cost_usd']
    if not m['certificate_success']:errors.append(name+' '+str(topology))
    array_count+=1
  if index%250==0:print('Electrical paths',index,'/',len(paths),round(index/len(paths)*100,1),'%',flush=True)
 audit=pd.DataFrame(records);audit.to_csv(O/'electrical_verification.csv',index=False)
 # A conservative saving cannot exceed reference feasible-policy cost minus event cost.
 margins=[]
 for r in rows:
  if r.get('realized_electrical_pass') and r.get('realized_ac_path') and r.get('realized_reference_ac_path'):
   diffs=[costs[r['realized_reference_ac_path'],k]-costs[r['realized_ac_path'],k] for k in topologies]
   saving=r['realized_conservative_ac_saving_usd'];slack=min(diffs)-saving
   net=saving-r['resource_cost_usd']-10*r['realized_paid_mwh']
   margins.append(dict(source_cell=r['source_cell'],method=r['method'],domain=r['data_domain'],scope=r['service_scope'],conservative_saving=saving,minimum_policy_saving=min(diffs),lower_bound_slack=slack,margin_recalculation_error=net-r['realized_net_margin_usd']))
   if slack < -2e-5 or abs(net-r['realized_net_margin_usd'])>1e-7:errors.append('cost '+r['source_cell'])
 pd.DataFrame(margins).to_csv(O/'cost_reconciliation.csv',index=False)
 # Paired nested-domain closure and realized migration, preserving all 65 dates.
 small=df[df.target_jobs.eq(8)].copy();summaries=[];paired=[];rng=np.random.default_rng(20261209)
 for (domain,scope,method),g in small.groupby(['data_domain','service_scope','method']):
  committed=g[g.commit_pre];settled=g[g.settled]
  summaries.append(dict(data_domain=domain,service_scope=scope,method=method,offers=len(g),committed=len(committed),settled=len(settled),settled_energy_mwh=float(settled.offered_quantity_mwh.sum()),paid_all_committed_mwh=float(committed.realized_paid_mwh.fillna(0).sum()),paid_excess_all_committed_mwh=float(committed.realized_pay_excess_mwh.fillna(committed.offered_quantity_mwh).sum()),settled_net_margin_usd=float(settled.realized_net_margin_usd.sum()),settled_migrated_jobs=float(settled.realized_migrated_jobs.sum())))
 for (domain,scope),g in small.groupby(['data_domain','service_scope']):
  fs=g[g.method.eq('ProposedFixed')].set_index(['day','regime']);sp=g[g.method.eq('ProposedSpatial')].set_index(['day','regime'])
  if len(fs)!=130 or len(sp)!=130:raise ValueError('Incomplete matched spatial panel')
  if (fs.commit_pre & ~sp.commit_pre).any():errors.append('nested commitment '+domain+scope)
  both=fs.commit_pre & sp.commit_pre
  if ((sp.loc[both,'minimum_policy_margin_usd']-fs.loc[both,'minimum_policy_margin_usd'])<-1e-5).any():errors.append('nested margin '+domain+scope)
  increments=((sp.settled.astype(int)-fs.settled.astype(int))*.01).groupby(level='day').sum().reindex(range(56,121),fill_value=0).to_numpy()
  blocks=rng.integers(0,65,size=(2000,10));indices=((blocks[:,:,None]+np.arange(7))%65).reshape(2000,-1)[:,:65]
  boot=increments[indices].sum(axis=1);lo,hi=np.quantile(boot,[.025,.975])
  paired.append(dict(data_domain=domain,service_scope=scope,days=65,paired_conditions=130,energy_difference_mwh=float(increments.sum()),lower95=float(lo),upper95=float(hi),bootstrap='circular seven-day blocks; regimes paired',bootstrap_samples=2000,precommit_nesting_pass=True))
 pd.DataFrame(summaries).to_csv(O/'contract_summary.csv',index=False);pd.DataFrame(paired).to_csv(O/'spatial_paired_intervals.csv',index=False)
 # Correlated same-day regimes remain one confidence block.
 risk=[]
 for (domain,scope),g in small.groupby(['data_domain','service_scope']):
  methods=sorted(g.method.unique());loss=np.zeros((65,2,len(methods)));admit=np.zeros_like(loss,bool)
  for k,method in enumerate(methods):
   for r in g[g.method.eq(method)].to_dict('records'):
    i=int(r['day'])-56;j=0 if r['regime']=='nominal' else 1;admit[i,j,k]=r['commit_pre'];v=r.get('realized_pay_excess_mwh');loss[i,j,k]=np.nan if v is None or not np.isfinite(v) else v
  certificate=certify_grouped_paid_risk(loss,admit,contract_bound=.01)
  for k,method in enumerate(methods):
   count=int(admit[:,:,k].sum());actual=np.where(admit[:,:,k],np.nan_to_num(loss[:,:,k],nan=.01),0).sum()
   risk.append(dict(data_domain=domain,service_scope=scope,method=method,dates=65,committed=count,mean_paid_excess_upper_input_mwh=actual/count if count else None,mean_predictable_upper_mwh=finite(certificate['mean_upper'][-1,k]),cvar90_predictable_upper_mwh=finite(certificate['cvar_upper'][-1,k]),physical_per_contract_ceiling_mwh=.01,missing_admitted=int(certificate['missing_labels'][-1,k]),replicates_independent=False))
 pd.DataFrame(risk).to_csv(O/'grouped_paid_risk.csv',index=False)
 summary=dict(source_cells=len(cells),offers=len(df),precommitted=int(df.commit_pre.sum()),settled=int(df.settled.sum()),hash_comparisons=hash_checks,unique_hashed_files=len(seen_hash),electrical_files=len(paths),electrical_path_exposures=len(audit),unique_complete_trajectories=len(cache),all_electrical_paths_pass=bool(audit.certificate_success.all()),network_matrix_builds=verifier.network_builds,maximum_nodal_residual_mva=float(audit.maximum_nodal_residual_mva.max()),maximum_apparent_loading=float(audit.maximum_apparent_loading.max()),maximum_ramp_violation_mw=float(audit.maximum_ramp_violation_mw.max()),maximum_boundary_violation_mw=float(audit[['initial_transition_violation_mw','terminal_transition_violation_mw']].max().max()),cost_comparisons=len(margins),minimum_cost_lower_bound_slack=float(min(r['lower_bound_slack'] for r in margins)),error_count=len(errors),errors=errors,elapsed_seconds=time.perf_counter()-begin,rerun_type='Independent saved-trajectory verification and complete-panel statistics; original optimization not rerun',source_code_sha256=sha(__file__))
 dump(O/'audit_summary.json',summary);print(json.dumps(summary,indent=2),flush=True)
 if errors:raise ArithmeticError('Evidence audit detected errors')
if __name__=='__main__':main()
