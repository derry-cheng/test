#!/usr/bin/env python3
"""Strengthen the DC comparator with the common verified fixed-site pool.

The finite planning union is frozen before any scored record is loaded. Scoring
then reuses outcomes only for an identical condition and exact plan byte digest.
No new outcome-dependent candidate or objective is introduced.
"""
from pathlib import Path
import argparse,hashlib,json,math,time
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];BASE=P/'results/revision_20261208_r2/contracts'
RAW=P/'results/revision_20261209/market_controls';OUT=P/'results/revision_20261209/market_closure'
FIELDS=('day','regime','data_domain','service_scope')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def key(r):return tuple(r[k] for k in FIELDS)
def planning_only(r):
    if any(k.startswith('realized_') or k in {'settled','score_status','physical_service_delivered','full_service'} for k in r):raise ValueError('Outcome field entered planning')
def freeze():
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'selected_cells').mkdir(exist_ok=True)
    require=list(RAW.joinpath('cells').glob('*.json'))
    if len(require)!=390:raise ValueError('All 390 raw planning conditions must be complete')
    original=[r for f in sorted((BASE/'selected_cells').glob('n8_*.json')) for r in json.loads(f.read_text())['rows'] if r['target_jobs']==8]
    fixed={key(r):r for r in original if r['method']=='ProposedFixed'}
    market={key(r):r for r in original if r['method']=='DCMarketSpatial'}
    for path in require:
        for r in json.loads(path.read_text())['rows']:
            if key(r) in market:raise ValueError('Duplicate market planning cell')
            market[key(r)]=r
    if len(fixed)!=520 or len(market)!=520:raise ValueError('Complete 65x2x4 paired planning population required')
    audit=[]
    for k in sorted(market):
        a,b=market[k],fixed[k];planning_only(a);planning_only(b)
        for field in ('offered_quantity_mwh','input_sha256','mean_risk_budget_mwh','tail_risk_budget_mwh','accuracy_budget_mw2'):
            if a.get(field) is not None and b.get(field) is not None and a[field]!=b[field]:raise ValueError('Unmatched frozen field: '+field)
        eligible=lambda r:bool(r.get('commit_pre') and r.get('plan_path') and math.isfinite(r.get('minimum_policy_margin_usd',float('nan'))))
        retain=eligible(b) and (not eligible(a) or b['minimum_policy_margin_usd']>a['minimum_policy_margin_usd']+1e-8)
        chosen=dict(b if retain else a)
        if eligible(chosen):
            if sha(P/chosen['plan_path'])!=chosen['plan_sha256']:raise ValueError('Candidate plan digest mismatch')
            if retain:
                with np.load(P/chosen['plan_path']) as z:
                    if not np.array_equal(z['origin'],z['destinations']):raise ValueError('Restricted witness contains migration')
        chosen.update(method='DCMarketSpatial',restricted_candidate_retained=retain,planning_witness_method=b['method'] if retain else a['method'],selection_uses_outcomes=False,comparison_policy='Native temporal DC search plus common verified fixed-site candidate pool',raw_dc_precommit=bool(a.get('commit_pre')),raw_dc_planning_margin_usd=a.get('minimum_policy_margin_usd'))
        # Fixed-domain upper bounds cannot become expanded-domain upper bounds.
        if retain:
            chosen['objective_upper']=a.get('objective_upper');chosen['union_objective_upper']=None;chosen['union_absolute_gap']=None;chosen['optimal']=False
        name=f'n8_day{k[0]}_{k[1]}_{k[2]}_{k[3]}.json';dump(OUT/'selected_cells'/name,dict(rows=[chosen]))
        audit.append(dict(zip(FIELDS,k),fixed_committed=bool(b.get('commit_pre')),raw_dc_committed=bool(a.get('commit_pre')),closed_dc_committed=bool(chosen.get('commit_pre')),restricted_retained=retain))
    pd.DataFrame(audit).to_csv(OUT/'planning_closure.csv',index=False)
    dump(OUT/'selection_frozen.json',dict(conditions=520,cells={p.name:sha(p) for p in sorted((OUT/'selected_cells').glob('*.json'))},code_sha256=sha(__file__),outcome_records_loaded=False,rule='Highest independently verified planning AC margin; raw DC wins ties; same fixed-site candidate pool as proposed spatial',time_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),raw_planning_conditions=390))
    print('Frozen 520 strengthened DC controls; retained fixed witnesses:',sum(x['restricted_retained'] for x in audit),flush=True)
def score():
    freeze_record=json.loads((OUT/'selection_frozen.json').read_text())
    if freeze_record['code_sha256']!=sha(__file__):raise ValueError('Frozen closure rule changed')
    if not (RAW/'scored_offers.csv').exists():raise ValueError('Complete raw comparator scores required')
    all_scored=[r for folder in [BASE/'scored_cells',RAW/'scored_cells'] for f in sorted(folder.glob('*.json')) for r in json.loads(f.read_text())['rows']]
    # Only after the entire planning selection is immutable are outcomes opened.
    byplan={}
    for r in all_scored:
        if r.get('plan_sha256') and r.get('commit_pre'):byplan.setdefault((key(r),r['plan_sha256']),r)
    outcome_names={'settled','physical_service_delivered','score_status','physical_credit_bound_mwh','risk_loss_upper_mwh','full_cycle_energy_residual_mwh','scoring_seconds','detail'}
    rows=[];(OUT/'scored_cells').mkdir(exist_ok=True)
    for name,digest in freeze_record['cells'].items():
        f=OUT/'selected_cells'/name
        if sha(f)!=digest:raise ValueError('Planning selection modified')
        r=json.loads(f.read_text())['rows'][0]
        if r.get('commit_pre'):
            source=byplan[(key(r),r['plan_sha256'])]
            for k,v in source.items():
                if k.startswith('realized_') or k in outcome_names:r[k]=v
            r['exact_frozen_plan_outcome_reused']=True;r['scoring_reuse_key']=r['plan_sha256']
        else:r.update(settled=False,physical_service_delivered=False,realized_score_available=False,score_status='not_precommitted',exact_frozen_plan_outcome_reused=False)
        dump(OUT/'scored_cells'/name,dict(rows=[r]));rows.append(r)
    df=pd.DataFrame([{k:v for k,v in r.items() if k not in ('electrical_witnesses','policy_family')} for r in rows]);df.to_csv(OUT/'scored_offers.csv',index=False)
    dump(OUT/'summary.json',dict(offers=len(rows),precommit=int(df.commit_pre.sum()),settled=int(df.settled.sum()),retained_fixed=int(df.restricted_candidate_retained.sum()),selection_frozen_sha256=sha(OUT/'selection_frozen.json'),scored_sha256=sha(OUT/'scored_offers.csv'),outcome_use='Exact condition and frozen plan digest matching after complete selection freeze; no outcome-dependent selection',raw_comparator_preserved=True))
    print(df.groupby(['data_domain','service_scope']).agg(offers=('day','size'),committed=('commit_pre','sum'),settled=('settled','sum')).to_string(),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('stage',choices=['freeze','score']);args=a.parse_args();freeze() if args.stage=='freeze' else score()
