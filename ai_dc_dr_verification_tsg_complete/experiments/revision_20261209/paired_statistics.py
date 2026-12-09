#!/usr/bin/env python3
"""Date-paired risk, business and timing statistics on complete frozen panels."""
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[name]='1'
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];R=P/'results/revision_20261209';O=R/'paired_statistics';O.mkdir(parents=True,exist_ok=True)
SEED=20261209;NBOOT=2000;DAYS=np.arange(56,121)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def indices():
 rng=np.random.default_rng(SEED);starts=rng.integers(0,len(DAYS),size=(NBOOT,10))
 return ((starts[:,:,None]+np.arange(7))%len(DAYS)).reshape(NBOOT,-1)[:,:len(DAYS)]
def metrics(a):
 # Last axis: false, under, overlap, submitted, reference, squared error, cells.
 false,under,over,claim,ref,sq,cells=np.moveaxis(a,-1,0)
 k=int(np.ceil(.1*a.shape[-2]));den=(claim+ref).sum(axis=-1)
 return {'mean_excess_kwh':false.mean(axis=-1),'tail_excess_kwh':np.sort(false,axis=-1)[...,-k:].mean(axis=-1),
 'mean_under_kwh':under.mean(axis=-1),'pooled_f1':np.divide(2*over.sum(axis=-1),den,out=np.zeros_like(den,dtype=float),where=den>0),
 'rmse_mw':np.sqrt(sq.sum(axis=-1)/cells.sum(axis=-1))}
def forecast():
 source=R/'calibration/daily_metrics.csv';df=pd.read_csv(source);cols=['false_kwh','under_kwh','overlap_kwh','claimed_kwh','reference_kwh','squared_error','cells'];ix=indices();rows=[]
 pairs=[('CoherentMSE','PooledMSE'),('CoherentOverlap','CoherentMSE'),('PooledOverlap','PooledMSE')]
 for method,baseline in pairs:
  aligned=[]
  for name in (method,baseline):
   g=df[df.method.eq(name)].set_index('day').reindex(DAYS)
   if len(g)!=65 or g[cols].isna().any().any():raise ValueError('Incomplete paired forecast population')
   aligned.append(g[cols].to_numpy(float))
  ma,mb=map(metrics,aligned);ba,bb=(metrics(x[ix]) for x in aligned)
  for metric in ma:
   interval=np.quantile(ba[metric]-bb[metric],[.025,.975]);rows.append(dict(method=method,baseline=baseline,metric=metric,difference=float(ma[metric]-mb[metric]),lower95=float(interval[0]),upper95=float(interval[1]),dates=65,block_days=7,bootstrap_samples=NBOOT))
 pd.DataFrame(rows).to_csv(O/'forecast_intervals.csv',index=False)
 return dict(path=str(source.relative_to(P)),sha256=digest(source))
def contracts():
 core=R/'evidence/scored_offers.csv';extra=R/'market_closure/scored_offers.csv';df=pd.read_csv(core);complete=extra.exists() and len(pd.read_csv(extra))==520
 if complete:df=pd.concat([df[~df.method.eq('DCMarketSpatial')],pd.read_csv(extra)],ignore_index=True)
 df=df[df.target_jobs.eq(8)].copy();rows=[];ix=indices()
 for (domain,scope),group in df.groupby(['data_domain','service_scope']):
  for baseline in ('ProposedFixed','JointSpatial','PooledSpatial','DCMarketSpatial'):
   left=group[group.method.eq('ProposedSpatial')].set_index(['day','regime']).sort_index();right=group[group.method.eq(baseline)].set_index(['day','regime']).sort_index()
   if len(left)!=130 or len(right)!=130:continue
   if not left.index.equals(right.index):raise ValueError('Unmatched condition keys')
   for field in ('offered_quantity_mwh','input_sha256','mean_risk_budget_mwh','tail_risk_budget_mwh','accuracy_budget_mw2'):
    if field in left and field in right:
     available=left[field].notna() & right[field].notna()
     if not (left.loc[available,field]==right.loc[available,field]).all():raise ValueError('Unmatched physical inputs: '+field)
     # Early screened/unavailable rows may lack a derived budget field; retain them.
     if field in ('offered_quantity_mwh','input_sha256') and not available.all():
      empty=left.actual_jobs.fillna(0).eq(0) & right.actual_jobs.fillna(0).eq(0) & ~left.commit_pre & ~right.commit_pre
      if (~available & ~empty).any():raise ValueError('Missing frozen input identity outside an empty declared cohort')
   def business(x):
    settled=x.settled.astype(bool);committed=x.commit_pre.astype(bool)
    return pd.DataFrame({'settled_energy_mwh':x.offered_quantity_mwh*settled,'committed_count':committed.astype(int),'settled_count':settled.astype(int),
      'settled_margin_usd':x.realized_net_margin_usd.fillna(0).where(settled,0),'paid_all_committed_mwh':x.realized_paid_mwh.fillna(0).where(committed,0)},index=x.index).groupby(level='day').sum().reindex(DAYS,fill_value=0)
   diff=business(left)-business(right)
   for metric in diff:
    delta=diff[metric].to_numpy(float);lo,hi=np.quantile(delta[ix].sum(axis=1),[.025,.975]);rows.append(dict(data_domain=domain,service_scope=scope,method='ProposedSpatial',baseline=baseline,metric=metric,difference=float(delta.sum()),lower95=float(lo),upper95=float(hi),dates=65,paired_conditions=130,block_days=7,bootstrap_samples=NBOOT))
 pd.DataFrame(rows).to_csv(O/'contract_intervals.csv',index=False)
 return dict(supplementary_market_complete=complete,contract_comparisons=len(rows),sources=[dict(path=str(f.relative_to(P)),sha256=digest(f)) for f in ([core,extra] if complete else [core])])
def timing():
 src=P/'results/revision_20261208_r2/contracts/cells';cells=[];methods=[]
 for path in sorted(src.glob('*.json')):
  x=json.loads(path.read_text());rs=x.get('rows',[])
  if not rs:continue
  row=rs[0];cells.append(dict(cell=path.name,target_jobs=row['target_jobs'],actual_jobs=row.get('actual_jobs'),day=row['day'],regime=row['regime'],complete_cell_seconds=x.get('timing',{}).get('seconds'),rows=len(rs),file_sha256=digest(path)))
  for r in rs:
   methods.append({k:r.get(k) for k in ('target_jobs','actual_jobs','day','regime','method','data_domain','service_scope','elapsed_seconds','planning_status','master_variables','task_blocks','objective_lower','objective_upper','absolute_gap','oracle_ac_calls','oracle_soc_calls','oracle_ac_seconds','oracle_soc_seconds')})
 pd.DataFrame(cells).to_csv(O/'cell_runtime_inventory.csv',index=False);pd.DataFrame(methods).to_csv(O/'method_runtime_inventory.csv',index=False)
 return dict(cells=len(cells),individual_method_rows=len(methods),runtime_scope='Recovered per-cell timings; shared workload and electrical caches are not double counted; screened larger cohorts are retained')
def main():
 manifest=dict(seed=SEED,bootstrap='circular seven-date block resampling; methods and network regimes remain paired',exploratory_retrospective=True,forecast=forecast(),contracts=contracts(),timing=timing(),code_sha256=digest(Path(__file__)))
 (O/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
