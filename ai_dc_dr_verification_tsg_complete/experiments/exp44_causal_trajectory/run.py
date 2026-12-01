#!/usr/bin/env python3
"""Fit request-causal service laws, freeze path predictions, then score all days."""
from __future__ import annotations
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
from pathlib import Path
import importlib.util, sys, json, hashlib, time, argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2]; HERE=Path(__file__).resolve().parent
O=P/'results/exp44_causal_trajectory';O.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(P/'code/src'))
spec=importlib.util.spec_from_file_location('queue_sources',P/'experiments/exp38_conditional_queue/run.py')
source=importlib.util.module_from_spec(spec);spec.loader.exec_module(source)
from aicdr.causal_trajectory import RequestEncoder, TrajectoryServiceLaw
from aicdr.nov29_conditional_queue import queue_profiles
from aicdr.certified_calibration import coherent_rank_basis, fit_certified_weights, fit_overlap_with_mse
from aicdr.verification_rebuild import credit_metrics, tail_mean, paired_bootstrap_intervals

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):Path(path).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')

def worker(configuration):
    start=time.monotonic();name=configuration['name']
    meta,current,labels,pts,replay,obs=source.sources()
    raw=pd.read_csv(P/'data/external/mit_gpu_timeseries_sample/scheduler_data.csv.gz',low_memory=False)
    fields=['id_job','time_submit','cpus_req','mem_req','id_user','partition','constraints']
    raw=meta[['id_job','time_submit']].reset_index(drop=True).merge(raw[fields].drop_duplicates(),on=['id_job','time_submit'],how='left',validate='one_to_one').set_index('id_job',verify_integrity=True)
    if raw.id_user.isna().any():raise ValueError('Missing unambiguous submission-time records')
    requests=RequestEncoder.frame(meta,raw)
    total=np.zeros((85,128,4,8));pending=np.zeros_like(total);audit=[];taskcurves=[];law_ids=[];law_duration=[];law_power=[]
    for gate in sorted(current.fit_gate_day.unique()):
        cutoff=source.ORIGIN+int(gate)*86400
        valid=(labels.day>=gate-configuration['window'])&(labels.day<gate)&labels.label_valid&(labels.time_end<=cutoff)
        ids=labels.index[valid];lab=labels.loc[ids];train=meta.loc[ids]
        encoder=RequestEncoder().fit(requests.loc[ids]);x=encoder.transform(requests.loc[ids])
        if configuration.get('with_forecasts',False):x=np.column_stack((x,source.features(train,pts)))
        duration=lab.actual_runtime_seconds.to_numpy(float)
        power=lab.actual_energy_mwh.to_numpy()*3.6e9/duration/train.requested_gpus.to_numpy()
        options=dict(target=configuration['target'],min_samples_leaf=configuration['leaf'],n_estimators=64,random_state=44001+int(gate))
        model=TrajectoryServiceLaw(**options).fit(x,duration,power)
        active_model=TrajectoryServiceLaw(**options).fit(np.column_stack((x,np.log1p(power))),duration,power)
        block=current[current.fit_gate_day==gate]
        blockx=encoder.transform(requests.loc[block.index])
        if configuration.get('with_forecasts',False):blockx=np.column_stack((blockx,source.features(block,pts)))
        allcurves=model.expected_pending_power_curve(blockx)*block.requested_gpus.to_numpy()[:,None]/1e6
        records=pd.DataFrame(allcurves,columns=[f'power_mw_{i}' for i in range(8)],index=block.index).reset_index()
        records['fit_gate_day']=int(gate);taskcurves.append(records)
        eligible=block[block.firm_eligible & block.runtime_upper_slots.between(1,96)]
        ee=encoder.transform(requests.loc[eligible.index])
        if configuration.get('with_forecasts',False):ee=np.column_stack((ee,source.features(eligible,pts)))
        dd,pp,_=model.sample(ee,np.zeros(len(eligible)),128,np.random.default_rng(44091+int(gate)))
        dd=np.minimum(dd,eligible.runtime_upper_slots.to_numpy()[None,:]*900)
        law_ids.extend(eligible.index.to_list());law_duration.append(dd.T.astype(np.float32));law_power.append(np.clip(pp.T,0,300).astype(np.float32))
        backoffs=unsupported=0
        for day in sorted(block.loc[block.day<125,'day'].unique()):
            jj=replay.index[replay.day==day];oo=obs.loc[jj]
            jj=jj[(oo.active_at_gate|oo.pending_at_gate).to_numpy(bool)]
            if not len(jj):continue
            mm=current.loc[jj];oo=obs.loc[jj];xx=encoder.transform(requests.loc[jj])
            if configuration.get('with_forecasts',False):xx=np.column_stack((xx,source.features(mm,pts)))
            active=oo.active_at_gate.to_numpy(bool);elapsed=oo.elapsed_seconds.to_numpy(float);observed=oo.simulated_observed_power_mw.to_numpy(float)
            duration_samples=np.zeros((128,len(jj)));power_samples=duration_samples.copy()
            rng=np.random.default_rng(44001+int(day))
            for act in (False,True):
                ii=np.flatnonzero(active==act)
                if not len(ii):continue
                inp=xx[ii] if not act else np.column_stack((xx[ii],np.log1p(observed[ii]*1e6/mm.requested_gpus.to_numpy()[ii])))
                dd,pp,aa=(active_model if act else model).sample(inp,elapsed[ii],128,rng)
                duration_samples[:,ii]=dd;power_samples[:,ii]=pp
                backoffs+=aa['ancestor_backoffs'];unsupported+=aa['unsupported_active_jobs']
            limits=mm.runtime_upper_slots.to_numpy(float)*900
            duration_samples[:,~active]=np.minimum(duration_samples[:,~active],limits[~active])
            power_samples=np.clip(power_samples,0,300)
            release=mm.time_submit.to_numpy()-source.ORIGIN-int(day)*86400-64*900
            for reg in range(4):
                ii=np.flatnonzero(mm.region.to_numpy()==reg)
                if not len(ii):continue
                z=queue_profiles(release[ii],mm.requested_gpus.to_numpy()[ii],jj.to_numpy()[ii],active[ii],elapsed[ii],observed[ii],duration_samples[:,ii],power_samples[:,ii],224,return_components=True)
                total[int(day)-40,:,reg]=z['total'];pending[int(day)-40,:,reg]=z['pending']
        audit.append(dict(method=name,gate=int(gate),history=len(ids),cutoff_seconds=cutoff,latest_completion=float(lab.time_end.max()),encoder_dimensions=x.shape[1],ancestor_backoffs=backoffs,unsupported_active_jobs=unsupported,training_identity_sha256=hashlib.sha256(ids.to_numpy(np.int64).tobytes()).hexdigest()))
        print(name,'gate',int(gate),'history',len(ids),'elapsed',round(time.monotonic()-start,1),flush=True)
        # Completed gate models are not needed by the next chronological fit.
        del model, active_model, encoder
        import gc
        gc.collect()
    np.savez_compressed(O/(name+'.npz'),days=np.arange(40,125),mean=total.mean(axis=1),scenarios=total,pending_mean=pending.mean(axis=1),pending_scenarios=pending)
    pd.DataFrame(audit).to_csv(O/(name+'_fit_audit.csv'),index=False)
    pd.concat(taskcurves).to_csv(O/(name+'_task_curves.csv.gz'),index=False)
    np.savez_compressed(O/(name+'_job_laws.npz'),job_ids=np.asarray(law_ids,np.int64),duration_seconds=np.concatenate(law_duration),power_watts_per_gpu=np.concatenate(law_power))
    return name,time.monotonic()-start


