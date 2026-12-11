#!/usr/bin/env python3
"""Matched settlement observability on every complete measured GPU job.

The recorded GPU traces provide outcomes and closed-meter replay. Site moves
and delays are fixed by index, not by outcomes. Meter tolerances are declared
sensitivity envelopes; no measured facility-level accuracy claim is attached.
"""
from common import *
import numpy as np,pandas as pd,time
from scipy import sparse
from aicdr.contract_v2.meter_polytope import MeterPolytope,task_age_maps,block_meter_matrix
R=O/'meter_conditioned_credit';R.mkdir(exist_ok=True);(R/'certificates').mkdir(exist_ok=True)

def main():
 began=time.perf_counter();ledger=P/'results/revision_r5/meter_envelopes/complete_jobs.csv'
 jobs=pd.read_csv(ledger).query("boundary == 'gpu'").sort_values(['start_seconds','node','job_id']).to_dict('records')
 hardware=P/'data/external/surf_lisa_sample/node_hardware_info.parquet';hw=pd.read_parquet(hardware).set_index('node')
 protocol=dict(jobs=[int(j['job_id']) for j in jobs],cohorts='all 28 single jobs and seven consecutive chronological four-job cohorts',
  movement='task 0 moves site0 to site1 with eight-slot delay; other tasks retain their index site and start0',
  event='site0, first eight quarter-hour slots',meter_widths_slots=[1,2,4],meter_relative_tolerances=[0.,.01,.05],
  independent_censoring=False,meter_boundary='GPU device power; measured-trace replay, not facility field DR',
  physical_cap='reported aggregate GPU TDP used as a benchmark envelope and checked against every retained slot; not asserted to be an enforced field power limit',
  energy_constraint='each complete job measured Wh plus/minus the same declared relative tolerance',
  uncertainty='nonnegative task-age power, common energy rows, response site meters condition the same latent task powers',
  source_sha256=sha(ledger),hardware_sha256=sha(hardware),module_sha256=sha(P/'code/src/aicdr/contract_v2/meter_polytope.py'),source_code_sha256=sha(__file__),timing='all measured values enter only the settlement audit')
 dump(R/'protocol_frozen.json',protocol);rows=[];maxmeter=0.;maxverify=0.;maxover=0.;maxoutside=0.
 cohorts=[('single',i,[j]) for i,j in enumerate(jobs)]+[('mixed4',i//4,jobs[i:i+4]) for i in range(0,len(jobs),4)]
 for ci,(domain,index,cohort) in enumerate(cohorts):
  loaded=[dict(np.load(P/j['profile_path'])) for j in cohort];lengths=np.array([len(z['measured_w']) for z in loaded]);nj=len(cohort)
  rs=np.zeros(nj,int);zs=rs.copy();zs[0]=8;rsite=np.arange(nj);zsite=rsite.copy();zsite[0]=1
  nt=int(max((rs+lengths).max(),(zs+lengths).max()));nr=max(2,nj)
  A0,Az=task_age_maps(lengths,rsite,zsite,rs,zs,nr,nt);D=A0-Az;truth=np.concatenate([z['measured_w'] for z in loaded]);nc=len(truth)
  caps=[];offset=0;er=[];ec=[];ev=[]
  for ji,(j,z,n) in enumerate(zip(cohort,loaded,lengths)):
   cap=float(hw.loc[j['node'],'gpu_tdp_total']);occupation=np.ones(n);occupation[-1]=(float(z['end_seconds'])-float(z['start_seconds'])-(n-1)*900)/900
   caps.extend(cap*occupation);er.extend([ji]*n);ec.extend(np.arange(offset,offset+n));ev.extend([.25]*n);offset+=n
  caps=np.array(caps);maxoutside=max(maxoutside,float(np.maximum(truth-caps,0).max(initial=0.)))
  if np.any(truth>caps+1e-6):raise ArithmeticError('Observed GPU power exceeds benchmark device box')
  E=sparse.csr_matrix((ev,(er,ec)),shape=(nj,nc));energy=E@truth;cells=np.arange(8);actual=np.maximum(np.asarray(D[cells]@truth).ravel(),0.);actualE=float(actual.sum()*.25)
  for tol in protocol['meter_relative_tolerances']:
   elo=energy*(1-tol);ehi=energy*(1+tol)
   configs=[('energy_only',0,None)]
   configs.extend(('site_meter',width,block_meter_matrix(nr,nt,width)@Az) for width in protocol['meter_widths_slots'])
   # An optional migrated-workload meter isolates the task's device group;
   # metadata already links the exclusive measured job to that device boundary.
   configs.append(('site_plus_task_meter',1,sparse.vstack([Az,sparse.hstack([sparse.eye(lengths[0]),sparse.csr_matrix((lengths[0],nc-lengths[0]))])],format='csr')))
   for name,width,M in configs:
    if M is None:mat=E;lo=elo;hi=ehi;readings=np.empty(0)
    else:
     M=M.tocsr();keep=np.diff(M.indptr)>0;M=M[keep];readings=np.asarray(M@truth).ravel()
     ml=np.maximum(0.,readings*(1-tol));mh=readings*(1+tol)
     mat=sparse.vstack([E,M],format='csr');lo=np.r_[elo,ml];hi=np.r_[ehi,mh]
     maxmeter=max(maxmeter,float(np.maximum(np.maximum(lo-mat@truth,mat@truth-hi),0).max(initial=0.)))
    model=MeterPolytope(np.zeros(nc),caps,mat,lo,hi);safe=[];duals=[];objectives=[];gaps=[];residuals=[]
    for cell in cells:
     objective=np.asarray(D.getrow(cell).toarray()).ravel();cert=model.minimum(objective)
     verified=model.verify(objective,cert.dual);maxverify=max(maxverify,abs(verified-cert.lower));safe.append(max(0.,cert.lower));duals.append(cert.dual);objectives.append(objective);gaps.append(cert.primal-cert.lower);residuals.append(cert.primal_violation)
    signedobjective=np.asarray(D[cells].sum(axis=0)).ravel()*.25;cert=model.minimum(signedobjective);signed=max(0.,cert.lower);safe=np.array(safe);safeE=min(float(safe.sum()*.25),signed)
    excess=float(np.maximum(safe-actual,0).sum()*.25);maxover=max(maxover,excess)
    overlap=2*float(np.minimum(safe,actual).sum())/max(float(safe.sum()+actual.sum()),1e-30)
    tag=f'{domain}_{index}_{name}_w{width}_tol{tol:g}';path=R/'certificates'/domain/f'cohort_{index:02d}'/f'{name}_w{width}_tol{tol:g}.npz';path.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(path,lower=model.lower,upper=model.upper,G_data=model.G.data,G_indices=model.G.indices,G_indptr=model.G.indptr,G_shape=np.array(model.G.shape),h=model.h,
      objectives=np.array(objectives),duals=np.array(duals),safe_w=safe,true_w=actual,signed_objective=signedobjective,signed_dual=cert.dual,
      row_lower=lo,row_upper=hi,true_task_age_w=truth,declared_meter_readings=readings)
    rows.append(dict(domain=domain,cohort=index,jobs=nj,method=name,meter_width_slots=width,tolerance=tol,latent_age_variables=nc,meter_rows=0 if M is None else M.shape[0],
      actual_event_wh=actualE,certified_event_wh=safeE,certified_cell_wh=float(safe.sum()*.25),signed_lower_wh=signed,certified_overlap=overlap,paid_excess_wh=excess,
      maximum_support_gap_w=max(gaps),maximum_primal_residual=max(residuals),support_calls=model.calls,support_seconds=model.seconds,
      certificate_path=str(path.relative_to(P)),certificate_sha256=sha(path),scope='settlement verification; this overlap is not the original forecast F1'))
  print('METER-CONDITIONED COHORT',ci+1,'/',len(cohorts),domain,index,flush=True)
 df=pd.DataFrame(rows);df.to_csv(R/'cohort_results.csv',index=False)
 summary=[]
 for key,g in df.groupby(['domain','method','meter_width_slots','tolerance']):
  true=g.actual_event_wh.sum();safe=g.certified_event_wh.sum()
  summary.append(dict(domain=key[0],method=key[1],meter_width_slots=key[2],tolerance=key[3],cohorts=len(g),jobs=int(g.jobs.sum()),
    actual_event_wh=true,certified_event_wh=safe,certified_fraction=safe/true,certificate_overlap=2*safe/(safe+true),maximum_paid_excess_wh=g.paid_excess_wh.max(),
    support_seconds=g.support_seconds.sum(),maximum_support_gap_w=g.maximum_support_gap_w.max()))
 pd.DataFrame(summary).to_csv(R/'summary.csv',index=False)
 dump(R/'audit.json',dict(cohort_configurations=len(df),support_optimizations=int(df.support_calls.sum()),maximum_dual_reconstruction_difference=maxverify,
  maximum_meter_containment_violation=maxmeter,maximum_cap_violation_w=maxoutside,maximum_paid_excess_wh=maxover,
  elapsed_seconds=time.perf_counter()-began,all_jobs_retained=True,source_integrity={str(p.relative_to(P)):sha(p) for p in [ledger,hardware]},
  original_forecast_f1_changed=False,scope='meter-conditioned GPU replay under declared measurement bands; facility-meter errors remain external'))
 print(pd.DataFrame(summary).to_string(index=False),flush=True)
if __name__=='__main__':main()
