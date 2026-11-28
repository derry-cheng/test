#!/usr/bin/env python3
"""Common-meter settlement information domain, separate from gate forecasting."""
from pathlib import Path
from datetime import datetime,timezone
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import sys,json,hashlib
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'code/src'))
from aicdr.nov29_credit_calibration import fit_credit_overlap
from aicdr.verification_rebuild import credit_metrics,tail_mean,fit_reference_weights,paired_bootstrap_intervals
p=Path(__file__).resolve().parent/'results';out=p/'settlement_conditioned';out.mkdir(exist_ok=True)
src=ROOT/'experiments/exp34_independent_verification/results';source=np.load(src/'state_v4/state_conditioned_profiles.npz')
truth=source['no_event_truth'];meter=source['event_meter'];days=source['days']
protocol={'frozen_at_utc':datetime.now(timezone.utc).isoformat(),'information_domain':'Post-event settlement with identically observed nonresponsive carry-in load for every comparator; not a decision-time forecast.','identity':'With new starts paused and gate-active jobs unmodified in both arms, b0=c_met+b_new0 and event meter m=c_met. Credit [c_met+b_new_hat-m]+ equals [b_new_hat]+.','gates':['nonresponsive job identities locked at the gate','same nonpreemptive jobs and service in both arms','a meter of the locked nonresponsive cohort','no controlled jobs are admitted during the event'],'prediction_inputs':'Pending load scenarios were frozen from the gate-causal queue model. Pending future duration/power/start times, no-event future truth and event meter are absent from that prediction code.','comparators':['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28'],'selection':'Forest history window selected by 16-day validation MSE for this explicitly distinct settlement target; all candidates retained.','evaluation_days':[56,121],'calibration_days':[40,56],'risk_factor':.75,'risk_metric':'Original upperceil(10%*N) mean for direct comparability with Exp34; no interpolation.','no_observed_utility_trial':'Public-trace constant-power admission replay; cohort meter is the actual event-meter array in that replay.','gate_forecasts_unchanged':True,'evaluation_outcomes_previously_seen':True,'absolute_comparison_budgets':'Frozen state-v4 Joint_0.75 mean and tail budgets are also evaluated for both constraints.'}
protocol_path=out/'protocol.json'
if protocol_path.exists():
 existing_protocol=json.loads(protocol_path.read_text())
 for key in ('information_domain','selection','evaluation_days'):
  if key in protocol and existing_protocol.get(key)!=protocol[key]:raise RuntimeError('Protocol changed; use a separate experiment output')
else:protocol_path.write_text(json.dumps(protocol,indent=2)+'\n')
# Audit experimental cohort identities and shared execution without using them
# to create any pending predictor.
obs=pd.read_csv(src/'state_v4/gate_observations.csv');replay=pd.read_csv(src/'paired_v3/paired_job_scoring.csv')
audit=obs.merge(replay,on=['id_job','day'],validate='one_to_one')
active=audit[audit.active_at_gate];pending=audit[audit.pending_at_gate]
contract_audit={'gate_active_jobs':len(active),'pending_jobs':len(pending),'active_start_times_identical':bool(np.array_equal(active.no_event_start_seconds,active.event_start_seconds)),
 'pending_no_starts_in_event':bool((pending.event_start_seconds>=72*900).all()),'minimum_true_pending_component_mw':float(np.min(truth-meter)),
 'same_meter_for_every_method':True,'forecast_code_accepts_no_scoring_labels':True}
if not contract_audit['active_start_times_identical'] or not contract_audit['pending_no_starts_in_event'] or contract_audit['minimum_true_pending_component_mw'] < -1e-10:raise RuntimeError('Common-meter decomposition does not apply')
(out/'identity_audit.json').write_text(json.dumps(contract_audit,indent=2)+'\n')
forecasts={};pending_means={}
for name in protocol['comparators']:
 pp=np.load(p/(name+'_profiles.npz'));pending_means[name]=pp['pending_mean'];forecasts[name]=meter+pp['pending_mean']
