#!/usr/bin/env python3
"""Completed-cohort, risk-constrained overlap calibration on the frozen trace.

The algorithm uses exact convex subproblems, an independently declared 10%
accuracy allowance, and no evaluation-label-based hyperparameter selection.
This remains retrospective development on previously inspected dates.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,time
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.certified_calibration import fit_certified_weights,fit_overlap_with_mse,coherent_rank_basis
from aicdr.verification_rebuild import credit_metrics,tail_mean
O=P/'results/revision_20261209/calibration';O.mkdir(parents=True,exist_ok=True)

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

def main():
 start=time.perf_counter();D=P/'results/exp44_causal_trajectory';basefile=P/'experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz'
 old=np.load(basefile);y=old['no_event_truth'];meter=old['event_meter'];days=old['days'];bm,bt=json.loads((D/'fits.json').read_text())['budgets_mwh']
 specs=json.loads((P/'experiments/exp44_causal_trajectory/protocol.json').read_text())['candidate_specs']
 pending=[old[n]-meter for n in ('EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28')]
 pending += [np.load(D/(c['name']+'.npz'))['pending_mean'] for c in specs]
 plain=np.stack(pending+[np.zeros_like(meter)],axis=-1)
 labels=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv');availability=labels[labels.label_valid].groupby('day').time_end.max()
 initial=np.array([(40<=d<56 and availability.loc[d]<=21193772+56*86400) for d in days])
 validation={c['name']:float(np.mean((np.load(D/(c['name']+'.npz'))['pending_mean'][initial]+meter[initial]-y[initial])**2)) for c in specs}
 chosen=min(validation,key=validation.get);rank=coherent_rank_basis(np.load(D/(chosen+'.npz'))['pending_scenarios'])
 family={'Pooled':meter[...,None]+plain,'Coherent':meter[...,None]+np.concatenate((plain[...,:-1],rank,plain[...,-1:]),axis=-1)}
 protocol=dict(days=list(range(56,121)),history_days=28,mse_allowance=1.10,mean_budget_mwh=bm,tail_budget_mwh=bt,tail_level=.9,dt_hours=.25,information='Only completed prior cohorts at each event gate; conditional common-meter boundary',selected_law=chosen,selection_days=days[initial].tolist(),selection_validation_mse=validation,prior_evaluation_exposure=True,unseen_holdout=False,objectives=['squared_error','credit_overlap'],same_physical_inputs=True,source_sha256=sha(__file__),candidate_source_sha256=sha(basefile))
 dump(O/'protocol_frozen.json',protocol)
 predictions={n+k:np.full_like(y,np.nan) for n in family for k in ('MSE','Overlap')};records=[];daily=[]
 for i,day in enumerate(days):
  if not 56<=day<=120:continue
  cutoff=21193772+int(day)*86400+16*3600
  hist=np.array([(d<day and d>=max(40,int(day)-28) and d in availability.index and availability[d]<=cutoff) for d in days])
  for name,basis in family.items():
   mse=fit_certified_weights(basis[hist],y[hist],meter[hist],bm,bt)
   # A positive accuracy allowance prevents the minimum-MSE degeneracy.
   overlap=fit_overlap_with_mse(basis[hist],y[hist],meter[hist],bm,bt,max(1.1*mse['calibration_mse_mw2'],1e-16))
   for kind,fit in [('MSE',mse),('Overlap',overlap)]:
    key=name+kind;p=np.tensordot(basis[i],np.asarray(fit['weights']),axes=([-1],[0]));predictions[key][i]=p
    fit.update(method=key,day=int(day),history_days=days[hist].tolist(),latest_label_time=float(availability.loc[days[hist]].max()),cutoff_seconds=cutoff);records.append(fit)
    q=np.maximum(p-meter[i],0);q0=np.maximum(y[i]-meter[i],0);false=float(np.maximum(q-q0,0).sum()*.25);under=float(np.maximum(q0-q,0).sum()*.25)
    daily.append(dict(day=int(day),method=key,false_kwh=false*1000,under_kwh=under*1000,overlap_kwh=float(np.minimum(q,q0).sum()*.25*1000),claimed_kwh=float(q.sum()*.25*1000),reference_kwh=float(q0.sum()*.25*1000),squared_error=float(((p-y[i])**2).sum()),cells=p.size))
  dump(O/'fit_records.json',records)
  print('calibration',int(day)-55,'/65',round((int(day)-55)/65*100,1),'%', 'elapsed',round(time.perf_counter()-start,1),flush=True)
 ix=(days>=56)&(days<=120);np.savez_compressed(O/'predictions.npz',days=days[ix],truth=y[ix],meter=meter[ix],**{k:p[ix] for k,p in predictions.items()})
 table=[]
 for method,p in predictions.items():
  mm=credit_metrics(p[ix],y[ix],meter[ix]);loss=np.maximum(p[ix]-np.maximum(y[ix],meter[ix]),0).sum(axis=(1,2))*.25
  table.append(dict(method=method,dates=int(ix.sum()),nrmse=mm['nrmse'],pooled_f1=mm['f1'],mean_excess_kwh=mm['false_credit_mwh']/65*1000,tail_excess_kwh=tail_mean(loss)*1000,mean_under_kwh=mm['under_credit_mwh']/65*1000,mean_budget_kwh=bm*1000,tail_budget_kwh=bt*1000))
 pd.DataFrame(daily).to_csv(O/'daily_metrics.csv',index=False);pd.DataFrame(table).to_csv(O/'summary.csv',index=False)
 dump(O/'run_manifest.json',dict(elapsed_seconds=time.perf_counter()-start,fit_count=len(records),maximum_future_label_violation_seconds=max(r['latest_label_time']-r['cutoff_seconds'] for r in records),predictions_sha256=sha(O/'predictions.npz'),source_sha256=sha(__file__),optimization='Convex QP and Dinkelbach SOCP; no metaheuristic'))
 print(pd.DataFrame(table).to_string(index=False),flush=True)
if __name__=='__main__':main()
