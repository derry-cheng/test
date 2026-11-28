#!/usr/bin/env python3
from pathlib import Path
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import hashlib,json,sys,time
from datetime import datetime,timezone
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'code/src'));sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import sources,features,ORIGIN,SRC
from aicdr.nov29_conditional_queue import ConditionalServiceLaw
OUT=Path(__file__).resolve().parent/'results/service_curves'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def export(window):
 meta,current,labels,pts,replay,obs=sources();records=[];audits=[];started=time.perf_counter()
 for gate in sorted(current.fit_gate_day.unique()):
  cutoff=ORIGIN+int(gate)*86400
  mask=(labels.day>=gate-window)&(labels.day<gate)&labels.label_valid&(labels.time_end<=cutoff)
  ids=labels.index[mask];hist=meta.loc[ids];lab=labels.loc[ids]
  duration=lab.actual_runtime_seconds.to_numpy(float);power=lab.actual_energy_mwh.to_numpy()*3.6e9/duration/hist.requested_gpus.to_numpy()
  model=ConditionalServiceLaw(random_state=38029+int(gate)).fit(features(hist,pts),duration,power)
  batch=current[current.fit_gate_day==gate]
  curves=model.expected_pending_power_curve(features(batch,pts))
  limit=batch.runtime_upper_slots.to_numpy()
  curves=np.where((limit[:,None]>0)&(np.arange(8)[None,:]>=limit[:,None]),0.,curves)
  watts=curves*batch.requested_gpus.to_numpy()[:,None]
  r=batch[['id_job','day','fit_gate_day','requested_gpus','runtime_upper_slots']].copy()
  r['covers_declared_runtime']=r.runtime_upper_slots.between(1,8)
  for slot in range(8):r[f'core_power_mw_{slot}']=watts[:,slot]/1e6;r[f'joint_power_mw_{slot}']=r[f'core_power_mw_{slot}']
  r['core_energy_first2h_mwh']=watts.sum(axis=1)/1e6*.25;r['joint_energy_first2h_mwh']=r.core_energy_first2h_mwh
  records.append(r)
  audits.append({'history_days':window,'gate_day':int(gate),'training_jobs':len(ids),'label_cutoff_seconds':cutoff,'latest_training_completion_seconds':float(lab.time_end.max()),'training_ids_sha256':hashlib.sha256(np.asarray(ids,np.int64).tobytes()).hexdigest(),'model_seed':38029+int(gate),'current_jobs':len(batch)})
  print(f'service curve window{window} gate{gate} {len(batch)} jobs {time.perf_counter()-started:.1f}s',flush=True)
 d=pd.concat(records).reset_index(drop=True).sort_values(['day','id_job']);p=OUT/f'window{window}';p.mkdir(parents=True,exist_ok=True)
 d.to_csv(p/'pending_job_curves.csv',index=False)
 validation_ids=pd.read_csv(SRC/'online_v3/calibration_profiles_jobs.csv').id_job
 d[d.id_job.isin(validation_ids)].to_csv(p/'calibration_pending_job_curves.csv',index=False)
 pd.DataFrame(audits).to_csv(p/'fit_availability_audit.csv',index=False)
 info={'method':f'ConditionalQueue{window} marginal service law','meaning':'Exact conditional expectation of occupied GPU power by time since job start, before queue waiting, destination selection or event-time carry-in meter.','core':'Marginal forest expectation, 64 trees; powerW/gpu × expected occupied fraction × requested GPUs /1e6.','joint':'Compatibility alias equal byte-for-byte to core. No risk-mixing weights or SettlementJoint claim is attached to this alias.','units':'MW per complete job; eight15-minute bins after start; reconstructed GPU-only power.','time_limit_rule':'Bins at or beyond the signed integer reservation upper bound are zero; unlimited jobs retain all8 bins.','history_days':window,'training_cutoff':'Only labels completed before each weekly gate are admitted.','rows':len(d),'first_day':int(d.day.min()),'last_day':int(d.day.max()),'curve_sha256':sha(p/'pending_job_curves.csv'),'calibration_curve_sha256':sha(p/'calibration_pending_job_curves.csv'),'fit_audit_sha256':sha(p/'fit_availability_audit.csv'),'export_source_sha256':sha(__file__),'law_source_sha256':sha(ROOT/'code/src/aicdr/nov29_conditional_queue.py'),'forecast_scope':'The marginal law is a causal input for a new execution experiment. It is not equal to the already integrated aggregate queue forecast or the common-meter settlement estimator.'}
 (p/'curve_interface.json').write_text(json.dumps(info,indent=2)+'\n')
 return info

if __name__=='__main__':
 OUT.mkdir(parents=True,exist_ok=True)
 with ProcessPoolExecutor(max_workers=2) as pool:
  for future in as_completed([pool.submit(export,w) for w in (14,28)]):print(json.dumps(future.result()),flush=True)
