#!/usr/bin/env python3
"""Frozen validation then 69 chronological complete-cohort fits per model."""
from common import *
import numpy as np,pandas as pd,time
from aicdr.contract_v2.functional_calibration import predict_functional
from aicdr.contract_v2.fractional_calibration import fit_overlap_cone
from aicdr.verification_rebuild import credit_metrics,tail_mean
R=O/'fractional_forecast';R.mkdir(exist_ok=True)

def locate(relative):
 p=P/relative
 if p.exists():return p
 pieces=Path(relative).parts
 alt=P/'results/legacy'/Path(*pieces[1:])
 if alt.exists():return alt
 raise FileNotFoundError(relative)

def main():
 began=time.perf_counter();D=P/'results/exp44_causal_trajectory'
 source=locate('experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz')
 old=np.load(source);y=old['no_event_truth'];meter=old['event_meter'];days=old['days'];credit=np.maximum(y-meter,0.)
 bm,bt=json.loads((D/'fits.json').read_text())['budgets_mwh']
 specs=json.loads((P/'experiments/exp44_causal_trajectory/protocol.json').read_text())['candidate_specs']
 names=['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28']+[s['name'] for s in specs]
 pending=[np.maximum(old[n]-meter,0) for n in names[:4]]+[np.maximum(np.load(D/(s['name']+'.npz'))['pending_mean'],0) for s in specs]
 X=np.stack(pending,axis=-1)
 labelpath=locate('experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv')
 labels=pd.read_csv(labelpath);availability=labels[labels.label_valid].groupby('day').time_end.max()
 def eligible(day):
  cutoff=21193772+int(day)*86400+16*3600
  return np.array([(d<day and d>=max(40,int(day)-28) and d in availability.index and availability[d]<=cutoff) for d in days])
 scale=max(float(np.sqrt(np.mean(credit[eligible(56)]**2))),1e-8)
 protocol=dict(primary_days=[56,120],secondary_days=[121,124],retrospective=True,new_unseen_dates=False,
  names=names,models={'OverlapCone':1,'OverlapTemporal':3},ridge_grid=[1.,2.,4.],validation_days=[int(d) for d in days[eligible(56)] if eligible(int(d)).sum()>=2][-3:],
  mean_budget_mwh=bm,tail_budget_mwh=bt,scale=scale,source_sha256=sha(source),label_sha256=sha(labelpath),
  code_sha256=sha(__file__),implementation_sha256=sha(P/'code/src/aicdr/contract_v2/fractional_calibration.py'),selection='maximum mean energy-overlap F1 on completed pre-day56 validation dates; cone mass 1/2/4',all_dates_retained=True)
 dump(R/'protocol_frozen.json',protocol)
 validation=[]
 for name,knots in protocol['models'].items():
  for ridge in protocol['ridge_grid']:
   score=0.;used=0
   for vd in protocol['validation_days']:
    i=int(np.flatnonzero(days==vd)[0]);h=eligible(vd)
    if availability.get(vd,np.inf)>21193772+56*86400+16*3600:continue
    fit=fit_overlap_cone(X[h],credit[h],bm,bt,knots=knots,mass=ridge,scale=scale)
    pr=predict_functional(X[i:i+1],fit)[0];score-=float(2*np.minimum(pr,credit[i]).sum()/max((pr+credit[i]).sum(),1e-20));used+=1
   validation.append(dict(model=name,knots=knots,mass=ridge,sse=score,validation_dates=used))
 selected={name:min([v for v in validation if v['model']==name and v['validation_dates']],key=lambda v:v['sse'])['mass'] for name in protocol['models']}
 dump(R/'validation_frozen.json',dict(validation=validation,selected=selected,fit_before_evaluation_outcomes=True))
 records=[];daily=[];pred={name:np.full_like(y,np.nan) for name in selected}
 for i,day in enumerate(days):
  if not 56<=day<=124:continue
  h=eligible(day)
  for name,knots in protocol['models'].items():
   fit=fit_overlap_cone(X[h],credit[h],bm,bt,knots=knots,mass=selected[name],scale=scale)
   q=predict_functional(X[i:i+1],fit)[0];p=meter[i]+q;pred[name][i]=p
   fit.update(model=name,day=int(day),history=days[h].tolist(),latest_label=float(availability.loc[days[h]].max()),cutoff=float(21193772+int(day)*86400+16*3600));records.append(fit)
   q0=credit[i];daily.append(dict(model=name,day=int(day),false_kwh=float(np.maximum(q-q0,0).sum()*.25*1000),under_kwh=float(np.maximum(q0-q,0).sum()*.25*1000),overlap_kwh=float(np.minimum(q,q0).sum()*.25*1000),claimed_kwh=float(q.sum()*.25*1000),reference_kwh=float(q0.sum()*.25*1000),squared_error=float(((p-y[i])**2).sum()),cells=p.size))
  if (day-55)%10==0:print('FUNCTIONAL',day-55,'/69',round(time.perf_counter()-began,2),'s',flush=True)
 summary=[]
 for domain,mask in [('primary',(days>=56)&(days<=120)),('retrospective_extension',(days>=121)&(days<=124))]:
  for name,p in pred.items():
   mm=credit_metrics(p[mask],y[mask],meter[mask]);loss=np.maximum(p[mask]-np.maximum(y[mask],meter[mask]),0).sum(axis=(1,2))*.25
   summary.append(dict(domain=domain,model=name,dates=int(mask.sum()),nrmse=mm['nrmse'],f1=mm['f1'],mean_excess_kwh=float(loss.mean()*1000),tail_excess_kwh=float(tail_mean(loss)*1000),mean_under_kwh=mm['under_credit_mwh']/mask.sum()*1000))
 mask=(days>=56)&(days<=124);np.savez_compressed(R/'predictions.npz',days=days[mask],truth=y[mask],meter=meter[mask],**{k:v[mask] for k,v in pred.items()})
 pd.DataFrame(daily).to_csv(R/'daily_metrics.csv',index=False);pd.DataFrame(summary).to_csv(R/'summary.csv',index=False);dump(R/'fit_records.json',records)
 dump(R/'manifest.json',dict(fits=len(records),validation_fits=sum(v['validation_dates'] for v in validation),elapsed_seconds=time.perf_counter()-began,maximum_risk_residual=max(r['maximum_violation_mwh'] for r in records),maximum_future_label_seconds=max(r['latest_label']-r['cutoff'] for r in records),predictions_sha256=sha(R/'predictions.npz')))
 print(pd.DataFrame(summary).to_string(index=False),flush=True)
if __name__=='__main__':main()
