"""Execute conditional-distribution job curves under unchanged contract limits.

The source forest also produces the aggregate queue forecast in Experiment 38.
Here its job-age curves are placed at the original contract's gate-time starts;
these are distinct scheduling domains, with their identities recorded below.
"""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('quotation_runner',HERE/'run.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
import numpy as np
import pandas as pd

BASE_INPUTS=runner.inputs
BASE_HERE=runner.HERE
EXTENSION=HERE/'queue_interface'
SOURCE=ROOT/'experiments/exp38_conditional_queue/results/service_curves'


def queue_inputs(suite):
    window=int(suite.replace('closing_queue',''))
    src,cfg,budget,jobs,oldcurves,scenarios=BASE_INPUTS('closing_core')
    cfg=dict(cfg);cfg['estimator']=f'queue{window}';cfg['new_curve_history_days']=window
    cfg['curve_start_policy']='all admitted pending tasks start at the gate in the no-event contract reference'
    curves=pd.read_csv(SOURCE/f'window{window}'/'pending_job_curves.csv').set_index('id_job',verify_integrity=True)
    needed=jobs.id_job.unique()
    if not np.isin(needed,curves.index).all():
        raise ValueError('conditional-curve export lacks accepted contract task IDs')
    retained=oldcurves[[f'core_power_mw_{i}' for i in range(8)]].copy()
    incoming=curves[[f'core_power_mw_{i}' for i in range(8)]].rename(columns={f'core_power_mw_{i}':f'queue{window}_power_mw_{i}' for i in range(8)})
    merged=retained.join(incoming,how='left',validate='one_to_one')
    values=merged.loc[needed,[f'queue{window}_power_mw_{i}' for i in range(8)]].to_numpy(float)
    if not np.isfinite(values).all() or np.any(values<0) or np.any(np.diff(values,axis=1)>1e-10):
        raise ValueError('job curves must be finite, nonnegative and nonincreasing')
    ordered=jobs.drop_duplicates('id_job').set_index('id_job').loc[needed]
    if np.any(values>ordered.power_upper_mw.to_numpy()[:,None]+1e-10):
        raise ValueError('curve violates unchanged task power entitlement')
    # The old core columns intentionally remain the risk-energy anchor.  Only
    # the estimated baseline changes; validation rates and B_acc are original.
    return src,cfg,budget,jobs,merged,scenarios


def freeze_protocol():
    EXTENSION.mkdir(parents=True,exist_ok=True)
    protocol=json.loads((BASE_HERE/'protocol.json').read_text())
    protocol.update(version='conditional-job-curve-contract-20261129-v1',
        source_suites=['closing_queue14','closing_queue28'],capacity_fractions=[.25],
        offer_rules=['fixed_10pct_reference','capacity_25pct'],
        estimator_role='the same Experiment38 forest conditional law evaluated as job-age expected occupied power; no aggregate SettlementJoint weights are imported',
        risk_energy_anchor='unchanged old state-v4 core task curves with the unchanged original validation rates',
        accuracy_budget='unchanged closing_core source budget for all candidates',
        scheduling_domain='the original gate-start admission cohort; distinct from the FCFS queue that generates aggregate forecast figures',
        original_scoring_ledger_accessed_before_decisions=False,
        interface_runner_sha256=runner.sha(Path(__file__)))
    sources={}
    for window in [14,28]:
        folder=SOURCE/f'window{window}'
        for name in ['pending_job_curves.csv','calibration_pending_job_curves.csv','fit_availability_audit.csv','curve_interface.json']:
            path=folder/name
            sources[str(path.relative_to(ROOT))]=runner.sha(path)
    protocol['conditional_curve_input_hashes']=sources
    path=EXTENSION/'protocol.json'
    if path.exists():
        raise FileExistsError('conditional interface protocol is already frozen')
    runner.dump(path,protocol)
    return protocol


def interface_audit(protocol):
    rows=[]
    for suite in protocol['source_suites']:
        _,cfg,_,jobs,curves,_=queue_inputs(suite);window=cfg['new_curve_history_days']
        folder=EXTENSION/'results'/suite
        for path in (folder/'trajectories').glob('*.npz'):
            if path.stem.endswith('_realized'):
                continue
            z=np.load(path);ids=z['job_ids'];origin=z['origin'];k=cfg['benchmark_replication_factor']
            values=curves.loc[ids,[f'queue{window}_power_mw_{i}' for i in range(8)]].to_numpy(float)
            expected=np.stack([values[origin==d].sum(axis=0)*k for d in range(4)])
            residual=float(abs(expected-z['estimated_baseline_mw'][:,:8]).max())
            rows.append(dict(suite=suite,cell=path.stem,jobs=len(ids),maximum_interface_residual_mw=residual,
                             task_ids_preserved=True,source_curve_file_sha256=runner.sha(SOURCE/f'window{window}'/'pending_job_curves.csv')))
            if residual>1e-10:
                raise RuntimeError('task curve and returned schedule estimate disagree')
    pd.DataFrame(rows).to_csv(EXTENSION/'results/interface_identity_audit.csv',index=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=['plan','score'],required=True)
    args=parser.parse_args()
    protocol=freeze_protocol() if args.stage=='plan' else json.loads((EXTENSION/'protocol.json').read_text())
    runner.HERE=EXTENSION;runner.inputs=queue_inputs
    if args.stage=='plan':
        for suite in protocol['source_suites']:
            runner.plan_suite(suite,protocol)
        runner.dump(EXTENSION/'results/all_decisions_frozen.json',dict(heldout_labels_read=False,
            suites={s:runner.sha(EXTENSION/'results'/s/'decisions_frozen.json') for s in protocol['source_suites']},
            frozen_utc=pd.Timestamp.utcnow().isoformat()))
        interface_audit(protocol)
    else:
        if not (EXTENSION/'results/all_decisions_frozen.json').exists():
            raise RuntimeError('freeze all curve-interface decisions before scoring')
        labels=ROOT/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'
        for suite in protocol['source_suites']:
            runner.score_suite(suite,labels)
        runner.summarize(protocol)
