#!/usr/bin/env python3
"""Declared stochastic-model check of the date-block certificate, not trace data."""
from pathlib import Path
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import sys,json,time
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.revision.grouped_risk import certify_grouped_paid_risk
O=P/'results/revision_20261209/risk_certificate';O.mkdir(parents=True,exist_ok=True)
cfg=dict(replications=400,dates=1040,opportunities_per_date=2,policy_count=2,seed=20261209,gamma=.9,delta_risk=.05,
         model='Two bounded loss levels, time-varying probability and Markov feedback; common within-date uniform; gates fixed from past state',
         physical_bound=1.,loss_levels=[.01,.4],checkpoints=[65,260,1040],trace_data=False)
(O/'protocol.json').write_text(json.dumps(cfg,indent=2));rng=np.random.default_rng(cfg['seed']);start=time.monotonic();records=[]
for rep in range(cfg['replications']):
 n=cfg['dates'];prob=np.zeros(n);shock=np.zeros(n,bool);a=np.ones((n,2,2),bool);y=np.empty((n,2,2));previous=False
 for h in range(n):
  base=.01 if (h//130)%2==0 else .025;p=base+.08*previous
  prob[h]=p;a[h,:,1]=not previous
  previous=bool(rng.random()<p);shock[h]=previous;y[h,:,:]=.4 if previous else .01
 out=certify_grouped_paid_risk(y,a,contract_bound=1.)
 count=np.cumsum(a.sum(1),axis=0);p_sum=np.cumsum((a*prob[:,None,None]).sum(1),axis=0)
 with np.errstate(divide='ignore',invalid='ignore'):
  mix=p_sum/count;true_mean=.01+.39*mix;true_cvar=.01+.39*np.minimum(1.,mix/.1)
 ok=count>0;mean_bad=(out['mean_upper']+1e-12<true_mean)&ok;tail_bad=(out['cvar_upper']+1e-12<true_cvar)&ok
 for day in cfg['checkpoints']:
  for k in range(2):records.append(dict(replication=rep,dates=day,policy=['all','history_gated'][k],admitted=int(count[day-1,k]),
   true_predictable_mean=true_mean[day-1,k],true_predictable_cvar=true_cvar[day-1,k],mean_upper=out['mean_upper'][day-1,k],cvar_upper=out['cvar_upper'][day-1,k],
   any_prefix_mean_violation=bool(mean_bad[:day].any()),any_prefix_cvar_violation=bool(tail_bad[:day].any())))
 if (rep+1)%100==0:print('Coverage simulations',rep+1,'/',cfg['replications'],flush=True)
d=pd.DataFrame(records);d.to_csv(O/'replications.csv',index=False)
s=d.groupby(['dates','policy'],as_index=False).agg(replications=('replication','size'),mean_upper=('mean_upper','mean'),cvar_upper=('cvar_upper','mean'),mean_target=('true_predictable_mean','mean'),cvar_target=('true_predictable_cvar','mean'),any_mean_violation_rate=('any_prefix_mean_violation','mean'),any_cvar_violation_rate=('any_prefix_cvar_violation','mean'))
s.to_csv(O/'summary.csv',index=False);(O/'run.json').write_text(json.dumps(dict(elapsed_seconds=time.monotonic()-start,all_rows=len(d)),indent=2));print(s.to_string(index=False))
