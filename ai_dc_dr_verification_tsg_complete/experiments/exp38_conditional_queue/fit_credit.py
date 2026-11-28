#!/usr/bin/env python3
from pathlib import Path
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import sys,json,time
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'code/src'))
from aicdr.nov29_credit_calibration import fit_credit_overlap
from aicdr.verification_rebuild import credit_metrics,tail_mean,paired_bootstrap_intervals
p=Path(__file__).resolve().parent/'results';out=Path(__file__).resolve().parent/'diagnostics/gate_credit_optimization';out.mkdir(exist_ok=True)
src=ROOT/'experiments/exp34_independent_verification/results/state_v4';original=np.load(src/'state_conditioned_profiles.npz')
selection=json.loads((p/'selection.json').read_text());selected=selection['selected'];new=np.load(p/(selected+'_profiles.npz'))['mean']
c=np.concatenate([original['basis_profiles'][...,:-1],new[...,None],np.zeros_like(new[...,None])],axis=-1)
b=original['no_event_truth'];m=original['event_meter']
frozen=json.loads((src/'frozen_risk_weights.json').read_text())['fits']['Joint_0.75'];mean=frozen['total_budget'];tail=frozen['tail_budget']
protocol={'method':'Exact positive-part MILP and globally converged Dinkelbach validation F1 maximization','calibration_days':[40,56],'evaluation_days':[56,121],'budgets_source':'Existing state_v4 Joint_0.75 frozen validation budgets','mean_budget_mwh':mean,'tail_budget_mwh':tail,'validation_selection':'Uses ConditionalQueue window selected previously by validation MSE','time_limit_per_inner_problem_seconds':45,'cpu_threads':1,'selection_warning':'All evaluated dates were used in previous project revisions; retrospective only.'}
protocol_path=out/'protocol.json'
if protocol_path.exists():
 existing_protocol=json.loads(protocol_path.read_text())
 for key in ('information_domain','selection','evaluation_days'):
  if key in protocol and existing_protocol.get(key)!=protocol[key]:raise RuntimeError('Protocol changed; use a separate experiment output')
else:protocol_path.write_text(json.dumps(protocol,indent=2)+'\n')
fits={};forecasts={};rows=[];summary=[]
for name,tb,cb in [('F1Projection',None,None),('F1Mean',mean,None),('F1Joint',mean,tail)]:
 fit=fit_credit_overlap(c[:16],b[:16],m[:16],tb,cb)
 fits[name]=fit;(out/'fits.json').write_text(json.dumps(fits,indent=2)+'\n');print(name,json.dumps(fit),flush=True)
 if not fit['success']:continue
 forecast=np.tensordot(c,np.array(fit['weights']),axes=([-1],[0]));forecasts[name]=forecast
 for i,day in enumerate(range(40,125)):
  row=credit_metrics(forecast[i],b[i],m[i]);row.update(method=name,day=day,split='validation' if day<56 else 'evaluation_retrospective' if day<121 else 'extension_retrospective');rows.append(row)
 daily=pd.DataFrame(rows)
 for split,lo,hi in [('validation',40,56),('evaluation_retrospective',56,121),('extension_retrospective',121,125)]:
  metric=credit_metrics(forecast[lo-40:hi-40],b[lo-40:hi-40],m[lo-40:hi-40]);dd=daily[(daily.method==name)&(daily.split==split)]
  summary.append({'method':name,'split':split,'days':hi-lo,'nrmse':metric['nrmse'],'mean_false_credit_mwh':dd.false_credit_mwh.mean(),'tail90_false_credit_mwh':tail_mean(dd.false_credit_mwh.to_numpy()),'mean_under_credit_mwh':dd.under_credit_mwh.mean(),'f1':metric['f1'],'precision':metric['precision'],'recall':metric['recall']})
 pd.DataFrame(summary).to_csv(out/'summary_metrics.csv',index=False);daily.to_csv(out/'daily_metrics.csv',index=False)
np.savez_compressed(out/'forecasts.npz',**forecasts)
if 'F1Joint' in forecasts:
 combined=pd.concat([pd.read_csv(p/'daily_metrics.csv'),pd.DataFrame(rows)],ignore_index=True)
 paired_bootstrap_intervals(combined,'F1Joint',['F1Mean','F1Projection','QueueJoint_0.75','Previous_Joint_0.75','Previous_MeterPersistence']).to_csv(out/'paired_confidence_intervals.csv',index=False)
print(pd.DataFrame(summary).to_string(index=False),flush=True)
