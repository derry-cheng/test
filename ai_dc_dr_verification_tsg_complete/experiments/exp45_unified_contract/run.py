#!/usr/bin/env python3
"""A single calibrated task population from conditional draws to paid response.

The prepare/plan stages use only frozen predictors and validation labels.
The scoring stage verifies the prediction/decision hashes before reading the
realized ledger. No alternate baseline is substituted at either interface.
"""
from __future__ import annotations
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','HIGHS_NUM_THREADS'):
    os.environ[name]='1'
from pathlib import Path
import sys, json, hashlib, argparse, importlib.util, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
O=P/'results/exp45_unified_contract';O.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(P/'code/src'),str(P/'vendor'),str(P/'experiments/exp33_spatial_contract')]
from aicdr.certified_calibration import fit_certified_weights, fit_overlap_with_mse, coherent_rank_basis
from aicdr.certified_dispatch_contract import DispatchOracle, solve_redispatch_quote
from aicdr.nov29_value_contract import compile_schedule
from aicdr.spatial_contract import replay_schedule, credit_metrics
from aicdr.nov29_contract import accuracy_domain_certificate
from network import FrozenNetwork
spec=importlib.util.spec_from_file_location('unified_source',P/'experiments/exp33_spatial_contract/run.py')
source=importlib.util.module_from_spec(spec);spec.loader.exec_module(source)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def array_sha(a):
    x=np.ascontiguousarray(a);return hashlib.sha256(str((x.shape,x.dtype.str)).encode()+x.tobytes()).hexdigest()
def dump(path,value):
    Path(path).write_text(json.dumps(value,indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x))+'\n')
def read_protocol():return json.loads((HERE/'protocol.json').read_text())

def metadata():
    x=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/calibrated_job_manifest.csv')
    seconds=x.timelimit.to_numpy(float)*60;firm=x.firm_eligible.to_numpy(bool)
    x['raw_service_limit_seconds']=seconds
    x['allocation_runtime_slots']=np.where(firm,np.ceil((seconds+60)/900).astype(np.int64),-1)
    x['deadline_slot']=np.where(firm,x.submit_slot+x.allocation_runtime_slots+x.queue_allowance_slots,-1)
    return x

def case_profiles(jobs, law, nt, replication):
    loc=pd.Index(law['job_ids']).get_indexer(jobs.id_job)
    if np.any(loc<0):raise ValueError('A frozen conditional law lacks an admitted identity')
    duration=np.asarray(law['duration_seconds'][loc].T,float)
    watts=np.asarray(law['power_watts_per_gpu'][loc].T,float)
    runtime=np.maximum(1,np.ceil(duration/900).astype(int))
    if np.any(runtime>jobs.allocation_runtime_slots.to_numpy()[None]):raise ValueError('Conditional draws exceed the accepted reservation')
    power=watts*jobs.requested_gpus.to_numpy()[None]/1e6*duration/(runtime*900)*replication
    origin=jobs.region.to_numpy(int)
    profiles=np.stack([replay_schedule(np.zeros(len(jobs),int),origin,r,p,n_sites=4,n_slots=nt) for r,p in zip(runtime,power)])
    energy_error=np.max(abs(profiles.sum(axis=(1,2))*.25-(watts*jobs.requested_gpus.to_numpy()[None]/1e6*duration/3600*replication).sum(axis=1)))
    if energy_error>1e-10:raise ArithmeticError('Whole-path energy mismatch')
    return runtime,power,profiles


