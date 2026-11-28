#!/usr/bin/env python3
"""Frozen validation selection and complete retrospective conditional-queue evaluation."""
from __future__ import annotations
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,sys,time
import numpy as np
import pandas as pd
from concurrent.futures import ProcessPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'code/src'))
from aicdr.nov29_conditional_queue import ConditionalServiceLaw,empirical_samples,queue_profiles
from aicdr.verification_rebuild import credit_metrics,tail_mean,fit_reference_weights,paired_bootstrap_intervals
SRC=ROOT/'experiments/exp34_independent_verification/results';OUT=Path(__file__).resolve().parent/'results';ORIGIN=21193772

def read(folder,name):
 p=SRC/folder/name
 return pd.read_csv(p if p.exists() else p.with_suffix(p.suffix+'.gz'))

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def sources():
 allmeta=read('final','calibrated_job_manifest.csv').set_index('id_job',drop=False)
 current=read('online_v3','calibrated_job_manifest.csv').set_index('id_job',drop=False)
 labels=read('online_v3','scoring_labels.csv').set_index('id_job',drop=False)
 pts={}
 for name in ('physical','declaration_ridge','extra_trees'):
  prev=read('final','ridge_job_manifest.csv' if name=='declaration_ridge' else 'calibrated_job_manifest.csv').set_index('id_job')
  now=read('online_v3',name+'_job_manifest.csv').set_index('id_job')
  pts[name]=pd.concat([prev[prev.day<40],now]).sort_index()
 replay=read('paired_v3','paired_job_scoring.csv').set_index('id_job',drop=False)
 obs=read('state_v4','gate_observations.csv').set_index('id_job')
 return allmeta,current,labels,pts,replay,obs

def features(meta,pts):
 t=meta.time_submit.to_numpy();limit=meta.timelimit.to_numpy(float)*60
 limit=np.where(limit>86400*365,86400*30,limit)
 x=[np.log1p(meta.requested_gpus),np.log1p(limit),np.sin(t/86400*2*np.pi),np.cos(t/86400*2*np.pi),np.sin(t/(86400*7)*2*np.pi),np.cos(t/(86400*7)*2*np.pi)]
 for name in ('physical','declaration_ridge','extra_trees'):
  pp=pts[name].loc[meta.index]
  runtime=pp.predicted_runtime_seconds.to_numpy();pw=pp.predicted_energy_mwh.to_numpy()*3.6e9/runtime/meta.requested_gpus.to_numpy()
  x.extend([np.log1p(runtime),np.log1p(pw)])
 return np.column_stack(x)

