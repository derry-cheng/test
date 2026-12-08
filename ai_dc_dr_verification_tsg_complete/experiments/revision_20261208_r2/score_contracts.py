#!/usr/bin/env python3
"""Freeze finite-policy selections, then score every predeclared contract.

All unavailable and noncommitted offers remain present. No post-outcome
selection is permitted. Physical validity and payment are distinct columns.
"""
from __future__ import annotations
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import sys,json,time,hashlib,argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path[:0]=[str(P/'code/src'),str(P/'experiments/exp33_spatial_contract'),str(P/'vendor')]
from aicdr.revision.policy_union import select_verified_policy
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from aicdr.revision.causal_ac import verify_trajectory
from aicdr.spatial_contract import replay_schedule,credit_metrics
from pypower.case9 import case9
from pypower.idx_brch import BR_STATUS,RATE_A
from network import FrozenNetwork
O=P/'results/revision_20261208_r2/contracts'
LABELS=P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def clean(x):
 if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
 if isinstance(x,(list,tuple)):return [clean(v) for v in x]
 if isinstance(x,np.ndarray):return clean(x.tolist())
 if isinstance(x,np.generic):return clean(x.item())
 if isinstance(x,float) and not np.isfinite(x):return None
 return x

def dump(p,x):Path(p).write_text(json.dumps(clean(x),indent=2,allow_nan=False)+'\n')

def freeze_selection():
 original=json.loads((O/'decisions_frozen.json').read_text());assert sha(O/'planning.csv')==original['planning_sha256']
 selected=[]
 for name,digest in original['cells'].items():
  path=O/'cells'/name
  if sha(path)!=digest:raise ValueError('Planning cell changed after freeze')
  rows=json.loads(path.read_text())['rows'];extra=[]
  for domain in ('input_transfer','prepositioned'):
   for scope in ('aggregate','site0'):
    for suffix in ('Fixed','Spatial'):
     family=('Joint'+suffix,'Pooled'+suffix)
     extra.append(select_verified_policy([r for r in rows if r['data_domain']==domain and r['service_scope']==scope and r['method'] in family],family=family,output_method='Proposed'+suffix))
  dest=O/'selected_cells'/name;dest.parent.mkdir(exist_ok=True);dump(dest,dict(rows=rows+extra,source_cell_sha256=digest));selected.append(dest)
 dump(O/'selection_frozen.json',dict(decisions_sha256=sha(O/'decisions_frozen.json'),cells={p.name:sha(p) for p in selected},selection_code_sha256=sha(P/'code/src/aicdr/revision/policy_union.py'),scoring_code_sha256=sha(__file__),selected_before_label_read=True,family=['Joint','Pooled'],criterion='highest verified planning lower margin; fixed ordering for ties',outcome_labels_read=False))


def verify_stored(file,topologies,rating):
 z=dict(np.load(file));out=[]
 for topology in topologies:
  prefix='intact' if topology==-1 else f'outage{topology}'
  c=case9();c['branch'][:,RATE_A]*=rating
  if topology>=0:c['branch'][topology,BR_STATUS]=0
  get=lambda key:z[f'{prefix}_{key}']
  result=verify_trajectory(c,get('loads'),get('voltage'),get('pg'),get('qg'),initial_generation_mw=get('initial'),terminal_generation_mw=get('terminal'),ramp_up_mw_per_hour=get('ramp_rates'),ramp_down_mw_per_hour=get('ramp_rates'),dt_hours=.25)
  if not result['certificate_success']:raise ArithmeticError('Stored planning trajectory failed independent verification')
  out.append(dict(topology=topology,intervals=len(get('loads')),**result))
 return out


def save_paths(path,paths):
 arrays={}
 for topology,record in paths.items():
  prefix='intact' if topology==-1 else f'outage{topology}'
  arrays.update({f'{prefix}_{k}':np.asarray(v) for k,v in record['witness'].items()})
  for k in ('loads','initial','terminal','ramp_rates'):arrays[f'{prefix}_{k}']=np.asarray(record[k])
 np.savez_compressed(path,**arrays)