def prepare():
    protocol=read_protocol();meta=metadata();cfg=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
    core=pd.read_csv(P/'experiments/exp34_independent_verification/results/state_v4/pending_job_curves.csv').set_index('id_job',verify_integrity=True)
    validation=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/calibration_profiles_jobs.csv').set_index('id_job',verify_integrity=True)
    laws={name:dict(np.load(P/'results/exp44_causal_trajectory'/f'{name}_job_laws.npz')) for name in protocol['model_candidates']}
    (O/'inputs').mkdir(exist_ok=True);allcohorts=[];fits_all={};inventory=[];lineage=[]
    for target in protocol['target_jobs']:
        k=80000/target;cfg['jobs_per_origin_site']=target//4
        days=list(range(40,121)) if target==8 else list(range(40,56))+protocol['scale_days']
        cache={};val=[]
        for day in days:
            jobs,gate,eligible=source.cohort(meta,day,cfg)
            item=dict(day=day,target_jobs=target,actual_jobs=len(jobs),eligible_jobs=eligible,gate_slot=gate,replication=k)
            if jobs.empty:
                item.update(input_status='empty_declared_cohort');inventory.append(item);continue
            reserve=jobs.allocation_runtime_slots.to_numpy(int);deadline=jobs.deadline_slot.to_numpy(int)-gate;nt=int(max(8,deadline.max()));origin=jobs.region.to_numpy(int)
            bundles={n:case_profiles(jobs,l,nt,k) for n,l in laws.items()}
            anchor=np.zeros((4,nt));v=core.loc[jobs.id_job,[f'core_power_mw_{t}' for t in range(8)]].to_numpy()*k
            for j,d in enumerate(origin):anchor[d,:8]+=v[j]
            energy=float(anchor[:,:8].sum()*.25)
            item.update(input_status='ready',horizon_slots=nt,core_event_energy_mwh=energy)
            inventory.append(item);cache[day]=(jobs,gate,deadline,nt,bundles,anchor,energy)
            jobcopy=jobs.copy();jobcopy['cohort_day']=day;jobcopy['target_jobs']=target;allcohorts.append(jobcopy)
            if day<56:
                labels=validation.reindex(jobs.id_job)
                good=labels.label_valid.eq(True).all() and energy>0
                if good:
                    truth=replay_schedule(np.zeros(len(jobs),int),origin,labels.actual_runtime_slots.to_numpy(int),labels.actual_power_mw.to_numpy()*k,n_sites=4,n_slots=nt)
                    means=np.stack([bundles[n][2].mean(axis=0)[:,:8] for n in protocol['model_candidates']],axis=-1)
                    val.append((day,means,truth[:,:8],anchor[:,:8],energy))
        if not val:raise ValueError('No complete matched validation cohorts')
        # Frozen original core rates are reconstructed on the identical task domain.
        old_error=np.asarray([np.maximum(v[3]-v[2],0).sum()*.25 for v in val]);anchor_energy=np.asarray([v[4] for v in val])
        mean_rate=float(old_error.sum()/anchor_energy.sum());tail_rate=max(mean_rate,float(np.quantile(old_error/anchor_energy,.9)))
        bacc=float(1.10*np.mean([(v[3]-v[2])**2 for v in val]))
        errors={n:float(np.mean([(v[1][...,j]-v[2])**2 for v in val])) for j,n in enumerate(protocol['model_candidates'])}
        selected=min(errors,key=errors.get)
        basis=[];ys=[];es=[]
        for day,means,truth,anchor,energy in val:
            whole=cache[day][4][selected][2][None,:,:,:8]
            rank=coherent_rank_basis(whole,4)[0]
            basis.append(np.concatenate((means,rank,np.zeros_like(truth[...,None])),axis=-1)/energy)
            ys.append(truth/energy);es.append(energy)
        basis=np.asarray(basis);ys=np.asarray(ys);zero=np.zeros_like(ys)
        fit={};nmodels=len(protocol['model_candidates'])
        fit['Pooled']=fit_certified_weights(np.concatenate((basis[...,:nmodels],basis[...,-1:]),axis=-1),ys,zero,mean_rate,tail_rate)
        for n,bm,bt in [('Mean',mean_rate,None),('Joint',mean_rate,tail_rate)]:
            fit[n]=fit_certified_weights(basis,ys,zero,bm,bt)
        fit['Credit']=fit_overlap_with_mse(basis,ys,zero,mean_rate,tail_rate,fit['Pooled']['calibration_mse_mw2'])
        weights={n:np.asarray(f['weights']) for n,f in fit.items()}
        weights['Pooled']=np.r_[weights['Pooled'][:-1],np.zeros(4),weights['Pooled'][-1]]
        uncal=np.zeros(nmodels+5);uncal[protocol['model_candidates'].index(selected)]=1;weights['Uncalibrated']=uncal
        fits_all[str(target)]=dict(selected_law=selected,validation_candidate_mse=errors,valid_validation_days=[v[0] for v in val],mean_rate=mean_rate,tail_rate=tail_rate,accuracy_budget_mw2=bacc,fits=fit,weights={n:w.tolist() for n,w in weights.items()},basis_names=protocol['model_candidates']+['rank0','rank1','rank2','rank3','zero'])
        for day,(jobs,gate,deadline,nt,bundles,anchor,energy) in cache.items():
            if day<56:continue
            means=np.stack([bundles[n][2].mean(axis=0) for n in protocol['model_candidates']],axis=-1)
            rank=coherent_rank_basis(bundles[selected][2][None],4)[0]
            fullbasis=np.concatenate((means,rank,np.zeros_like(anchor[...,None])),axis=-1)
            estimates={n:np.tensordot(fullbasis,w,axes=([-1],[0])) for n,w in weights.items()}
            ix=np.asarray(protocol['scenario_indices']);runtime,power,profiles=bundles[selected]
            path=O/'inputs'/f'n{target}_day{day}.npz'
            np.savez_compressed(path,job_ids=jobs.id_job.to_numpy(np.int64),origin=jobs.region.to_numpy(int),requested_gpus=jobs.requested_gpus.to_numpy(float),reservation=jobs.allocation_runtime_slots.to_numpy(int),deadline=deadline,raw_limit_seconds=jobs.raw_service_limit_seconds.to_numpy(float),runtime=runtime[ix],power=power[ix],reference_profiles=profiles[ix],event=np.arange(nt)<8,anchor=anchor,basis=fullbasis,**{'baseline_'+n:x for n,x in estimates.items()})
            lineage.append(dict(target_jobs=target,day=day,input_path=str(path.relative_to(P)),input_sha256=sha(path),selected_law=selected,calibration_basis_sha256=array_sha(fullbasis),baselines={n:array_sha(v) for n,v in estimates.items()},source_job_count=len(jobs),draws=128,planning_draws=len(ix),replication=k))
    pd.DataFrame(inventory).to_csv(O/'cohort_inventory.csv',index=False);pd.concat(allcohorts).to_csv(O/'accepted_tasks.csv.gz',index=False)
    dump(O/'calibration_fits.json',fits_all);dump(O/'input_lineage.json',lineage)
    sources=[HERE/'protocol.json',Path(__file__),P/'code/src/aicdr/certified_dispatch_contract.py',P/'code/src/aicdr/certified_calibration.py',P/'code/src/aicdr/nov29_value_contract.py',P/'code/src/aicdr/spatial_contract.py']+[P/'results/exp44_causal_trajectory'/f'{n}_job_laws.npz' for n in protocol['model_candidates']]
    dump(O/'inputs_frozen.json',dict(protocol_sha256=sha(HERE/'protocol.json'),fit_sha256=sha(O/'calibration_fits.json'),lineage_sha256=sha(O/'input_lineage.json'),sources={str(p.relative_to(P)):sha(p) for p in sources},heldout_outcomes_used=False,prior_test_exposure=True))
    print('Unified prepared domains:',len(lineage),'calibration selection:',{n:f['selected_law'] for n,f in fits_all.items()},flush=True)


