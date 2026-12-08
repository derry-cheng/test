"""Exact selection over a finite family of independently validated contracts.

Only pre-outcome rows are accepted. Every selected witness, baseline, quantity
and risk budget is retained byte-for-byte. This is enumeration of a disjunctive
feasible set, not a fitted or outcome-dependent selector. Statistical guarantees
must cover the entire prespecified family before this selection is applied.
"""
from __future__ import annotations
import math


def select_verified_policy(candidates, *, family, output_method):
    """Maximize a verified planning margin over the supplied finite family.

    Missing / unavailable candidates stay in the audit denominator. A policy
    upper bound is a valid union upper bound only when every family member has
    a finite certified bound or a certified infeasibility result.
    """
    rows=list(candidates)
    if len(rows)!=len(family) or {r['method'] for r in rows}!=set(family):
        raise ValueError('Exactly one predeclared row per policy is required')
    forbidden={'settled','full_service','score_status','realized_paid_mwh'}
    if any(any(k.startswith('realized_') or k in forbidden for k in r) for r in rows):
        raise ValueError('Outcome fields cannot enter precommitment selection')
    match=('day','target_jobs','regime','data_domain','service_scope','offered_quantity_mwh','input_sha256','mean_risk_budget_mwh','tail_risk_budget_mwh','accuracy_budget_mw2')
    for field in match:
        values=[r.get(field) for r in rows]
        if any(v!=values[0] for v in values):raise ValueError('Unmatched policy inputs: '+field)
    eligible=[r for r in rows if r.get('commit_pre') and r.get('plan_path') and math.isfinite(float(r.get('minimum_policy_margin_usd',float('nan'))))]
    order={name:i for i,name in enumerate(family)}
    if eligible:
        selected=max(eligible,key=lambda r:(float(r['minimum_policy_margin_usd']),-order[r['method']]))
    else:
        selected=min(rows,key=lambda r:order[r['method']])
    out=dict(selected)
    out.update(method=output_method,selected_policy=selected['method'] if eligible else None,
               commit_pre=bool(eligible),selection='maximum independently verified pre-outcome margin; fixed family-order tie break',
               policy_family=list(family),candidate_count=len(rows),eligible_candidate_count=len(eligible),
               selection_uses_outcomes=False)
    if not eligible:
        out.pop('plan_path',None);out.pop('plan_sha256',None);out.pop('electrical_witnesses',None)
        out['planning_status']='no_verified_policy_family_commitment'
    bounds=[];complete=True
    for r in rows:
        b=r.get('objective_upper')
        if b is not None and math.isfinite(float(b)):bounds.append(float(b))
        elif r.get('planning_status')=='outer_master_infeasible':pass
        else:complete=False
    out['union_objective_upper']=max(bounds) if complete and bounds else None
    out['union_objective_lower']=float(selected['minimum_policy_margin_usd']) if eligible else None
    out['union_absolute_gap']=max(0.,out['union_objective_upper']-out['union_objective_lower']) if eligible and out['union_objective_upper'] is not None else None
    return out