def score():
    old=np.load(P/'experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz')
    days=old['days'];y=old['no_event_truth'];meter=old['event_meter'];nval=int(sum(days<56));protocol=json.loads((HERE/'protocol.json').read_text())
    matrices={};metrics={};pred={};domain={}
    for cfg in protocol['candidate_specs']:
        name=cfg['name'];z=np.load(O/(name+'.npz'));matrices[name]=z
        metrics[name]={'gate':float(np.mean((z['mean'][:nval]-y[:nval])**2)), 'common_meter':float(np.mean((meter[:nval]+z['pending_mean'][:nval]-y[:nval])**2))}
        pred[name+'Gate']=z['mean'];domain[name+'Gate']='gate'
        pred[name+'Meter']=meter+z['pending_mean'];domain[name+'Meter']='common_meter'
    selected={d:min(metrics,key=lambda n:metrics[n][d]) for d in ('gate','common_meter')}
    oldsel=json.loads((P/'experiments/exp38_conditional_queue/results/settlement_conditioned/selection_and_fits.json').read_text())
    bm=oldsel['fits']['SettlementJoint']['total_budget'];bt=oldsel['fits']['SettlementJoint']['tail_budget']
    # Every enriched predictor receives the same cohort meter; zero pending is an endpoint.
    selected_scenarios=matrices[selected['common_meter']]['pending_scenarios']
    rank=coherent_rank_basis(selected_scenarios)
    prior_names=['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28']
    plain=np.stack([old[n]-meter for n in prior_names]+[matrices[c['name']]['pending_mean'] for c in protocol['candidate_specs']],axis=-1)
    basis=meter[...,None]+np.concatenate((plain,rank,np.zeros_like(meter[...,None])),axis=-1)
    fits={}
    pooled=np.concatenate((basis[...,:plain.shape[-1]],basis[...,-1:]),axis=-1)
    fits['PooledJoint']=fit_certified_weights(pooled[:nval],y[:nval],meter[:nval],bm,bt)
    pred['RequestPooledJoint']=meter+np.tensordot(pooled-meter[...,None],np.asarray(fits['PooledJoint']['weights']),axes=([-1],[0]));domain['RequestPooledJoint']='common_meter'
    for suffix,bmean,btail in [('Projection',None,None),('Mean',bm,None),('JointMSE',bm,bt)]:
        f=fit_certified_weights(basis[:nval],y[:nval],meter[:nval],bmean,btail)
        fits[suffix]=f;pred['RequestCoherent'+suffix]=meter+np.tensordot(basis-meter[...,None],np.asarray(f['weights']),axes=([-1],[0]));domain['RequestCoherent'+suffix]='common_meter'
    cap=max(fits['PooledJoint']['calibration_mse_mw2'],1e-16)
    fits['JointCredit']=fit_overlap_with_mse(basis[:nval],y[:nval],meter[:nval],bm,bt,cap)
    pred['RequestCoherentJointCredit']=meter+np.tensordot(basis-meter[...,None],np.asarray(fits['JointCredit']['weights']),axes=([-1],[0]));domain['RequestCoherentJointCredit']='common_meter'
    for name in ['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','SettlementProjection','SettlementMean','SettlementJoint']:
        pred[name]=old[name];domain[name]='common_meter'
    dump(O/'fits.json',dict(selection=selected,validation_mse=metrics,fits=fits,budgets_mwh=[bm,bt],basis_names=prior_names+[c['name'] for c in protocol['candidate_specs']]+['rank0','rank1','rank2','rank3','zero_pending']))
    np.savez_compressed(O/'frozen_predictions.npz',days=days,**pred)
    dump(O/'prediction_freeze.json',dict(protocol_sha256=sha(HERE/'protocol.json'),predictions_sha256=sha(O/'frozen_predictions.npz'),fit_sha256=sha(O/'fits.json'),source_sha256=sha(Path(__file__)),raw_metadata_sha256=sha(P/'data/external/mit_gpu_timeseries_sample/scheduler_data.csv.gz'),selection_rule='validation-only',previous_test_exposure=True))
    daily=[];summary=[]
    for name,p in pred.items():
        for i,day in enumerate(days):daily.append(dict(method=name,day=int(day),information_domain=domain[name],split='validation' if day<56 else 'evaluation_retrospective' if day<121 else 'extension_retrospective',**credit_metrics(p[i],y[i],meter[i])))
        for split,lo,hi in [('validation',40,56),('evaluation_retrospective',56,121),('extension_retrospective',121,125)]:
            ix=(days>=lo)&(days<hi);n=int(ix.sum());mm=credit_metrics(p[ix],y[ix],meter[ix]);loss=np.maximum(p[ix]-np.maximum(y[ix],meter[ix]),0).sum(axis=(1,2))*.25
            summary.append(dict(method=name,information_domain=domain[name],split=split,days=n,nrmse=mm['nrmse'],f1=mm['f1'],precision=mm['precision'],recall=mm['recall'],mean_false_credit_kwh=mm['false_credit_mwh']/n*1000,tail_false_credit_kwh=tail_mean(loss)*1000,mean_under_credit_kwh=mm['under_credit_mwh']/n*1000,zero_credit_days=sum((np.maximum(p[j]-meter[j],0).sum()+np.maximum(y[j]-meter[j],0).sum())*.25<=1e-12 for j in np.flatnonzero(ix))))
    daily=pd.DataFrame(daily);daily.to_csv(O/'daily_metrics.csv',index=False)
    pd.DataFrame(summary).to_csv(O/'summary_metrics.csv',index=False)
    paired_bootstrap_intervals(daily,'RequestCoherentJointCredit',['SettlementJoint','RequestCoherentJointMSE',selected['common_meter']+'Meter']).to_csv(O/'paired_intervals.csv',index=False)
    print(pd.DataFrame(summary).query("split=='evaluation_retrospective'").to_string(index=False),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--stage',choices=['fit','score','all'],default='all');ap.add_argument('--only',default='');a=ap.parse_args()
    protocol=json.loads((HERE/'protocol.json').read_text())
    if a.stage in ('fit','all'):
        with ProcessPoolExecutor(max_workers=protocol['cpu_workers']) as ex:
            fs=[ex.submit(worker,c) for c in protocol['candidate_specs'] if not a.only or c['name'] in a.only.split(',')]
            timing=[f.result() for f in as_completed(fs)]
        previous=json.loads((O/'fit_timing.json').read_text())['timing'] if (O/'fit_timing.json').exists() else []
        dump(O/'fit_timing.json',dict(timing=previous+timing,workers=protocol['cpu_workers'],threads=1))
    if a.stage in ('score','all'):score()
