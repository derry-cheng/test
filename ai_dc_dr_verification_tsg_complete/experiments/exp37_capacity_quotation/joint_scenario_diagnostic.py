"""Check empirical same-day dependence before any new scale optimization.

This diagnostic retains every paired daily residual from the original
validation table.  It never selects residuals for a favorable test outcome
or replaces the published original five-scenario contract.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'code/src'),str(ROOT/'vendor')]
import numpy as np
import pandas as pd
from aicdr.nov29_contract import accuracy_domain_certificate
from aicdr.spatial_contract import replay_schedule
import importlib.util
spec=importlib.util.spec_from_file_location('quotation_runner',HERE/'run.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


def main():
    source=ROOT/'experiments/exp34_independent_verification/results/online_v3'
    daily_path=source/'validation_daily_residuals.csv'
    daily=pd.read_csv(daily_path)
    out=HERE/'results/joint_scenario_diagnostic';out.mkdir(parents=True,exist_ok=True)
    protocol=dict(version='same-day-paired-scenario-diagnostic-v1',
        alternatives=['existing five comonotonic marginal quantiles','all sixteen empirical same-day runtime/energy pairs'],
        scenarios_selected_for_test_performance=False,independent_task_resampling=False,
        accuracy_and_risk_budgets_unchanged=True,forecast_and_task_identity_unchanged=True,
        optimization_rule='do not solve a scale MILP if the all-baseline variance floor already exceeds the source accuracy budget',
        source_sha256=runner.sha(daily_path),code_sha256=runner.sha(Path(__file__)),
        heldout_scoring_labels_read=False,frozen_utc=pd.Timestamp.utcnow().isoformat())
    runner.dump(out/'protocol_freeze.json',protocol)
    loo=[]
    for i,row in daily.iterrows():
        rest=daily.drop(index=i)
        fields={}
        for field in ['energy_ratio','runtime_ratio']:
            low,high=rest[field].quantile([.05,.95])
            fields.update({field:row[field],field+'_q05':float(low),field+'_q95':float(high),
                           field+'_covered':bool(low<=row[field]<=high)})
        loo.append(dict(day=int(row.day),**fields,joint_box_covered=fields['energy_ratio_covered'] and fields['runtime_ratio_covered']))
    pd.DataFrame(loo).to_csv(out/'leave_one_day_out_coverage.csv',index=False)
    rows=[]
    for suite in ['normalized32_core','normalized32_joint','normalized64_core','normalized64_joint']:
        src,cfg,budget,jobs,curves,_=runner.inputs(suite)
        gate=int(jobs.gate_slot.iloc[0]);nt=int((jobs.deadline_slot-gate).max());event=np.arange(nt)<8
        runtimes=[];powers=[];k=cfg['benchmark_replication_factor']
        for _,shock in daily.iterrows():
            runtime=np.clip(np.ceil(jobs.predicted_runtime_seconds.to_numpy()*shock.runtime_ratio/900),1,jobs.runtime_upper_slots.to_numpy()).astype(int)
            energy=np.minimum(jobs.predicted_energy_mwh.to_numpy()*shock.energy_ratio,jobs.power_upper_mw.to_numpy()*runtime*.25)
            runtimes.append(runtime);powers.append(np.maximum(energy/(runtime*.25),1e-12)*k)
        baseline=np.stack([replay_schedule(np.zeros(len(jobs),int),jobs.region.to_numpy(int),r,p,n_sites=4,n_slots=nt)
                           for r,p in zip(runtimes,powers)])
        estimate=runner.curve_baseline(jobs,curves,cfg['estimator'],nt,k)
        certificate=accuracy_domain_certificate(baseline,event,budget['accuracy_budget_benchmark_mw2'],estimate)
        old=pd.read_csv(HERE/'results'/suite/'accuracy_domain_certificates.csv').iloc[0]
        rows.append(dict(suite=suite,cohort_jobs=len(jobs),old_five_scenario_floor_mw2=old.scenario_variance_floor_mw2,
                         **certificate,milp_required=not certificate['all_common_baselines_excluded']))
    pd.DataFrame(rows).to_csv(out/'paired_scenario_accuracy_certificates.csv',index=False)
    manifest=pd.read_csv(source/'calibrated_job_manifest.csv')
    labels=pd.read_csv(source/'calibration_profiles_jobs.csv')[['id_job','label_valid']]
    manifest=manifest.merge(labels,on='id_job',how='left',validate='one_to_one')
    cfg=json.loads((runner.EXP33/'protocol.json').read_text());cfg['jobs_per_origin_site']=100000
    counts=[]
    for day in range(40,56):
        cohort,_,eligible=runner.source_run.cohort(manifest,day,cfg)
        counts.append(dict(day=day,declared_jobs=len(cohort),complete_labels=int(cohort.label_valid.eq(True).sum())))
    pd.DataFrame(counts).to_csv(out/'same_window_validation_block_support.csv',index=False)
    cov=pd.DataFrame(loo);counts=pd.DataFrame(counts)
    summary=dict(daily_pairs=len(daily),empirical_energy_runtime_correlation=float(daily.energy_ratio.corr(daily.runtime_ratio)),
        leave_one_day_out_energy90_coverage=float(cov.energy_ratio_covered.mean()),
        leave_one_day_out_runtime90_coverage=float(cov.runtime_ratio_covered.mean()),
        leave_one_day_out_joint90_box_coverage=float(cov.joint_box_covered.mean()),
        same_window_blocks_with_at_least_32_complete_jobs=int((counts.complete_labels>=32).sum()),
        same_window_blocks_with_at_least_64_complete_jobs=int((counts.complete_labels>=64).sum()),
        scaled_contracts_excluded_by_variance_floor=sum(r['all_common_baselines_excluded'] for r in rows),
        solver_started=False,scoring_labels_read=False,original_contract_results_unchanged=True,
        inference='The paired daily diagnostic preserves observed energy/runtime dependence but does not establish task-level covariance or out-of-sample coverage.')
    runner.dump(out/'summary.json',summary)
    print(json.dumps(summary,indent=2));print(pd.DataFrame(rows).to_string(index=False))


if __name__=='__main__':
    main()