def score_cell(name):
 started=time.monotonic();cfg=json.loads((O/'protocol.json').read_text());selection_path=O/'selection_by_cell'/name
 if not selection_path.exists():selection_path=O/'selection_frozen.json'
 selected=json.loads(selection_path.read_text())
 if 'scoring_code_sha256' in selected and sha(__file__)!=selected['scoring_code_sha256']:raise ValueError('Frozen scoring algorithm changed')
 path=O/'selected_cells'/name
 if sha(path)!=selected['cells'][name]:raise ValueError('Selected decision changed before scoring')
 # This is the first label read for this fixed decision population.
 labels=pd.read_csv(LABELS).set_index('id_job',verify_integrity=True)
 records=json.loads(path.read_text())['rows'];results=[];cache={};electrical_audit=[];oracle=None
 old=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
 for row in records:
  r={**row,'settled':False,'physical_service_delivered':False,'realized_score_available':False}
  if not r.get('commit_pre'):
   r['score_status']='not_precommitted';results.append(r);continue
  plan=P/r['plan_path']
  if sha(plan)!=r['plan_sha256']:raise ValueError('Selected task witness changed')
  digest=r['plan_sha256']
  if digest in cache:
   r.update(cache[digest]);r['realized_exact_witness_reused']=True;results.append(r);continue
  startscore=time.monotonic();z=dict(np.load(plan));n=len(z['origin']);nt=len(z['event']);scale=r['physical_replication_factor']
  y=labels.reindex(z['job_ids']);r['realized_labels_complete']=bool(y.label_valid.fillna(False).all())
  mask=z['participants'][:,None]&z['event'][None,:]
  r['physical_credit_bound_mwh']=float(np.maximum(z['estimated_baseline'][mask],0).sum()*.25)
  # Validate every stored planning scenario independently, including T+1 edges.
  for witness in row.get('electrical_witnesses',[]):
   epath=P/witness['path']
   if sha(epath)!=witness['sha256']:raise ValueError('Electrical witness changed')
   audits=verify_stored(epath,cfg['topologies'],cfg['regimes'][r['regime']])
   electrical_audit.extend(dict(plan_sha256=digest,path=witness['path'],**a) for a in audits)
  if not r['realized_labels_complete']:
   r.update(score_status='incomplete_measurements',risk_loss_upper_mwh=r['physical_credit_bound_mwh']);results.append(r);continue
  rt=y.actual_runtime_slots.to_numpy(int);pw=y.actual_power_mw.to_numpy()*scale;seconds=y.actual_runtime_seconds.to_numpy()
  if np.any(z['starts']+rt>nt) or np.any(rt>nt):
   r.update(score_status='horizon_exceeded',risk_loss_upper_mwh=r['physical_credit_bound_mwh']);results.append(r);continue
  reference=replay_schedule(np.zeros(n,int),z['origin'],rt,pw,n_sites=4,n_slots=nt)
  meter=replay_schedule(z['starts'],z['destinations'],rt,pw,n_sites=4,n_slots=nt)
  metrics=credit_metrics(z['estimated_baseline'],reference,meter,mask)
  r.update({'realized_'+k:v for k,v in metrics.items()});r['realized_score_available']=True
  physical=float((reference-meter)[mask].sum()*.25)
  ceiling=np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0))
  eligible_credit=np.maximum(ceiling-meter,0);unscaled=eligible_credit[mask].sum()*.25
  paid=min(cfg['quantity_mwh'],float(unscaled));alpha=0. if unscaled<=0 else paid/unscaled
  true_credit=np.maximum(reference-meter,0);paycredit=alpha*eligible_credit
  r.update(realized_signed_response_mwh=physical,realized_paid_mwh=paid,realized_pay_excess_mwh=float(np.maximum(paycredit-true_credit,0)[mask].sum()*.25),risk_loss_upper_mwh=metrics['false_credit_mwh'])
  mse=float(((z['estimated_baseline']-reference)[:,z['event']]**2).mean())
  occupancy=replay_schedule(z['starts'],z['destinations'],rt,z['requested_gpus'],n_sites=4,n_slots=nt)
  limits=z['raw_limit_seconds']+60.
  raw=bool(np.all(seconds<=limits+1e-8));deadline=bool(np.all(z['starts']*900+seconds<=z['deadline']*900+1e-8))
  gpu=bool(np.all(occupancy<=z['gpu_capacity'][:,None]+1e-8));power=bool(np.all(meter<=z['gpu_capacity'][:,None]*.0003*scale+1e-8))
  delays=np.asarray(old['transfer_delay_slots']) if r['data_domain']=='input_transfer' else np.zeros((4,4),int)
  volume=z['requested_gpus']*old['transfer_mib_per_gpu'] if r['data_domain']=='input_transfer' else np.zeros(n)
  transfer=np.zeros((4,4,nt));transferok=True
  for j,(source,dest,t) in enumerate(zip(z['origin'],z['destinations'],z['starts'])):
   delay=int(delays[source,dest]);transferok &= bool(t>=delay)
   if source!=dest and volume[j]>0:
    if delay<=0:transferok=False
    else:transfer[source,dest,t-delay:t]+=volume[j]/delay
  transferok=bool(transferok and np.all(transfer<=old['link_mib_per_slot']+1e-8))
  physicalpass=bool(raw and deadline and gpu and power and transferok and physical>=cfg['quantity_mwh']-1e-7)
  r.update(realized_mse_mw2=mse,realized_accuracy_pass=bool(mse<=r['accuracy_budget_mw2']+1e-9),realized_raw_limit_pass=raw,realized_deadline_pass=deadline,realized_resource_pass=gpu,realized_power_pass=power,realized_transfer_pass=transferok,physical_service_delivered=physicalpass,realized_full_payment=bool(paid>=cfg['quantity_mwh']-1e-7),full_cycle_energy_residual_mwh=float(abs(reference.sum()-meter.sum())*.25),realized_migrated_jobs=int(np.count_nonzero(z['destinations']!=z['origin'])),realized_migrated_energy_mwh=float(sum(rt[j]*pw[j]*.25 for j in range(n) if z['destinations'][j]!=z['origin'][j])))
  # Reconstructed outcomes are physical inputs to the same causal AC policy.
  try:
   if oracle is None:
    network=FrozenNetwork(z['event'],branch_rating_factor=cfg['regimes'][r['regime']])
    oracle=CertifiedACContractOracle(network,reference[None],topologies=cfg['topologies'],power_factor=cfg['power_factor'],ramp_fraction_per_slot=cfg['ramp_fraction_per_slot'])
    baselinepaths=oracle.reference_paths[0]
   elif not np.array_equal(oracle.references[0],reference):raise ValueError('Different task outcomes in matched comparison')
   dc=oracle.trajectory(meter,.25)
   event=oracle.scenario_trajectory(meter,0);paths=event['ac_paths']
   ac=bool(event['ac_policy_feasible']);margin=-float(event['upper'])-r['resource_cost_usd']-cfg['payment_per_mwh_usd']*paid
   r.update(realized_electrical_pass=ac,realized_conservative_ac_saving_usd=-float(event['upper']),realized_net_margin_usd=margin,realized_dc_ramp_residual_mw=dc['maximum_ramp_residual_mw'])
   out=O/'realized'/f'{plan.stem}_ac.npz';save_paths(out,paths)
   bpath=O/'realized'/f'{name[:-5]}_reference_ac.npz'
   if not bpath.exists():save_paths(bpath,baselinepaths)
   r.update(realized_ac_path=str(out.relative_to(P)),realized_ac_sha256=sha(out),realized_reference_ac_path=str(bpath.relative_to(P)),realized_reference_ac_sha256=sha(bpath))
   checks=verify_stored(out,cfg['topologies'],cfg['regimes'][r['regime']]) if ac else []
   electrical_audit.extend(dict(plan_sha256=digest,path=str(out.relative_to(P)),domain='realized',**a) for a in checks)
   # Contract performance does not retrospectively change its precommitment.
   # Portfolio mean and tail risk are evaluated separately on all commitments.
   r['settled']=bool(physicalpass and r['realized_full_payment'] and r['realized_accuracy_pass'] and ac and margin>0)
   r['score_status']='complete'
  except (ValueError,RuntimeError,ArithmeticError) as exc:
   r.update(score_status='electrical_certificate_unavailable',detail=str(exc),realized_electrical_pass=False)
  r['scoring_seconds']=time.monotonic()-startscore
  cache[digest]={k:v for k,v in r.items() if k not in row or k in ('settled','physical_service_delivered','realized_score_available')}
  results.append(r)
 out=O/'scored_cells'/name;out.parent.mkdir(exist_ok=True);dump(out,dict(rows=results,electrical_audit=electrical_audit,seconds=time.monotonic()-started))
 return name,len(results),sum(r['settled'] for r in results)