def worker(spec):
 name,window,kind,samples=spec;started=time.perf_counter()
 meta,current,labels,pts,replay,obs=sources()
 basis=np.zeros((85,4,8));scenario=np.zeros((85,samples,4,8));pending_scenarios=np.zeros_like(scenario);audits=[]
 for gate in sorted(current.fit_gate_day.unique()):
  cutoff=ORIGIN+int(gate)*86400
  valid=(labels.day>=gate-window)&(labels.day<gate)&labels.label_valid&(labels.time_end<=cutoff)
  ids=labels.index[valid];hist=meta.loc[ids];lab=labels.loc[ids]
  duration=lab.actual_runtime_seconds.to_numpy(float)
  power=lab.actual_energy_mwh.to_numpy()*3.6e9/duration/hist.requested_gpus.to_numpy()
  xx=features(hist,pts)
  pending_model=active_model=None
  if kind=='forest':
   pending_model=ConditionalServiceLaw(random_state=38029+int(gate)).fit(xx,duration,power)
   active_model=ConditionalServiceLaw(random_state=38129+int(gate)).fit(np.column_stack((xx,np.log1p(power))),duration,power)
  gate_days=sorted(current.loc[current.fit_gate_day==gate,'day'].unique())
  gate_backoff=gate_unsupported=0
  for day in gate_days:
   jobs=replay[replay.day==day];jj=jobs.index
   mm=current.loc[jj];oo=obs.loc[jj]
   # Only gate observations enter inference. Runtime/energy columns in replay
   # are never loaded into any predictor; replay provides frozen cohort IDs.
   keep=oo.active_at_gate.to_numpy(bool)|oo.pending_at_gate.to_numpy(bool)
   mm=mm.loc[jj[keep]];oo=oo.loc[jj[keep]];jj=mm.index
   x=features(mm,pts)
   active=oo.active_at_gate.to_numpy(bool);elapsed=oo.elapsed_seconds.to_numpy(float)
   observed=oo.simulated_observed_power_mw.to_numpy(float)
   rng=np.random.default_rng(38029+int(day))
   ds=np.zeros((samples,len(jj)));ps=ds.copy()
   for act in (False,True):
    idx=np.flatnonzero(active==act)
    if not len(idx):continue
    if kind=='forest':
     f=x[idx] if not act else np.column_stack((x[idx],np.log1p(observed[idx]*1e6/mm.requested_gpus.to_numpy()[idx])))
     dd,pp,aa=(pending_model if not act else active_model).sample(f,elapsed[idx],samples,rng)
    else:
     hs=cs=None
     if kind=='residual':
      hs=pts['physical'].loc[ids,'predicted_runtime_seconds'].to_numpy()
      cs=pts['physical'].loc[jj[idx],'predicted_runtime_seconds'].to_numpy()
     dd,pp,aa=empirical_samples(duration,power,elapsed[idx],samples,rng,hs,cs)
    ds[:,idx]=dd;ps[:,idx]=pp;gate_backoff+=aa['ancestor_backoffs'];gate_unsupported+=aa['unsupported_active_jobs']
   limits=mm.runtime_upper_slots.to_numpy(float)*900
   finite=limits>0
   # Samples obey signed upper envelopes for pending work. Active jobs already
   # observed beyond that cap remain through the horizon and are counted.
   ds[:,finite&~active]=np.minimum(ds[:,finite&~active],limits[finite&~active])
   ps=np.clip(ps,0,300)
   release=mm.time_submit.to_numpy()-ORIGIN-int(day)*86400-64*900
   for reg in range(4):
    idx=np.flatnonzero(mm.region.to_numpy()==reg)
    if not len(idx):continue
    curves=queue_profiles(release[idx],mm.requested_gpus.to_numpy()[idx],jj.to_numpy()[idx],active[idx],elapsed[idx],observed[idx],ds[:,idx],ps[:,idx],224,return_components=True)
    scenario[int(day)-40,:,reg,:]=curves["total"];pending_scenarios[int(day)-40,:,reg,:]=curves["pending"];basis[int(day)-40,reg,:]=curves["total"].mean(axis=0)
  audits.append({'method':name,'gate_day':int(gate),'history_days':window,'training_jobs':len(ids),'label_cutoff_seconds':cutoff,'latest_training_completion_seconds':float(lab.time_end.max()),'ancestor_backoffs':gate_backoff,'unsupported_active_jobs':gate_unsupported,'training_ids_sha256':hashlib.sha256(np.array(ids,dtype=np.int64).tobytes()).hexdigest()})
  print(f'{name} gate {int(gate)} completed, history {len(ids)}, elapsed {time.perf_counter()-started:.1f}s',flush=True)
 np.savez_compressed(OUT/(name+'_profiles.npz'),days=np.arange(40,125),mean=basis,scenarios=scenario,pending_mean=pending_scenarios.mean(axis=1),pending_scenarios=pending_scenarios)
 pd.DataFrame(audits).to_csv(OUT/(name+'_fit_audit.csv'),index=False)
 return name,basis,time.perf_counter()-started