def plan_cell(specification):
    target,day,regime_name=specification;began=time.monotonic();protocol=read_protocol();cfg=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
    fit=json.loads((O/'calibration_fits.json').read_text())[str(target)];path=O/'inputs'/f'n{target}_day{day}.npz';z=dict(np.load(path));k=80000/target
    nr,nt=z['anchor'].shape;event=z['event'];gpus=z['requested_gpus'];origin=z['origin'];n=len(origin)
    regime=next(r for r in cfg['regimes'] if r['name']==regime_name)
    cap=np.maximum(1,np.ceil(np.bincount(origin,weights=gpus,minlength=4)*regime['gpu_capacity_factor']))
    network=FrozenNetwork(event,branch_rating_factor=regime['branch_rating_factor'],background_event=cfg['network_background_load_event_factor'],background_recovery=cfg['network_background_load_recovery_factor'],site_buses=cfg['network_site_bus_internal_indices'])
    oracle=DispatchOracle(network);anchor_energy=float(z['anchor'][:,event].sum()*.25)
    bm=fit['mean_rate']*anchor_energy;bt=fit['tail_rate']*anchor_energy
    methods=['JointFixed','JointSpatial']
    if target==8 and day in protocol['ablation_days']:methods+=protocol['ablation_methods']
    records=[];programs={};quotes={};certs={}
    for name in methods:
        variant=name.replace('Spatial','').replace('Fixed','');estimate=z['baseline_'+variant]
        certificate=accuracy_domain_certificate(z['reference_profiles'],event,fit['accuracy_budget_mw2'],estimate);certs[name]=certificate
        record=dict(target_jobs=target,day=day,regime=regime_name,method=name,actual_jobs=n,replication=k,mean_risk_budget_mwh=bm,tail_risk_budget_mwh=bt,**certificate,baseline_sha256=array_sha(estimate),input_sha256=sha(path))
        # Retain optimized economic quantities and screen accuracy separately;
        # no out-of-domain quantity is called an admitted contract.
        kwargs=dict(reservation_runtime_slots=z['reservation'],transfer_delay_slots=cfg['transfer_delay_slots'],transfer_size_mib=gpus*cfg['transfer_mib_per_gpu'],link_capacity_mib=np.full((4,4),cfg['link_mib_per_slot']),power_capacity_mw=cap*.0003*k,baseline_scenarios_mw=z['reference_profiles'],estimated_baseline_mw=estimate,event_mask=event,tail_level=cfg['risk_tail_level'],waiting_cost_per_gpu_slot=cfg['waiting_cost_per_native_gpu_slot_usd']*k,migration_cost_per_mib=cfg['migration_cost_per_mib_usd']*k)
        if name.endswith('Fixed'):kwargs['allowed_sites']=np.eye(4,dtype=bool)[origin]
        if variant!='Uncalibrated':kwargs['mean_false_credit_budget_mwh']=bm
        if variant not in ('Uncalibrated','Mean'):kwargs['tail_false_credit_budget_mwh']=bt
        program=compile_schedule(np.zeros(n,int),z['deadline'],z['runtime'],origin,gpus,z['power'],np.zeros((4,nt)),cap,**kwargs);programs[name]=program
        info,w=solve_redispatch_quote(program,oracle,price=10,time_limit=protocol['maximum_seconds_per_program'],minimum_margin=protocol['minimum_dc_margin_usd'],incumbent_witness=quotes.get('JointFixed',(None,None))[1] if name=='JointSpatial' else None)
        history=info.pop('history');quotes[name]=(info,w)
        record.update(stage='capacity',**info,planned_contract_admitted=bool(w is not None and w['quantity_mwh']>1e-8 and certificate['frozen_baseline_accuracy_pass']))
        tag=f'n{target}_day{day}_{regime_name}_{name}';(O/'solver_logs').mkdir(exist_ok=True);dump(O/'solver_logs'/f'{tag}_capacity.json',dict(history=history,**info));records.append(record)
    common=quotes['JointSpatial'][0].get('quantity_mwh')
    common=0. if common is None else protocol['offer_fraction']*common
    (O/'trajectories').mkdir(exist_ok=True)
    offer_seeds={}
    for name in methods:
        variant=name.replace('Spatial','').replace('Fixed','');estimate=z['baseline_'+variant];certificate=certs[name]
        record=dict(target_jobs=target,day=day,regime=regime_name,method=name,stage='offer',actual_jobs=n,replication=k,offered_quantity_mwh=common,mean_risk_budget_mwh=bm,tail_risk_budget_mwh=bt,**certificate,baseline_sha256=array_sha(estimate),input_sha256=sha(path),planned_contract_admitted=False)
        if common<=1e-8:
            record.update(feasible=False,status='no_positive_common_quote');records.append(record);continue
        info,w=solve_redispatch_quote(programs[name],oracle,price=10,time_limit=protocol['maximum_seconds_per_program'],fixed_quantity=common,maximize_margin=True,minimum_margin=protocol['minimum_dc_margin_usd'],incumbent_witness=offer_seeds.get('JointFixed') if name=='JointSpatial' else None)
        if w is not None:offer_seeds[name]=w
        history=info.pop('history');record.update(info)
        tag=f'n{target}_day{day}_{regime_name}_{name}'
        dump(O/'solver_logs'/f'{tag}_offer.json',dict(history=history,**info))
        if w is not None:
            file=O/'trajectories'/f'{tag}.npz'
            np.savez_compressed(file,**z,estimated_baseline=estimate,gpu_capacity=cap,**w)
            record.update(trajectory_path=str(file.relative_to(P)),trajectory_sha256=sha(file),planned_contract_admitted=bool(certificate['frozen_baseline_accuracy_pass']),minimum_native_margin_usd=w['minimum_native_margin_usd'],resource_cost_usd=w['resource_cost_usd'])
            if array_sha(dict(np.load(file))['estimated_baseline'])!=record['baseline_sha256']:raise ArithmeticError('Calibrated baseline changed at the optimization interface')
        records.append(record)
    return records,dict(target_jobs=target,day=day,regime=regime_name,seconds=time.monotonic()-began,cached_dispatches=len(oracle.cache),qp_calls=oracle.qp_calls)


