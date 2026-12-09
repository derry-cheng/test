"""Admission-conditional mean/CVaR certificates for a frozen finite policy family.

The certificate requires independent identically distributed calibration units,
policy fitting independent of those units, and an externally established physical
loss bound. It does not certify rolling, overlapping, or adaptively examined time
series. Every policy's ex-ante admission gate must be observed for every unit.
Unknown admitted losses are conservatively assigned the physical upper bound.

A deterministic envelope Y >= F(z) for every feasible workload schedule transfers
this statistical certificate to any subsequent schedule chosen by the policy.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.special import rel_entr


def bernoulli_kl(p, q):
    p, q = np.broadcast_arrays(np.asarray(p, float), np.asarray(q, float))
    if not np.isfinite(p).all() or not np.isfinite(q).all() or np.any((p < 0) | (p > 1) | (q < 0) | (q > 1)):
        raise ValueError('KL arguments must lie in [0,1]')
    with np.errstate(divide='ignore', invalid='ignore'):
        return rel_entr(p,q) + rel_entr(1-p,1-q)


def mean_upper(empirical_mean, n: int, error_probability: float):
    """Chernoff-KL upper bound for independent [0,1] observations.

    The Bernoulli moment-generating function dominates that of any bounded
    observation with the same mean. Bisection returns the upper bracket, so
    floating-point termination never deliberately rounds the bound downward.
    """
    p = np.asarray(empirical_mean, float)
    if n < 1 or not 0 < error_probability < 1 or not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError('Invalid bounded mean, sample count, or error probability')
    target = np.log(1/error_probability)/n
    lo = p.copy(); hi = np.ones_like(p)
    for _ in range(70):
        mid = (lo+hi)/2
        divergence = bernoulli_kl(p, mid)
        lower = divergence < target
        lo = np.where(lower, mid, lo); hi = np.where(lower, hi, mid)
    return np.where(p == 1, 1., hi)


@dataclass(frozen=True)
class CalibrationAssumptions:
    independent_identically_distributed_units: bool
    policies_frozen_before_calibration: bool
    physical_envelope_verified: bool
    admission_decisions_precede_outcomes: bool

    def check(self):
        if not all(self.__dict__.values()):
            raise ValueError('Population certification requires every declared assumption')


def certify_admitted_risk(loss_envelopes, admissions, *, bound, gamma=.9,
                          delta=.05, eta_grid=None,
                          assumptions: CalibrationAssumptions):
    """Simultaneous upper bounds for E[F|admit] and CVaR_gamma(F|admit).

    Arrays are (calibration unit, frozen policy). Candidate selection may occur
    after calibration because a union bound covers the complete policy family.
    Bounds cannot be data-dependent maxima. NaN losses denote incomplete labels;
    missing admissions are rejected rather than removed from the denominator.
    """
    assumptions.check()
    x=np.asarray(loss_envelopes,float);a=np.asarray(admissions)
    if x.ndim!=2 or a.shape!=x.shape or x.shape[0]<1 or x.shape[1]<1:
        raise ValueError('Aligned nonempty unit-by-policy arrays required')
    if not np.isin(a,[False,True]).all():raise ValueError('Every admission must be a frozen binary decision')
    a=a.astype(bool);n,k=x.shape
    b=np.broadcast_to(np.asarray(bound,float),(k,))
    if np.any(~np.isfinite(b)) or np.any(b<=0):raise ValueError('Strictly positive physical upper bounds required')
    if np.any(np.isinf(x)) or np.any(np.nan_to_num(x,nan=0)<0) or np.any(np.nan_to_num(x,nan=0)>b+1e-12):
        raise ValueError('Loss outside declared physical envelope')
    if not 0<gamma<1 or not 0<delta<1:raise ValueError('Invalid confidence or tail fraction')
    etas=np.asarray(np.linspace(0,1,21) if eta_grid is None else eta_grid,float)
    if etas.ndim!=1 or not len(etas) or not np.isfinite(etas).all() or np.any((etas<0)|(etas>1)):
        raise ValueError('A prespecified finite [0,1] threshold grid is required')
    # A fixed threshold eta=1 has exact upper bound B and uses no random bound.
    levels=etas[etas<1]
    alpha=delta/(k*(2+len(levels)))
    y=np.where(np.isnan(x),b,x)/b
    p_lower=1-mean_upper((~a).mean(axis=0),n,alpha)
    numerator_upper=mean_upper((a*y).mean(axis=0),n,alpha)
    with np.errstate(divide='ignore',invalid='ignore'):
        mu=b*np.minimum(1.,numerator_upper/p_lower)
    tail=b.copy();chosen=np.ones(k)
    for eta in levels:
        z=a*np.maximum(y-eta,0)/(1-eta)
        u=mean_upper(z.mean(axis=0),n,alpha)
        with np.errstate(divide='ignore',invalid='ignore'):
            trial=b*(eta+(1-eta)*u/(p_lower*(1-gamma)))
        improve=trial<tail;tail=np.minimum(tail,trial);chosen=np.where(improve,eta,chosen)
    usable=p_lower>0
    return dict(mean_upper=np.where(usable,mu,np.inf),cvar_upper=np.where(usable,tail,np.inf),
                admission_probability_lower=p_lower,threshold_fraction=chosen,
                eligible=usable,calibration_units=n,policy_count=k,gamma=gamma,delta=delta,
                individual_error_probability=alpha,missing_admitted_labels=(a&np.isnan(x)).sum(axis=0),
                assumption_scope=assumptions.__dict__.copy())
