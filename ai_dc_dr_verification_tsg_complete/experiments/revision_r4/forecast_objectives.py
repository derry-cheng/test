#!/usr/bin/env python3
"""Frozen-objective chronological refits; original F1 and full test denominator."""
from common import *
import numpy as np,pandas as pd,time
from aicdr.certified_calibration import fit_certified_weights,coherent_rank_basis
from aicdr.contract_v2.forecast import fit_credit_objective
from aicdr.verification_rebuild import credit_metrics,tail_mean
R=O/'forecast';R.mkdir(exist_ok=True)

def main():
 start=time.perf_counter();D=P/'results/exp44_causal_trajectory';base=P/'experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz'
 old=np.load(base);y=old['no_event_truth'];meter=old['event_meter'];days=old['days'];bm,bt=json.loads((D/'fits.json').read_text())['budgets_mwh']
 specs=json.loads((P/'experiments/exp44_causal_trajectory/protocol.json').read_text())['candidate_specs']
 pending=[old[n]-meter for n in ('EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28')]
 pending +=[np.load(D/(c['name']+'.npz'))['pending_mean'] for c in specs]
 plain=np.stack(pending+[np.zeros_like(meter)],axis=-1)
 labels=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv');availability=labels[labels.label_valid].groupby('day').time_end.max()
 initial=np.array([(40<=d<56 and availability.loc[d]<=21193772+56*86400) for d in days])
 validation={c['name']:float(np.mean((np.load(D/(c['name']+'.npz'))['pending_mean'][initial]+meter[initial]-y[initial])**2)) for c in specs}
 chosen=min(validation,key=validation.get);rank=coherent_rank_basis(np.load(D/(chosen+'.npz'))['pending_scenarios'])
 families={'Pooled':meter[...,None]+plain,'Coherent':meter[...,None]+np.concatenate((plain[...,:-1],rank,plain[...,-1:]),axis=-1)}
 methods=['MSE','Absolute','Fractional'];pred={n+k:np.full_like(y,np.nan) for n in families for k in methods}
 dump(R/'protocol_frozen.json',dict(source_sha256=sha(__file__),algorithm_sha256=sha(P/'code/src/aicdr/contract_v2/forecast.py'),primary_days=[56,120],extension_days=[121,124],unseen_holdout=False,history_days=28,mean_budget_mwh=bm,tail_budget_mwh=bt,selected_law=chosen,methods=methods,selection_validation=validation,original_f1_definition=True,all_evaluation_dates_retained=True))
 records=[];daily=[]
 for i,day in enumerate(days):
  if not 56<=day<=124:continue
  cutoff=21193772+int(day)*86400+16*3600
  hist=np.array([(d<day and d>=max(40,int(day)-28) and d in availability.index and availability[d]<=cutoff) for d in days])
  for family,basis in families.items():
   for kind in methods:
    fit=fit_certified_weights(basis[hist],y[hist],meter[hist],bm,bt) if kind=='MSE' else fit_credit_objective(basis[hist],y[hist],meter[hist],bm,bt,objective=kind.lower())
    key=family+kind;p=np.tensordot(basis[i],np.asarray(fit['weights']),axes=([-1],[0]));pred[key][i]=p
    fit.update(method=key,day=int(day),history_days=days[hist].tolist(),latest_label_time=float(availability.loc[days[hist]].max()),cutoff_seconds=cutoff);records.append(fit)
    q=np.maximum(p-meter[i],0);q0=np.maximum(y[i]-meter[i],0)
    daily.append(dict(day=int(day),method=key,false_kwh=float(np.maximum(q-q0,0).sum()*.25*1000),under_kwh=float(np.maximum(q0-q,0).sum()*.25*1000),overlap_kwh=float(np.minimum(q,q0).sum()*.25*1000),claimed_kwh=float(q.sum()*.25*1000),reference_kwh=float(q0.sum()*.25*1000),squared_error=float(((p-y[i])**2).sum()),cells=p.size))
  print('forecast',int(day)-55,'/69',round((int(day)-55)/69*100,1),'%',round(time.perf_counter()-start,2),'s',flush=True)
 dump(R/'fit_records.json',records);table=[]
 for domain,mask in [('primary',(days>=56)&(days<=120)),('previously_examined_extension',(days>=121)&(days<=124))]:
  for name,p in pred.items():
   mm=credit_metrics(p[mask],y[mask],meter[mask]);loss=np.maximum(p[mask]-np.maximum(y[mask],meter[mask]),0).sum(axis=(1,2))*.25
   table.append(dict(domain=domain,method=name,dates=int(mask.sum()),nrmse=mm['nrmse'],pooled_f1=mm['f1'],mean_excess_kwh=mm['false_credit_mwh']/mask.sum()*1000,tail_excess_kwh=tail_mean(loss)*1000,mean_under_kwh=mm['under_credit_mwh']/mask.sum()*1000,mean_budget_kwh=bm*1000,tail_budget_kwh=bt*1000))
 mask=(days>=56)&(days<=124);np.savez_compressed(R/'predictions.npz',days=days[mask],truth=y[mask],meter=meter[mask],**{k:v[mask] for k,v in pred.items()})
 pd.DataFrame(daily).to_csv(R/'daily_metrics.csv',index=False);pd.DataFrame(table).to_csv(R/'summary.csv',index=False)
 dump(R/'run_manifest.json',dict(fit_count=len(records),elapsed_seconds=time.perf_counter()-start,maximum_future_label_violation_seconds=max(r['latest_label_time']-r['cutoff_seconds'] for r in records),maximum_calibration_violation_mwh=max(r['maximum_violation_mwh'] for r in records),predictions_sha256=sha(R/'predictions.npz'),raw_f1_above_point_nine=any(r['domain']=='primary' and r['pooled_f1']>.9 for r in table)))
 print(pd.DataFrame(table).to_string(index=False),flush=True)
if __name__=='__main__':main()
