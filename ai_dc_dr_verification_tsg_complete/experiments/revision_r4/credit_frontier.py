#!/usr/bin/env python3
"""Freeze task-coupled quote frontiers, then independently score all commitments.

This is a new exact optimization over the retained finite schedule pool, not a
claim that all original integer programs have been solved again. Closed-task
power is read only AFTER every quote/reference selection is frozen.
"""
from common import *
import numpy as np,pandas as pd,time
from aicdr.contract_v2 import task_maps,certify_box,allocate_safe_credit
from aicdr.spatial_contract import replay_schedule
R=O/'credit_frontier';R.mkdir(exist_ok=True)


def source_rows():
    core=pd.read_csv(P/'results/revision_20261209/evidence/scored_offers.csv')
    market_path=O/'market_recovery/scored_offers.csv'
    if not market_path.exists():raise FileNotFoundError('Fresh completed market comparison is required')
    market=pd.read_csv(market_path)
    df=pd.concat([core[~core.method.eq('DCMarketSpatial')],market],ignore_index=True)
    return df[df.target_jobs.eq(8)].copy()


def prep():
    cfg=frozen_protocol();df=source_rows();records=[];cache={};started=time.perf_counter()
    for i,row in enumerate(df.to_dict('records')):
        keycols=['day','regime','data_domain','service_scope','method']
        base={k:row[k] for k in keycols};base['offered']=True
        plan=row.get('plan_path');available=isinstance(plan,str) and (P/plan).exists()
        base.update(plan_path=plan if isinstance(plan,str) else None,plan_available=available,
                    original_precommit=bool(row.get('commit_pre',False)))
        if available:
            if sha(P/plan)!=row['plan_sha256']:raise ValueError('Frozen plan hash mismatch')
            z=dict(np.load(P/plan));mask=z['participants'][:,None]&z['event'][None,:]
            eligible=bool(row.get('commit_pre',False))
            for radius in cfg['task_power_relative_radii']:
                key=(row['plan_sha256'],radius)
                if key not in cache:
                    caps={"coupled":[],"independent":[]};margin=[];saved=[]
                    for s in range(len(z['runtime'])):
                        a,b=task_maps(np.zeros(len(z['origin']),int),z['origin'],z['starts'],z['destinations'],z['runtime'][s],n_sites=4,n_slots=len(z['event']),service_mask=mask)
                        env=certify_box(a,b,z['power'][s],radius*z['power'][s],slot_hours=.25)
                        profile=np.asarray(b@z['power'][s]).ravel()
                        invoice=np.maximum(np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0))[mask]-profile,0)
                        gross=float(z['scenario_cost_saving_usd'][s]-float(z['resource_cost_usd']))
                        margin.append(gross);saved.append(env.common_error_saved_mwh)
                        # Independent product uses independent reference/event boxes
                        # for both signed delivery and cellwise credit.
                        independent_signed=float((np.asarray(a@((1-radius)*z['power'][s])).ravel()-np.asarray(b@((1+radius)*z['power'][s])).ravel()).sum()*.25)
                        for mode,safe,signed in [('coupled',env.cell_safe_mw,env.signed_lower_mwh),('independent',env.independent_safe_mw,independent_signed)]:
                            cap=max(0.,min(signed,float(np.minimum(invoice,safe).sum()*.25),gross/cfg['payment_price_usd_mwh']))
                            caps[mode].append(cap)
                    cache[key]=dict(coupled_capacity_mwh=min(caps['coupled']),independent_capacity_mwh=min(caps['independent']),planning_gross_margin_usd=min(margin),mean_cancelled_uncertainty_mwh=float(np.mean(saved)))
                vals=cache[key]
                if vals['coupled_capacity_mwh']<vals['independent_capacity_mwh']-1e-9:raise ArithmeticError('Support-function dominance violated')
                records.append(dict(**base,radius=radius,eligible=eligible,**vals,plan_sha256=row['plan_sha256']))
        else:
            for radius in cfg['task_power_relative_radii']:
                records.append(dict(**base,radius=radius,eligible=False,coupled_capacity_mwh=0.,independent_capacity_mwh=0.,planning_gross_margin_usd=None,mean_cancelled_uncertainty_mwh=None,plan_sha256=row.get('plan_sha256')))
        if (i+1)%520==0:print('frontier planning',i+1,'/',len(df),flush=True)
    candidates=pd.DataFrame(records);candidates.to_csv(R/'candidate_capacity.csv',index=False)
    selected=[]
    methods=list(df.method.unique())
    for keys,g in candidates.groupby(['day','regime','data_domain','service_scope','radius'],sort=True):
        day,regime,domain,scope,radius=keys
        eligible_records=[x for x in g.to_dict('records') if x['eligible']]
        for method in methods:
            family=(["JointFixed","PooledFixed"] if method=='ProposedFixed' else ["JointFixed","PooledFixed","JointSpatial","PooledSpatial"] if method=='ProposedSpatial' else [method])
            members=sorted([x for x in eligible_records if x['method'] in family],key=lambda x:(-x['planning_gross_margin_usd'],x['method'],x['plan_sha256']))
            for mode in ('independent','coupled'):
                capcol=mode+'_capacity_mwh'
                capacity=max([x[capcol] for x in members],default=0.)
                for quote in cfg['quotes_mwh']:
                    choice=next((x for x in members if x[capcol]>=quote-1e-9),None)
                    b=dict(day=int(day),regime=regime,data_domain=domain,service_scope=scope,radius=radius,method=method,envelope=mode,quote_mwh=quote,commit_pre=choice is not None,candidate_count=len(members),available_capacity_mwh=float(capacity))
                    if choice is not None:
                        b.update(plan_path=choice['plan_path'],plan_sha256=choice['plan_sha256'],selected_method=choice['method'],planning_gross_margin_usd=choice['planning_gross_margin_usd'])
                    selected.append(b)
    selected=pd.DataFrame(selected);selected.to_csv(R/'selection_frozen.csv',index=False)
    dump(R/'selection_manifest.json',dict(source_rows=len(df),selected_rows=len(selected),source_plan_arrays=len({r['plan_sha256'] for r in records if r['plan_available']}),unavailable_precommitted_plans=int(sum(r['original_precommit'] and not r['plan_available'] for r in records)//len(cfg['task_power_relative_radii'])),selection_sha256=sha(R/'selection_frozen.csv'),candidate_sha256=sha(R/'candidate_capacity.csv'),protocol_sha256=sha(Path(__file__).with_name('protocol.json')),source_sha256=sha(__file__),labels_read=False,elapsed_seconds=time.perf_counter()-started))
    print('selection frozen',len(selected),'rows',round(time.perf_counter()-started,2),'s',flush=True)


def score():
    cfg=frozen_protocol();manifest=json.loads((R/'selection_manifest.json').read_text())
    if sha(R/'selection_frozen.csv')!=manifest['selection_sha256']:raise ValueError('Selection changed')
    decisions=pd.read_csv(R/'selection_frozen.csv');old=source_rows()
    # This is the first realized-outcome read in the new selection workflow.
    labels=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv').set_index('id_job',verify_integrity=True)
    validold=old[old.plan_path.notna()].sort_values('realized_score_available',ascending=False).drop_duplicates('plan_sha256')
    lookup=validold.set_index('plan_sha256').to_dict('index');cache={};rows=[]
    started=time.perf_counter()
    for i,r in enumerate(decisions.to_dict('records')):
        r.update(full_settlement=False,payment_due_mwh=0.,observed_paid_excess_mwh=0.,gross_margin_usd=None,portfolio_net_usd=None,observed_complete=False,model_certified=False,facility_certified=False)
        if not r['commit_pre']:
            r['status']='not_committed';rows.append(r);continue
        digest=r['plan_sha256'];key=(digest,r['radius'],r['envelope'])
        if key not in cache:
            z=dict(np.load(P/r['plan_path']));yy=labels.reindex(z['job_ids']);prior=lookup[digest]
            item=dict(complete=bool(yy.label_valid.fillna(False).all()),prior=prior)
            if item['complete']:
                runtime=yy.actual_runtime_slots.to_numpy(int);pw=yy.actual_power_mw.to_numpy()*float(prior['physical_replication_factor']);seconds=yy.actual_runtime_seconds.to_numpy()
                nt=len(z['event']);mask=z['participants'][:,None]&z['event'][None,:]
                item['complete']=bool(np.all(z['starts']+runtime<=nt) and np.all(runtime<=nt))
                if item['complete']:
                    a,b=task_maps(np.zeros(len(pw),int),z['origin'],z['starts'],z['destinations'],runtime,n_sites=4,n_slots=nt,service_mask=mask)
                    env=certify_box(a,b,pw,r['radius']*pw,slot_hours=.25)
                    event=np.asarray(b@pw).ravel();ref=np.asarray(a@pw).ravel();truth=np.maximum(ref-event,0)
                    invoice=np.maximum(np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0))[mask]-event,0)
                    safe=env.cell_safe_mw if r['envelope']=='coupled' else env.independent_safe_mw
                    signed=env.signed_lower_mwh if r['envelope']=='coupled' else float((a@((1-r['radius'])*pw)-b@((1+r['radius'])*pw)).sum()*.25)
                    gross=prior.get('realized_conservative_ac_saving_usd',np.nan)-prior['resource_cost_usd']
                    # Retain the original physical/accuracy tests; profitability is
                    # removed only from the settlement gate and remains an outcome.
                    checks=['realized_raw_limit_pass','realized_deadline_pass','realized_resource_pass','realized_power_pass','realized_transfer_pass','realized_electrical_pass','realized_accuracy_pass']
                    accepted=all(pd.notna(prior.get(k)) and bool(prior[k]) for k in checks)
                    item.update(invoice=invoice,safe=safe,truth=truth,signed_lower=signed,signed_observed=float((ref-event).sum()*.25),gross=gross,accepted=accepted,reference_energy=float(ref.sum()*.25))
            cache[key]=item
        item=cache[key];quote=float(r['quote_mwh'])
        if not item['complete'] or 'safe' not in item or not np.isfinite(item.get('gross',np.nan)):
            r.update(status='outcome_unavailable',risk_loss_upper_mwh=quote,shortfall_mwh=quote);rows.append(r);continue
        alloc=allocate_safe_credit(item['invoice'],item['safe'],quote,signed_delivery_cap_mwh=item['signed_lower'])
        actual_pay=alloc.paid_mwh if item['accepted'] else 0.
        excess=float(np.maximum(alloc.cell_credit_mw-item['truth'],0).sum()*.25) if item['accepted'] else 0.
        certified=bool(item['accepted'] and item['signed_lower']>=quote-1e-8 and alloc.paid_mwh>=quote-1e-8)
        shortfall=max(0.,quote-max(0.,item['signed_observed']))
        # All observed commitments enter this net value, including nonsettled ones.
        r.update(status='observed',observed_complete=True,full_settlement=certified,model_certified=certified,payment_due_mwh=actual_pay,observed_paid_excess_mwh=excess,risk_loss_upper_mwh=excess,signed_delivery_mwh=item['signed_observed'],certified_delivery_mwh=item['signed_lower'],gross_margin_usd=item['gross'],portfolio_net_usd=item['gross']-cfg['payment_price_usd_mwh']*actual_pay,shortfall_mwh=shortfall)
        for penalty in cfg['shortfall_prices_usd_mwh']:
            r[f'net_penalty_{int(penalty)}_usd']=r['portfolio_net_usd']-penalty*shortfall
        rows.append(r)
    frame=pd.DataFrame(rows);frame.to_csv(R/'scored_contracts.csv',index=False)
    grp=['data_domain','service_scope','method','envelope','radius','quote_mwh']
    result=[]
    for key,g in frame.groupby(grp):
        out=dict(zip(grp,key));comm=g[g.commit_pre];obs=comm[comm.observed_complete]
        out.update(offers=len(g),commitments=len(comm),observed_commitments=len(obs),unknown_commitments=len(comm)-len(obs),settlements=int(g.full_settlement.sum()),settled_mwh=float(g.full_settlement.sum()*key[-1]),payment_all_commitments_mwh=float(comm.payment_due_mwh.sum()),paid_excess_observed_mwh=float(comm.observed_paid_excess_mwh.sum()),mean_paid_risk_upper_mwh=float(comm.risk_loss_upper_mwh.mean()) if len(comm) else None,observed_portfolio_net_usd=float(obs.portfolio_net_usd.sum()),negative_observed_commitments=int((obs.portfolio_net_usd<0).sum()),physical_facility_certified=int(g.facility_certified.sum()))
        for penalty in cfg['shortfall_prices_usd_mwh']:out[f'observed_net_penalty_{int(penalty)}_usd']=float(obs[f'net_penalty_{int(penalty)}_usd'].sum())
        result.append(out)
    summary=pd.DataFrame(result);summary.to_csv(R/'summary.csv',index=False)
    dump(R/'score_manifest.json',dict(decision_sha256=sha(R/'selection_frozen.csv'),labels_sha256=sha(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'),scored_rows=len(frame),unique_closed_plan_envelopes=len(cache),maximum_observed_paid_excess_mwh=float(frame.observed_paid_excess_mwh.max()),elapsed_seconds=time.perf_counter()-started,physical_boundary='reconstructed closed-task GPU power; shared relative-error envelope is an explicit assumption',profitability_used_as_settlement_gate=False))
    print(summary.query("radius==0.05 and quote_mwh==0.01 and method in ['ProposedFixed','ProposedSpatial']").to_string(index=False),flush=True)

if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('stage',choices=['prepare','score','all']);args=a.parse_args()
    if args.stage in ('prepare','all'):prep()
    if args.stage in ('score','all'):score()
