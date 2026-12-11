#!/usr/bin/env python3
"""Fail-closed verification of the current paper evidence; no optimizer is called."""
from __future__ import annotations
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'
from pathlib import Path
import argparse, hashlib, json, sys, time
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(P/'code/src'))
R=P/'results/revision_r4'
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require(condition,message):
    if not bool(condition): raise AssertionError(message)
def main(all_duals=False):
    start=time.perf_counter()
    score_path=R/'credit_frontier/scored_contracts.csv'
    score=pd.read_csv(score_path)
    manifest=json.loads((R/'statistics/manifest.json').read_text())
    require(digest(score_path)==manifest['scored_sha256'],'Statistics/scoring version mismatch')
    require(digest(R/'statistics/bootstrap_indices.npz')==manifest['indices_sha256'],'Bootstrap array changed')
    require(digest(R/'statistics/paired_intervals.csv')==manifest['paired_sha256'],'Paired intervals changed')
    keys=['data_domain','service_scope','method','envelope','radius','quote_mwh']
    counts=score.groupby(keys).size()
    require(len(score)==174720 and len(counts)==1344 and counts.eq(130).all(),'Incomplete quote population')
    require(set(score.day)==set(range(56,121)),'Primary dates changed')
    known=score.commit_pre & score.observed_complete
    unknown=score.commit_pre & ~score.observed_complete
    require((score.loc[known,'payment_due_mwh']>=-1e-12).all(),'Negative payment')
    require((score.loc[known,'payment_due_mwh']<=score.loc[known,'quote_mwh']+1e-10).all(),'Quote cap violated')
    require((score.loc[known,'payment_due_mwh']<=score.loc[known,'certified_delivery_mwh'].clip(lower=0)+1e-10).all(),'Signed-delivery payment cap violated')
    require(score.loc[known,'observed_paid_excess_mwh'].max()<=1e-10,'Observed paid excess is positive')
    require(np.allclose(score.loc[unknown,'risk_loss_upper_mwh'],score.loc[unknown,'quote_mwh']),'Unknown outcomes lost their physical ceiling')
    require(not score.facility_certified.any(),'Unmeasured facility certification was introduced')
    market=pd.read_csv(R/'market_recovery/scored_offers.csv')
    require(len(market)==520,'Incomplete market comparator')
    missing=[]
    for frame in [score.loc[score.commit_pre],market.loc[market.commit_pre]]:
        for path,sha in frame[['plan_path','plan_sha256']].drop_duplicates().itertuples(index=False,name=None):
            f=P/path
            if not f.is_file() or digest(f)!=sha: missing.append(path)
    require(not missing,f'Missing or changed task witnesses: {missing[:5]}')
    # Native matrices and finite primal boxes are reconstructed; stored duals are
    # evaluated algebraically. ACRelaxation.solve is never invoked here.
    from aicdr.revision.ac_relaxation import ACRelaxation
    from aicdr.revision.dual_verifier import verify_conic_cost_dual
    from pypower.case9 import case9
    from pypower.idx_brch import RATE_A,BR_STATUS
    catalog=pd.read_csv(R/'reverified_core/conic_certificates/network_summary.csv')
    checks=0;max_difference=0.;min_slack=float('inf')
    for row in catalog.itertuples(index=False):
        path=P/row.certificate_file
        require(digest(path)==row.certificate_sha256,'Stored conic evidence changed')
        with np.load(path) as archive:
            z={key:archive[key] for key in archive.files}
        case=case9();case['branch'][:,RATE_A]*=1. if row.regime=='nominal' else .7
        if row.topology>=0: case['branch'][row.topology,BR_STATUS]=0
        model=ACRelaxation(case,1)
        ids=range(len(z['loads'])) if all_duals else np.unique(np.linspace(0,len(z['loads'])-1,16,dtype=int))
        for i in ids:
            v=verify_conic_cost_dual(model,z['loads'][i:i+1],z['dual'][i])
            difference=abs(v['lower_cost_usd']-z['lower_cost_usd'][i])
            slack=float(z['feasible_cost_upper_usd'][i]-v['lower_cost_usd'])
            require(difference<2e-5 and slack>=-2e-5,'Independent conic certificate mismatch')
            max_difference=max(max_difference,difference);min_slack=min(min_slack,slack);checks+=1
        print(f"Checked {row.regime}/{row.topology}: {len(ids)} saved duals",flush=True)
    for filename in ['paper/results_manifest.json','paper/figures_manifest.json']:
        file=P/filename
        if not file.exists(): continue
        value=json.loads(file.read_text())
        for source in value.get('source_files',[]):
            require(digest(P/source['path'])==source['sha256'],f'A bound paper result changed: {source["path"]}')
    figures=json.loads((P/'paper/figures/manifest.json').read_text())
    require(figures['scored_sha256']==digest(score_path),'Figure/scoring version mismatch')
    require(figures['bootstrap_sha256']==digest(R/'statistics/bootstrap_indices.npz'),'Figure/bootstrap mismatch')
    for name,expected in figures['figures'].items():
        require(digest(P/'paper/figures'/name)==expected,'A bound figure changed')
    result=dict(complete_quote_rows=len(score),policy_count=len(counts),market_conditions=len(market),
                observed_paid_excess_max_mwh=float(score.loc[known,'observed_paid_excess_mwh'].max()),
                unknown_offer_exposures=int(unknown.sum()),dual_checks=checks,all_duals_checked=all_duals,
                maximum_dual_recompute_difference_usd=max_difference,minimum_primal_dual_slack_usd=min_slack,
                optimizer_invoked=False,elapsed_seconds=time.perf_counter()-start,
                scope='conditional reconstructed task-power boundary; no facility coverage or prospective generalization claim')
    (P/'reports/revision_r4/checks').mkdir(parents=True,exist_ok=True)
    output=P/'reports/revision_r4/checks'/('verification_all_duals.json' if all_duals else 'verification_smoke.json')
    output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--all-duals',action='store_true');args=parser.parse_args();main(args.all_duals)