def main(workers):
 freeze_selection();sf=json.loads((O/'selection_frozen.json').read_text());names=list(sf['cells']);done=0
 for offset in range(0,len(names),workers*4):
  with ProcessPoolExecutor(max_workers=workers) as pool:
   fs=[pool.submit(score_cell,n) for n in names[offset:offset+workers*4]]
   for f in as_completed(fs):
    name,n,settled=f.result();done+=1;print('settlement',done,'/',len(names),round(100*done/len(names),1),'%',name,'offers',n,'settled',settled,flush=True)
 rows=[];audit=[]
 for n in names:
  x=json.loads((O/'scored_cells'/n).read_text());rows+=x['rows'];audit+=x['electrical_audit']
 df=pd.DataFrame([{k:v for k,v in r.items() if k not in ('electrical_witnesses','policy_family')} for r in rows]);df.to_csv(O/'scored_offers.csv',index=False);pd.DataFrame(audit).to_csv(O/'electrical_audit.csv',index=False)
 dump(O/'scoring_manifest.json',dict(selection_frozen_sha256=sha(O/'selection_frozen.json'),labels_sha256=sha(LABELS),scoring_code_sha256=sha(__file__),scored_sha256=sha(O/'scored_offers.csv'),audit_sha256=sha(O/'electrical_audit.csv'),declared_offers=len(df),precommit=int(df.commit_pre.sum()),settled=int(df.settled.sum()),cpu_workers=workers,threads_per_worker=1,all_predeclared_offers_retained=True,realized_measurement_boundary='reconstructed scheduler/GPU job energy, not facility-meter DR experiment'))
 print(df.groupby(['target_jobs','data_domain','service_scope','method']).agg(offers=('day','size'),precommit=('commit_pre','sum'),settled=('settled','sum')).to_string(),flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
 if not 1<=args.workers<=4:raise ValueError('Use at most four single-thread workers')
 main(args.workers)