def plan(workers=2):
    frozen=json.loads((O/'inputs_frozen.json').read_text());assert sha(O/'calibration_fits.json')==frozen['fit_sha256'];assert sha(O/'input_lineage.json')==frozen['lineage_sha256']
    lineage=json.loads((O/'input_lineage.json').read_text());protocol=read_protocol()
    for x in lineage:assert sha(P/x['input_path'])==x['input_sha256']
    specs=[(x['target_jobs'],x['day'],r) for x in lineage for r in protocol['regimes']]
    records=[];timing=[];started=time.monotonic()
    if (O/'planning_results.csv').exists() and (O/'solver_timing.csv').exists():
        records=pd.read_csv(O/'planning_results.csv').to_dict('records')
        timing=pd.read_csv(O/'solver_timing.csv').to_dict('records')
        for record in records:
            if isinstance(record.get('trajectory_path'),str):
                if sha(P/record['trajectory_path'])!=record['trajectory_sha256']:raise ValueError('Resume trajectory hash mismatch')
        complete={(int(x['target_jobs']),int(x['day']),x['regime']) for x in timing}
        specs=[s for s in specs if s not in complete]
        print('Resuming',len(complete),'completed conditions;',len(specs),'pending',flush=True)
    inventory=pd.read_csv(O/'cohort_inventory.csv')
    for item in ([] if records else inventory[(inventory.day>=56)&inventory.input_status.eq('empty_declared_cohort')].to_dict('records')):
        for regime in protocol['regimes']:
            for method in protocol['main_methods']:
                for stage in ['capacity','offer']:
                    records.append(dict(target_jobs=item['target_jobs'],day=item['day'],regime=regime,method=method,stage=stage,actual_jobs=0,replication=item['replication'],feasible=False,status='empty_declared_cohort',offered_quantity_mwh=0.,planned_contract_admitted=False))
    completed_now=0
    for offset in range(0,len(specs),workers*3):
        # Explicit short-lived pools avoid retained native solver memory and
        # interpreter-version issues in automatic worker replacement.
        with ProcessPoolExecutor(max_workers=workers) as pool:
            fs=[pool.submit(plan_cell,s) for s in specs[offset:offset+workers*3]]
            for f in as_completed(fs):
                rr,t=f.result();records.extend(rr);timing.append(t);completed_now+=1
                pd.DataFrame(records).to_csv(O/'planning_results.csv',index=False);pd.DataFrame(timing).to_csv(O/'solver_timing.csv',index=False)
                print('Unified planning',completed_now,'/',len(specs),round(completed_now/len(specs)*100,1),'%',t,flush=True)
    dump(O/'decisions_frozen.json',dict(input_freeze_sha256=sha(O/'inputs_frozen.json'),planning_sha256=sha(O/'planning_results.csv'),case_count=len(timing),rows=len(records),elapsed_seconds=time.monotonic()-started,total_case_seconds=float(sum(t['seconds'] for t in timing)),workers=workers,threads=1,execution_source_sha256=sha(Path(__file__)),heldout_outcomes_used=False,trajectory_hashes={p.name:sha(p) for p in sorted((O/'trajectories').glob('*.npz'))}))