validation={name:credit_metrics(f[:16],truth[:16],meter[:16]) for name,f in forecasts.items()}
selected=min(['ConditionalQueue14','ConditionalQueue28'],key=lambda n:validation[n]['rmse_mw'])
names=['EmpiricalQueue14','ResidualQueue14',selected,'ZeroPending']
pending_basis=np.stack([pending_means[n] for n in names[:-1]]+[np.zeros_like(meter)],axis=-1)
basis=meter[...,None]+pending_basis
fits={'SettlementProjection':fit_reference_weights(basis[:16],truth[:16],meter[:16])}
mean=fits['SettlementProjection']['calibration_mean_false_mwh']*.75;tail=fits['SettlementProjection']['calibration_tail_false_mwh']*.75
fits['SettlementMean']=fit_reference_weights(basis[:16],truth[:16],meter[:16],total_budget=mean)
fits['SettlementJoint']=fit_reference_weights(basis[:16],truth[:16],meter[:16],total_budget=mean,tail_budget=tail)
old=json.loads((src/'state_v4/frozen_risk_weights.json').read_text())['fits']['Joint_0.75']
fits['SettlementCommonMean']=fit_reference_weights(basis[:16],truth[:16],meter[:16],total_budget=old['total_budget'])
fits['SettlementCommonJoint']=fit_reference_weights(basis[:16],truth[:16],meter[:16],total_budget=old['total_budget'],tail_budget=old['tail_budget'])
for name,tb,cb in [('SettlementF1',None,None),('SettlementF1Mean',mean,None),('SettlementF1Joint',mean,tail)]:
 fit=fit_credit_overlap(basis[:16],truth[:16],meter[:16],tb,cb,time_limit=45)
 fits[name]=fit
for name,fit in fits.items():
 if fit.get('success',True):forecasts[name]=np.tensordot(basis,np.array(fit['weights']),axes=([-1],[0]))
(out/'selection_and_fits.json').write_text(json.dumps({'selected':selected,'validation':validation,'basis_names':names,'fits':fits},indent=2)+'\n')
rows=[];summary=[]
for name,f in forecasts.items():
 for i,day in enumerate(days):
  mm=credit_metrics(f[i],truth[i],meter[i]);mm.update(method=name,day=int(day),split='validation' if day<56 else 'evaluation_retrospective' if day<121 else 'extension_retrospective');rows.append(mm)
daily=pd.DataFrame(rows);daily.to_csv(out/'daily_metrics.csv',index=False)
for split,lo,hi in [('validation',40,56),('evaluation_retrospective',56,121),('extension_retrospective',121,125)]:
 for name,f in forecasts.items():
  mm=credit_metrics(f[lo-40:hi-40],truth[lo-40:hi-40],meter[lo-40:hi-40]);dd=daily[(daily.method==name)&(daily.split==split)]
  summary.append({'method':name,'split':split,'days':hi-lo,'information_domain':'common-meter settlement','nrmse':mm['nrmse'],'mean_false_credit_mwh':dd.false_credit_mwh.mean(),'tail90_false_credit_mwh':tail_mean(dd.false_credit_mwh.to_numpy()),'mean_under_credit_mwh':dd.under_credit_mwh.mean(),'f1':mm['f1'],'precision':mm['precision'],'recall':mm['recall']})
pd.DataFrame(summary).to_csv(out/'summary_metrics.csv',index=False)
np.savez_compressed(out/'forecasts.npz',days=days,no_event_truth=truth,event_meter=meter,**forecasts)
for primary in ['SettlementJoint','SettlementF1Joint']:
 if primary not in forecasts:continue
 paired_bootstrap_intervals(daily,primary,[n for n in forecasts if n!=primary]).to_csv(out/(primary+'_paired_intervals.csv'),index=False)
print(pd.DataFrame(summary).query("split=='evaluation_retrospective'").to_string(index=False),flush=True)