def main():
 OUT.mkdir(parents=True,exist_ok=True)
 specs=[('EmpiricalQueue14',14,'empirical',128),('ResidualQueue14',14,'residual',128),('ConditionalQueue14',14,'forest',128),('ConditionalQueue28',28,'forest',128)]
 protocol={'frozen_at_utc':datetime.now(timezone.utc).isoformat(),'scope':'Retrospective reconstruction on the unchanged 85-day paired outcomes; same 16 validation and65 main evaluation days. These outcomes have been examined in earlier revisions.','selection':'Select forest history window by validation pooled MSE only, before evaluating days56–120. All candidates and baseline results retained.','specifications':specs,'inputs':['authenticated metadata in existing corrected manifests','historical prediction vectors available by the current weekly gate; static predictions before source day25 are in-sample','completed labels before each weekly fitting gate','current active/pending state, elapsed service, simulated observed active power'],'excluded_inputs':['future completion','realized pending duration or power','future event or no-event meter','realized resource release'],'queue':'Joint duration-power scenarios are integrated through event-driven nonpreemptive FCFS. Declared resource reservation is not used as expected service time.','power':'Same constant-power GPU-only replay as Exp34; no additional sensor data.','capacity_per_region':224,'event_slots':[64,72],'sample_count':128,'cpu_workers':4,'blas_threads':1,'paired_outcomes_sha256':sha(SRC/'paired_v3/paired_profiles_scoring.npz'),'primary_risk_factor':.75,'risk_definition':'Same upperceil(10%*N) mean as existing Exp34 for matched comparison; this is not interpolated empirical CVaR.'}
 pp=OUT.parent/'protocol.json'
 if pp.exists():
  old=json.loads(pp.read_text())
  for k in ('specifications','paired_outcomes_sha256','capacity_per_region'):
   if old[k]!=json.loads(json.dumps(protocol[k])):raise RuntimeError('Frozen protocol mismatch')
 else:pp.write_text(json.dumps(protocol,indent=2)+'\n')
 forecasts={};timing={}
 with ProcessPoolExecutor(max_workers=4) as pool:
  futures=[pool.submit(worker,s) for s in specs]
  for f in as_completed(futures):
   name,profile,seconds=f.result();forecasts[name]=profile;timing[name]=seconds
 original=np.load(SRC/'state_v4/state_conditioned_profiles.npz')
 truth=original['no_event_truth'];event=original['event_meter'];val=slice(0,16)
 eligible=['ConditionalQueue14','ConditionalQueue28']
 validation={n:credit_metrics(forecasts[n][val],truth[val],event[val]) for n in forecasts}
 selected=min(eligible,key=lambda n:validation[n]['rmse_mw'])
 candidate_names=[*original['basis_names'].tolist()[:-1],selected,'ZeroAnchor']
 matrix=np.concatenate([original['basis_profiles'][...,:-1],forecasts[selected][...,None],np.zeros_like(forecasts[selected][...,None])],axis=-1)
 fits={'QueueProjection':fit_reference_weights(matrix[val],truth[val],event[val])}
 for factor in (.5,.75,1.):
  mean=fits['QueueProjection']['calibration_mean_false_mwh']*factor;tail=fits['QueueProjection']['calibration_tail_false_mwh']*factor
  fits[f'QueueMean_{factor}']=fit_reference_weights(matrix[val],truth[val],event[val],total_budget=mean)
  fits[f'QueueJoint_{factor}']=fit_reference_weights(matrix[val],truth[val],event[val],total_budget=mean,tail_budget=tail)
 old_fit=json.loads((SRC/'state_v4/frozen_risk_weights.json').read_text())['fits']['Joint_0.75']
 fits['QueueCommonMean']=fit_reference_weights(matrix[val],truth[val],event[val],total_budget=old_fit['total_budget'])
 fits['QueueCommonJoint']=fit_reference_weights(matrix[val],truth[val],event[val],total_budget=old_fit['total_budget'],tail_budget=old_fit['tail_budget'])
 for name,fit in fits.items():forecasts[name]=np.tensordot(matrix,np.array(fit['weights']),axes=([-1],[0]))
 for name in original.files:
  if name not in ['days','no_event_truth','event_meter','basis_profiles','basis_names']:forecasts['Previous_'+name.replace('0p','0.').replace('1p','1.')]=original[name]
 (OUT/'selection.json').write_text(json.dumps({'selected':selected,'validation':validation,'basis_names':candidate_names,'fits':fits,'timings_seconds':timing},indent=2)+'\n')
 rows=[];summary=[]
 for name,forecast in forecasts.items():
  for i,day in enumerate(range(40,125)):
   metric=credit_metrics(forecast[i],truth[i],event[i]);metric.update(method=name,day=day,split='validation' if day<56 else 'evaluation_retrospective' if day<121 else 'extension_retrospective');rows.append(metric)
 daily=pd.DataFrame(rows);daily.to_csv(OUT/'daily_metrics.csv',index=False)
 for split,lo,hi in [('validation',40,56),('evaluation_retrospective',56,121),('extension_retrospective',121,125)]:
  for name,forecast in forecasts.items():
   metric=credit_metrics(forecast[lo-40:hi-40],truth[lo-40:hi-40],event[lo-40:hi-40]);dd=daily[(daily.method==name)&(daily.split==split)]
   summary.append({'method':name,'split':split,'days':hi-lo,'nrmse':metric['nrmse'],'mean_false_credit_mwh':dd.false_credit_mwh.mean(),'tail90_false_credit_mwh':tail_mean(dd.false_credit_mwh.to_numpy()),'mean_under_credit_mwh':dd.under_credit_mwh.mean(),'f1':metric['f1'],'precision':metric['precision'],'recall':metric['recall'],'mean_paid_credit_mwh':dd.paid_credit_mwh.mean(),'mean_true_response_mwh':dd.true_response_mwh.mean()})
 pd.DataFrame(summary).to_csv(OUT/'summary_metrics.csv',index=False)
 np.savez_compressed(OUT/'all_forecasts.npz',days=np.arange(40,125),no_event_truth=truth,event_meter=event,**forecasts)
 comparisons=['Previous_Joint_0.75','Previous_TotalOnly_0.75','Previous_MeterPersistence',selected,'QueueMean_0.75','QueueProjection']
 paired_bootstrap_intervals(daily,'QueueJoint_0.75',comparisons).to_csv(OUT/'paired_confidence_intervals.csv',index=False)
 paired_bootstrap_intervals(daily,'QueueCommonJoint',['QueueCommonMean','Previous_Joint_0.75','Previous_TotalOnly_0.75','Previous_MeterPersistence',selected]).to_csv(OUT/'common_budget_paired_intervals.csv',index=False)
 print(pd.DataFrame(summary).query("split=='evaluation_retrospective'").to_string(index=False),flush=True)
 (OUT/'run.json').write_text(json.dumps({'completed_at_utc':datetime.now(timezone.utc).isoformat(),'protocol_sha256':sha(pp),'selected':selected,'max_workers':4,'all65_evaluation_days_retained':True},indent=2)+'\n')

if __name__=='__main__':main()