def score():
    protocol=read_protocol();frozen=json.loads((O/'decisions_frozen.json').read_text());assert sha(O/'planning_results.csv')==frozen['planning_sha256']
    labels=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv').set_index('id_job',verify_integrity=True)
    cfg=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text());plans=pd.read_csv(O/'planning_results.csv');results=[]
    (O/'realized').mkdir(exist_ok=True);oracles={}
    for record in plans[plans.stage.eq('offer')].to_dict('records'):
        record['strict_native_dc_admitted']=False
        if not isinstance(record.get('trajectory_path'),str):record['score_status']='no_returned_offer';results.append(record);continue
        path=P/record['trajectory_path'];assert sha(path)==frozen['trajectory_hashes'][path.name];z=dict(np.load(path));y=labels.reindex(z['job_ids']);n=len(y);k=record['replication'];nt=len(z['event'])
        assert array_sha(z['estimated_baseline'])==record['baseline_sha256']
        if not y.label_valid.fillna(False).all():record['score_status']='incomplete_measurements';results.append(record);continue
        rt=y.actual_runtime_slots.to_numpy(int);pw=y.actual_power_mw.to_numpy()*k
        if np.any(z['starts']+rt>nt):record['score_status']='realized_horizon_exceeded';results.append(record);continue
        ref=replay_schedule(np.zeros(n,int),z['origin'],rt,pw,n_sites=4,n_slots=nt)
        met=replay_schedule(z['starts'],z['destinations'],rt,pw,n_sites=4,n_slots=nt)
        metrics=credit_metrics(z['estimated_baseline'],ref,met,z['event']);record.update({'realized_'+a:v for a,v in metrics.items()})
        physical=float((ref[:,z['event']]-met[:,z['event']]).sum()*.25)
        ceiling=np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0))
        uncapped=float(np.maximum(ceiling[:,z['event']]-met[:,z['event']],0).sum()*.25)
        paid=min(record['offered_quantity_mwh'],uncapped)
        mse=float(np.mean((z['estimated_baseline'][:,z['event']]-ref[:,z['event']])**2))
        rawpass=bool(np.all(y.actual_runtime_seconds.to_numpy()<=z['raw_limit_seconds']+60+1e-9))
        deadlinepass=bool(np.all(z['starts']+rt<=z['deadline']))
        occupancy=replay_schedule(z['starts'],z['destinations'],rt,z['requested_gpus'],n_sites=4,n_slots=nt)
        resourcepass=bool(np.all(occupancy<=z['gpu_capacity'][:,None]+1e-9))
        key=(nt,record['regime'])
        if key not in oracles:
            regime=next(r for r in cfg['regimes'] if r['name']==record['regime'])
            network=FrozenNetwork(z['event'],branch_rating_factor=regime['branch_rating_factor'],background_event=cfg['network_background_load_event_factor'],background_recovery=cfg['network_background_load_recovery_factor'],site_buses=cfg['network_site_bus_internal_indices'])
            oracles[key]=DispatchOracle(network)
        oracle=oracles[key]
        try:
            v0=oracle.trajectory(ref);v1=oracle.trajectory(met);saving=v0['lower']-v1['upper'];margin=saving-float(z['resource_cost_usd'])-10*paid
            networkpass=True
        except RuntimeError as e:
            record.update(score_status='realized_network_unavailable',score_message=str(e));results.append(record);continue
        planned=bool(record.get('planned_contract_admitted',False));quantitypass=physical>=record['offered_quantity_mwh']-1e-7 and paid>=record['offered_quantity_mwh']-1e-7
        accuracypass=mse<=record['accuracy_budget_mw2']+1e-9
        creditpass=metrics['false_credit_mwh']<=record['mean_risk_budget_mwh']+1e-9 and metrics['false_credit_mwh']<=record['tail_risk_budget_mwh']+1e-9
        record.update(score_status='complete',realized_signed_response_mwh=physical,realized_paid_mwh=paid,realized_mse_mw2=mse,realized_accuracy_pass=accuracypass,realized_raw_limit_pass=rawpass,realized_deadline_pass=deadlinepass,realized_resource_pass=resourcepass,realized_service_pass=quantitypass,realized_credit_pass=creditpass,realized_native_saving_usd=saving,realized_native_margin_usd=margin,strict_native_dc_admitted=bool(planned and rawpass and deadlinepass and resourcepass and quantitypass and accuracypass and creditpass and margin>0),full_cycle_energy_residual_mwh=float(abs(ref.sum()-met.sum())*.25))
        destination=O/'realized'/path.name;np.savez_compressed(destination,reference_profile=ref,event_profile=met,reference_generation=v0['generation'],event_generation=v1['generation'],source_trajectory_sha256=sha(path),estimated_baseline=z['estimated_baseline'],event=z['event'])
        record.update(realized_path=str(destination.relative_to(P)),realized_sha256=sha(destination));results.append(record)
    table=pd.DataFrame(results);table.to_csv(O/'scored_offers.csv',index=False)
    grouped=table.groupby(['target_jobs','method','regime']).agg(offers=('day','size'),returned=('trajectory_path','count'),admitted=('strict_native_dc_admitted','sum')).reset_index();grouped.to_csv(O/'admission_summary.csv',index=False)
    dump(O/'scoring_manifest.json',dict(decisions_sha256=sha(O/'decisions_frozen.json'),labels_sha256=sha(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'),scored_sha256=sha(O/'scored_offers.csv'),offers=len(table),strict_dc_admissions=int(table.strict_native_dc_admitted.sum()),independent_admitted_conditions=table[table.strict_native_dc_admitted][['day','regime','target_jobs']].drop_duplicates().to_dict('records'),all_predeclared_offers_retained=True,ac_verified=False))
    print(grouped.to_string(index=False),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--stage',choices=['prepare','plan','score','all'],required=True);ap.add_argument('--workers',type=int,default=2);a=ap.parse_args()
    if not 1<=a.workers<=4:raise ValueError('At most four single-thread workers')
    if a.stage in ('prepare','all'):prepare()
    if a.stage in ('plan','all'):plan(a.workers)
    if a.stage in ('score','all'):score()
