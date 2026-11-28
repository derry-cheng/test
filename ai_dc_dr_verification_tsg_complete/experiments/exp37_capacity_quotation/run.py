"""Freeze exact capacity offers, then score the unchanged returned schedules."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name] = '1'

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP33 = ROOT/'experiments/exp33_spatial_contract'
sys.path[:0] = [str(ROOT/'code/src'),str(ROOT/'vendor'),str(EXP33)]
# Explicit module identity keeps this runner distinct from the reused scorer.
spec = importlib.util.spec_from_file_location('spatial_source_run', EXP33/'run.py')
source_run = importlib.util.module_from_spec(spec); spec.loader.exec_module(source_run)
sys.modules['run'] = source_run
from run_variant import curve_baseline
from settlement_admission import audit as settlement_audit
from aicdr.nov29_contract import accuracy_domain_certificate, unconstrained_service_upper_bound
from aicdr.spatial_contract import replay_schedule, solve_spatial_contract
from network import FrozenNetwork
import numpy as np
import pandas as pd

DT=.25
sha,dump,scenario_arrays,planning_audit = (source_run.sha,source_run.dump,source_run.scenario_arrays,source_run.planning_audit)


def inputs(suite):
    src = EXP33/'results'/suite
    freeze = json.loads((src/'protocol_freeze.json').read_text())
    cfg,budget = freeze['protocol'],freeze['budget']
    jobs = pd.read_csv(src/'all_cohort_jobs.csv')
    curves_path = ROOT/'experiments/exp34_independent_verification/results/state_v4/pending_job_curves.csv'
    curves = pd.read_csv(curves_path).set_index('id_job',verify_integrity=True)
    scenarios_path = ROOT/'experiments/exp34_independent_verification/results/online_v3/training_scenarios.json'
    scenarios = json.loads(scenarios_path.read_text())
    return src,cfg,budget,jobs,curves,scenarios


def plan_suite(suite, protocol):
    src,cfg,budget,alljobs,curves,scenarios = inputs(suite)
    out = HERE/'results'/suite
    out.mkdir(parents=True,exist_ok=True); (out/'trajectories').mkdir(exist_ok=True)
    (out/'capacity_trajectories').mkdir(exist_ok=True)
    if (out/'protocol_freeze.json').exists():
        raise FileExistsError(f'{suite} already frozen; use the existing results')
    sources=[src/'protocol_freeze.json',src/'all_cohort_jobs.csv',HERE/'protocol.json',Path(__file__),
             ROOT/'code/src/aicdr/spatial_contract.py',ROOT/'code/src/aicdr/nov29_contract.py',
             EXP33/'run.py',EXP33/'network.py',EXP33/'settlement_admission.py',EXP33/'settlement_protocol.json',
             ROOT/'experiments/exp34_independent_verification/results/state_v4/pending_job_curves.csv',
             ROOT/'experiments/exp34_independent_verification/results/online_v3/training_scenarios.json']
    dump(out/'protocol_freeze.json',dict(protocol=cfg,quotation_protocol=protocol,budget=budget,
        frozen_utc=pd.Timestamp.utcnow().isoformat(),heldout_labels_read=False,
        sources={str(p.relative_to(ROOT)):sha(p) for p in sources}))
    rows,capacity_rows,certificates=[],[],[]
    for day in cfg['days']:
        jobs=alljobs[alljobs.cohort_day==day].copy().reset_index(drop=True)
        gate=int(jobs.gate_slot.iloc[0]); reserve=jobs.allocation_runtime_slots.to_numpy(int)
        deadline=jobs.deadline_slot.to_numpy(int)-gate; nt=int(deadline.max())
        origin=jobs.region.to_numpy(int); gpus=jobs.requested_gpus.to_numpy(float)
        event=np.arange(nt)<8; k=cfg['benchmark_replication_factor']
        runtime,power=scenario_arrays(jobs,scenarios,cfg)
        refs=np.stack([replay_schedule(np.zeros(len(jobs),int),origin,r,p,n_sites=4,n_slots=nt) for r,p in zip(runtime,power)])
        estimate=curve_baseline(jobs,curves,cfg['estimator'],nt,k)
        anchor=curve_baseline(jobs,curves,'core',nt,k)
        anchor_energy=float(anchor[:,event].sum()*DT)
        mean_budget=budget['mean_rate']*anchor_energy; tail_budget=budget['tail_rate']*anchor_energy
        certificate=accuracy_domain_certificate(refs,event,budget['accuracy_budget_benchmark_mw2'],estimate)
        service_bound=unconstrained_service_upper_bound(deadline,reserve,runtime,power,8,DT)
        certificates.append(dict(suite=suite,day=day,cohort_jobs=len(jobs),benchmark_replication_factor=k,
            **certificate,**service_bound))
        reference_gpu=replay_schedule(np.zeros(len(jobs),int),origin,reserve,gpus,n_sites=4,n_slots=nt)
        fixed_quantity=float(.1*(refs[:,:,event].sum(axis=(1,2))*DT).min())
        for regime in cfg['regimes']:
            network=FrozenNetwork(event,branch_rating_factor=regime['branch_rating_factor'],
                 background_event=cfg['network_background_load_event_factor'],background_recovery=cfg['network_background_load_recovery_factor'],
                 site_buses=cfg['network_site_bus_internal_indices'])
            netrows,netlimits,cost=network.affine_rows()
            cap=np.maximum(1.,np.ceil(reference_gpu.max(axis=1)*regime['gpu_capacity_factor']))
            args=(np.zeros(len(jobs),int),deadline,runtime,origin,gpus,power,cost,cap)
            common=dict(reservation_runtime_slots=reserve,transfer_delay_slots=cfg['transfer_delay_slots'],
                transfer_size_mib=gpus*cfg['transfer_mib_per_gpu'],link_capacity_mib=np.full((4,4),cfg['link_mib_per_slot']),
                power_capacity_mw=cap*.0003*k,baseline_scenarios_mw=refs,estimated_baseline_mw=estimate,event_mask=event,
                tail_level=cfg['risk_tail_level'],network_matrix=netrows,network_limits=netlimits,
                waiting_cost_per_gpu_slot=cfg['waiting_cost_per_native_gpu_slot_usd']*k,
                migration_cost_per_mib=cfg['migration_cost_per_mib_usd']*k,time_limit=protocol['solver_time_limit_seconds'],
                mean_false_credit_budget_mwh=mean_budget,tail_false_credit_budget_mwh=tail_budget)
            results={}
            for method in protocol['methods']:
                cr=dict(suite=suite,day=day,regime=regime['name'],method=method,cohort_jobs=len(jobs),
                    fixed_requested_quantity_mwh=fixed_quantity,physical_upper_bound_mwh=service_bound['robust_upper_bound_mwh'],
                    **certificate)
                # A formal all-baseline empty-domain certificate avoids a useless MILP.
                if certificate['all_common_baselines_excluded']:
                    cr.update(capacity_status='accuracy_domain_empty',admitted_capacity_mwh=0.,solver_called=False)
                else:
                    result=solve_spatial_contract(*args,**common,maximize_response=True,
                        allowed_sites=np.eye(4,dtype=bool)[origin] if method=='temporal_risk' else None)
                    results[method]=result
                    cr.update(result.scalar_dict(),solver_called=True,
                        capacity_status='optimal' if result.optimal else ('proven_infeasible' if result.status==2 else 'solver_incomplete'),
                        admitted_capacity_mwh=float(result.robust_response_mwh) if result.success and certificate['frozen_baseline_accuracy_pass'] else 0.)
                    if result.starts is not None:
                        witness=out/'capacity_trajectories'/f'day{day}_{regime["name"]}_{method}.npz'
                        np.savez_compressed(witness,job_ids=jobs.id_job.to_numpy(np.int64),starts=result.starts,destinations=result.destinations,
                            origin=origin,runtime_scenarios=runtime,power_scenarios_mw=power,reservation_runtime=reserve,
                            requested_gpus=gpus,gpu_capacity=cap,deadline=deadline,baseline_scenarios_mw=refs,
                            estimated_baseline_mw=estimate,returned_profiles_mw=result.profile_scenarios_mw,event_mask=event,
                            mean_false_credit_budget_mwh=mean_budget,tail_false_credit_budget_mwh=tail_budget,
                            robust_response_mwh=result.robust_response_mwh,response_upper_bound_mwh=result.response_upper_bound_mwh)
                        cr.update(capacity_trajectory=witness.name,capacity_trajectory_sha256=sha(witness))
                capacity_rows.append(cr)
                print(json.dumps(dict(stage='capacity',suite=suite,day=day,regime=regime['name'],method=method,
                    status=cr['capacity_status'],capacity=cr.get('robust_response_mwh'),admitted=cr['admitted_capacity_mwh'])),flush=True)
            spatial=results.get('joint_spatial_risk')
            shared_capacity=(float(spatial.robust_response_mwh) if spatial is not None and spatial.success else None)
            offers=[('fixed_10pct_reference',fixed_quantity)]
            offers.extend((f'capacity_{int(100*fraction)}pct',None if shared_capacity is None else fraction*shared_capacity)
                          for fraction in protocol['capacity_fractions'])
            for method in protocol['methods']:
                for offer,quantity in offers:
                    key=f'day{day}_{regime["name"]}_{method}_{offer}'
                    row=dict(cell=key,suite=suite,estimator=cfg['estimator'],day=day,regime=regime['name'],method=method,offer=offer,
                        cohort_jobs=len(jobs),benchmark_replication_factor=k,shutdown_allowance_seconds=60.,gate_slot=gate,horizon_slots=nt,event_slots=8,
                        service_commitment_mwh=quantity,service_commitment_native_mwh=None if quantity is None else quantity/k,
                        mean_risk_budget_mwh=mean_budget,tail_risk_budget_mwh=tail_budget,accuracy_budget_mw2=budget['accuracy_budget_benchmark_mw2'],
                        planned_baseline_mean_mse_mw2=certificate['frozen_baseline_mse_mw2'],
                        planned_accuracy_pass=certificate['frozen_baseline_accuracy_pass'],network_rows=netrows.shape[0],
                        gpu_capacity=cap.tolist(),baseline_gpu_feasible=True,planned_contract_admitted=False,success=False,optimal=False)
                    if certificate['all_common_baselines_excluded']:
                        row.update(status='accuracy_domain_empty',message='scenario variance excludes every common baseline',solver_called=False)
                    elif not certificate['frozen_baseline_accuracy_pass']:
                        row.update(status='frozen_reference_inadmissible',message='unchanged frozen baseline fails source accuracy budget',solver_called=False)
                    elif quantity is None or quantity <= 1e-9:
                        row.update(status='no_positive_robust_offer',message='no positive capacity certified',solver_called=False)
                    else:
                        chosen=solve_spatial_contract(*args,**common,minimum_response_mwh=quantity,
                            allowed_sites=np.eye(4,dtype=bool)[origin] if method=='temporal_risk' else None)
                        row.update(planning_audit(chosen,refs,estimate,event,cost,jobs,cfg,quantity,mean_budget,tail_budget),solver_called=True)
                        row['planned_contract_admitted']=bool(chosen.success and row['planned_accuracy_pass'] and row.get('planned_response_pass',False) and row.get('planned_risk_pass',False))
                        if chosen.starts is not None:
                            path=out/'trajectories'/f'{key}.npz'
                            np.savez_compressed(path,job_ids=jobs.id_job.to_numpy(np.int64),starts=chosen.starts,destinations=chosen.destinations,
                                origin=origin,runtime_scenarios=runtime,power_scenarios_mw=power,reservation_runtime=reserve,
                                raw_service_limit_seconds=jobs.raw_service_limit_seconds.to_numpy(),shutdown_allowance_seconds=np.asarray(60.),
                                requested_gpus=gpus,gpu_capacity=cap,deadline=deadline,baseline_scenarios_mw=refs,
                                estimated_baseline_mw=estimate,returned_profiles_mw=chosen.profile_scenarios_mw,event_mask=event,slot_cost=cost)
                            row['trajectory_sha256']=sha(path)
                    rows.append(row)
                    pd.DataFrame(rows).to_csv(out/'planning_results.csv',index=False)
                    print(json.dumps(dict(stage='offers',suite=suite,cell=key,quantity=quantity,success=row['success'],rows=len(rows))),flush=True)
    pd.DataFrame(capacity_rows).to_csv(out/'capacity_results.csv',index=False)
    pd.DataFrame(certificates).to_csv(out/'accuracy_domain_certificates.csv',index=False)
    alljobs.to_csv(out/'all_cohort_jobs.csv',index=False)
    dump(out/'decisions_frozen.json',dict(frozen_utc=pd.Timestamp.utcnow().isoformat(),heldout_labels_read=False,
        planning_results_sha256=sha(out/'planning_results.csv'),capacity_results_sha256=sha(out/'capacity_results.csv'),
        protocol_freeze_sha256=sha(out/'protocol_freeze.json'),cells=len(rows),
        capacity_trajectory_hashes={p.name:sha(p) for p in sorted((out/'capacity_trajectories').glob('*.npz'))},
        trajectory_hashes={p.name:sha(p) for p in sorted((out/'trajectories').glob('*.npz'))}))


def score_suite(suite,labels):
    out=HERE/'results'/suite; plans=pd.read_csv(out/'planning_results.csv')
    if not plans.success.eq(True).any():
        plans.to_csv(out/'closed_contract_results.csv',index=False)
        return
    source_run.score(SimpleNamespace(output=out,labels=labels))
    settlement_audit(out,labels)
    closed=pd.read_csv(out/'closed_contract_results.csv')
    scoring=pd.read_csv(labels).set_index('id_job')
    for index,row in closed.iterrows():
        path=out/'trajectories'/f'{row.cell}.npz'
        ok=False
        if path.exists() and row.get('realized_label_coverage') == 1.:
            z=np.load(path);actual=scoring.loc[z['job_ids'],'actual_runtime_seconds'].to_numpy()
            excess=np.maximum(actual-z['raw_service_limit_seconds']-float(z['shutdown_allowance_seconds']),0.)
            closed.at[index,'realized_exact_allocation_limit_excess_seconds']=float(excess.max())
            ok=bool((excess<=1e-8).all())
        closed.at[index,'strict_complete_contract_admitted']=bool(ok and row.get('capped_realized_closed_meter_admitted')==True)
    closed.to_csv(out/'strict_closed_contract_results.csv',index=False)


def summarize(protocol):
    root=HERE/'results'
    cap=pd.concat([pd.read_csv(root/s/'capacity_results.csv') for s in protocol['source_suites']],ignore_index=True)
    cert=pd.concat([pd.read_csv(root/s/'accuracy_domain_certificates.csv') for s in protocol['source_suites']],ignore_index=True)
    allrows=[]
    for s in protocol['source_suites']:
        folder=root/s;final=folder/'strict_closed_contract_results.csv'
        data=pd.read_csv(final if final.exists() else folder/'closed_contract_results.csv')
        if 'strict_complete_contract_admitted' not in data:
            data['strict_complete_contract_admitted']=False
        allrows.append(data)
    rows=pd.concat(allrows,ignore_index=True)
    cap.to_csv(root/'capacity_results.csv',index=False);cert.to_csv(root/'accuracy_domain_certificates.csv',index=False)
    rows.to_csv(root/'all_offer_results.csv',index=False)
    complete=rows[rows.strict_complete_contract_admitted.eq(True)]
    dump(root/'summary.json',dict(capacity_cells=len(cap),solver_capacity_cells=int(cap.solver_called.sum()),
        variance_screened_capacity_cells=int(cap.all_common_baselines_excluded.sum()),
        offer_cells=len(rows),strict_complete_contract_cells=len(complete),
        independent_complete_day_regimes=complete[['day','regime']].drop_duplicates().to_dict('records'),
        all_methods_and_offers_retained=True,original_budgets_changed=False,original_scenarios_changed=False,
        per_suite=rows.groupby('suite').agg(cells=('cell','size'),complete=('strict_complete_contract_admitted','sum')).reset_index().to_dict('records')))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=['plan','score','summarize'],required=True)
    args=parser.parse_args();protocol=json.loads((HERE/'protocol.json').read_text())
    labels=ROOT/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'
    if args.stage=='plan':
        for suite in protocol['source_suites']:
            plan_suite(suite,protocol)
        dump(HERE/'results/all_decisions_frozen.json',dict(heldout_labels_read=False,
            suites={s:sha(HERE/'results'/s/'decisions_frozen.json') for s in protocol['source_suites']},
            frozen_utc=pd.Timestamp.utcnow().isoformat()))
    elif args.stage=='score':
        if not (HERE/'results/all_decisions_frozen.json').exists():
            raise RuntimeError('all suites must be frozen before scoring')
        for suite in protocol['source_suites']:
            score_suite(suite,labels)
        summarize(protocol)
    else:
        summarize(protocol)
