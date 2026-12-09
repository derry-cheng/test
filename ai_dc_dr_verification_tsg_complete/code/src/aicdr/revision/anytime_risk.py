"""Time-uniform risk bounds for adaptively admitted, bounded contract losses.

The target is the average of the conditional loss distributions at the actual
pre-outcome admission times. It is not the risk of an unobserved future date.
Policies may depend on completed history and the current authorized context.
Every unknown admitted label is charged the externally declared physical bound.
No independent-days or stationary-distribution assumption is used.
"""
from __future__ import annotations
import numpy as np


def cumulative_predictable_upper(observed_sum, *, error_probability, lambdas):
    """Ville bounds from exp(lambda*S + (1-exp(lambda))*M), lambda<0.

    For X in [0,1], E exp(lambda X) <= exp((exp(lambda)-1) E X).
    M is the sum of predictable conditional means. A finite union over lambda
    makes minimization over the declared grid valid at every stopping time.
    """
    x=np.asarray(observed_sum,float);lam=np.asarray(lambdas,float)
    if not np.isfinite(x).all() or np.any(x<0) or lam.ndim!=1 or not len(lam) or not np.isfinite(lam).all() or np.any(lam>=0) or not 0<error_probability<1:
        raise ValueError('Finite nonnegative cumulative sums and fixed negative lambda grid required')
    log_budget=np.log(len(lam)/error_probability)
    return np.min((log_budget-x[...,None]*lam)/(-np.expm1(lam)),axis=-1)


def certify_adaptive_admitted_risk(losses,admissions,*,physical_bound,delta_risk=.05,gamma=.9,
                                   thresholds=None,lambdas=None):
    """Return simultaneous prefix bounds for a predeclared policy family.

    Arrays are chronological opportunity-by-policy. Admission decisions must be
    measurable before their outcomes. Missing labels remain in the committed
    denominator with loss equal to the physical upper bound. Physical bounds,
    lambda and hinge grids must be declared independently of the outcomes.
    """
    x=np.asarray(losses,float);a=np.asarray(admissions)
    if x.ndim==1:x=x[:,None]
    if a.ndim==1:a=a[:,None]
    if x.ndim!=2 or not len(x) or a.shape!=x.shape or not np.isin(a,[0,1,False,True]).all():raise ValueError('Aligned, nonempty chronology and frozen binary admissions required')
    n,k=x.shape;a=a.astype(bool)
    bounds=np.broadcast_to(np.asarray(physical_bound,float),(k,))
    if not np.isfinite(bounds).all() or np.any(bounds<=0) or np.any(np.isinf(x)) or np.any(np.nan_to_num(x,nan=0)<0) or np.any(np.nan_to_num(x,nan=0)>bounds+1e-12):raise ValueError('Loss outside an externally established physical envelope')
    if not 0<delta_risk<1 or not 0<gamma<1:raise ValueError('Valid confidence and tail levels required')
    eta=np.asarray(np.linspace(0,.95,20) if thresholds is None else thresholds,float)
    lam=np.asarray([-16.,-8.,-4.,-2.,-1.,-.5,-.2,-.1,-.05] if lambdas is None else lambdas,float)
    if eta.ndim!=1 or not len(eta) or not np.isfinite(eta).all() or np.any((eta<0)|(eta>=1)):raise ValueError('Finite prespecified hinge grid in [0,1) required')
    y=np.where(np.isnan(x),bounds,x)/bounds
    count=np.cumsum(a,axis=0);alpha=delta_risk/(k*(1+len(eta)))
    cumulative=np.cumsum(a*y,axis=0)
    u=cumulative_predictable_upper(cumulative,error_probability=alpha,lambdas=lam)
    with np.errstate(divide='ignore',invalid='ignore'):
        mean=bounds*np.minimum(1,u/count)
    tail=np.broadcast_to(bounds,(n,k)).copy();selected=np.ones((n,k))
    for h in eta:
        summed=np.cumsum(a*np.maximum(y-h,0)/(1-h),axis=0)
        u=cumulative_predictable_upper(summed,error_probability=alpha,lambdas=lam)
        with np.errstate(divide='ignore',invalid='ignore'):candidate=bounds*(h+(1-h)*u/(count*(1-gamma)))
        better=candidate<tail;selected=np.where(better,h,selected);tail=np.minimum(tail,candidate)
    return dict(mean_upper=np.where(count>0,mean,np.inf),cvar_upper=np.where(count>0,tail,np.inf),admitted_count=count,
                selected_threshold=selected,missing_admitted_labels=np.cumsum(a&np.isnan(x),axis=0),
                delta_risk=delta_risk,gamma=gamma,thresholds=eta,lambdas=lam,
                scope='Average predictable conditional distributions at admitted times; simultaneous all-prefix bound',
                future_single_contract_guarantee=False)
