"""Time-uniform certificates with correlated same-date contract opportunities.

All same-date gates are fixed before that date's outcomes. The block is one
martingale increment; methods, topologies and quote alternatives within a date
are never treated as independent replicates. Unknown admitted losses are
charged their predeclared physical bound.
"""
from __future__ import annotations
import numpy as np
from .anytime_risk import cumulative_predictable_upper


def certify_grouped_paid_risk(losses, admissions, *, contract_bound,
                              delta_risk=.05,gamma=.9,thresholds=None,lambdas=None):
    """Arrays have shape (chronological date, opportunity, frozen policy).

    Bounds target the mixture of predictable loss distributions at admitted
    opportunities. contract_bound is a common ex-ante MWh ceiling per policy.
    Dependence within and between dates is permitted by the bounded-increment
    supermartingale argument; gate predictability is an external prerequisite.
    """
    x=np.asarray(losses,float);a=np.asarray(admissions)
    if x.ndim!=3 or min(x.shape)==0 or a.shape!=x.shape or not np.isin(a,[0,1]).all():
        raise ValueError('Aligned date-by-opportunity-by-policy arrays required')
    nd,no,k=x.shape;a=a.astype(bool)
    bound=np.broadcast_to(np.asarray(contract_bound,float),(k,))
    if not np.isfinite(bound).all() or np.any(bound<=0) or np.isinf(x).any():
        raise ValueError('Positive finite ex-ante physical bounds required')
    checked=np.nan_to_num(x,nan=0.)
    if np.any(checked<0) or np.any(checked>bound+1e-12):
        raise ValueError('Loss outside its physical contract ceiling')
    if not 0<delta_risk<1 or not 0<gamma<1:raise ValueError('Invalid risk probability')
    eta=np.asarray(np.linspace(0,.95,20) if thresholds is None else thresholds,float)
    lam=np.asarray([-16.,-8.,-4.,-2.,-1.,-.5,-.2,-.1,-.05] if lambdas is None else lambdas,float)
    if eta.ndim!=1 or not len(eta) or not np.isfinite(eta).all() or np.any((eta<0)|(eta>=1)):
        raise ValueError('A fixed finite hinge grid in [0,1) is required')
    y=np.where(np.isnan(x),bound,x)/bound
    count=np.cumsum(a.sum(axis=1),axis=0);alpha=delta_risk/(k*(1+len(eta)))
    total=np.cumsum((a*y).sum(axis=1)/no,axis=0)
    upper=cumulative_predictable_upper(total,error_probability=alpha,lambdas=lam)
    with np.errstate(divide='ignore',invalid='ignore'):
        mean=bound*np.minimum(1.,no*upper/count)
    tail=np.broadcast_to(bound,(nd,k)).copy();chosen=np.ones((nd,k))
    for h in eta:
        partial=np.cumsum((a*np.maximum(y-h,0)/(1-h)).sum(axis=1)/no,axis=0)
        u=cumulative_predictable_upper(partial,error_probability=alpha,lambdas=lam)
        with np.errstate(divide='ignore',invalid='ignore'):
            val=bound*(h+(1-h)*no*u/(count*(1-gamma)))
        improve=val<tail;chosen=np.where(improve,h,chosen);tail=np.minimum(tail,val)
    return dict(mean_upper=np.where(count>0,mean,np.inf),
                cvar_upper=np.where(count>0,tail,np.inf),admitted_count=count,
                selected_threshold=chosen,missing_labels=np.cumsum((a&np.isnan(x)).sum(axis=1),axis=0),
                independent_replicates_assumed=False,block_count=nd,
                opportunities_per_block=no,policy_count=k,delta_risk=delta_risk,
                gamma=gamma,future_single_date_guarantee=False,
                target='Mixture of predictable physical paid-loss distributions at admitted opportunities')
