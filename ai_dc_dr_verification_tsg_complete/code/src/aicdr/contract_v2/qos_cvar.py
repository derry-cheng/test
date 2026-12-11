"""Source-equation QoS-CVaR control from Han et al., TSG DOI 3623107.

Implements the native queueing loss (Eq.14) and the empirical CVaR epigraph
(Eqs.19--21). This loss has queueing units; it is not excess-credit energy.
Its affine location/scale structure permits exact elimination of the hinge
variables when workload-error scenarios are fixed before optimization.
"""
from __future__ import annotations
import numpy as np


def empirical_cvar(values,confidence=.95,axis=0):
    """Exact equally weighted empirical CVaR, including a fractional tail atom."""
    a=np.asarray(values,float)
    if a.ndim<1 or not np.isfinite(a).all() or not 0<=confidence<1:raise ValueError('Finite samples and confidence in [0,1) required')
    a=np.moveaxis(a,axis,0);n=len(a)
    if n==0:raise ValueError('At least one sample required')
    ordered=np.sort(a,axis=0)[::-1];mass=n*(1-confidence);k=int(np.floor(mass+1e-12));fraction=mass-k
    total=ordered[:k].sum(axis=0)
    if fraction>1e-12:total=total+fraction*ordered[k]
    return total/mass


def queueing_loss(online_servers,workload,*,service_rate=50.,maximum_delay_s=.3):
    mu=float(service_rate);td=float(maximum_delay_s)
    if not np.isfinite([mu,td]).all() or mu<=0 or td<=1/mu:raise ValueError('Positive service rate and delay above service time required')
    x,l=np.asarray(online_servers,float),np.asarray(workload,float)
    if not np.isfinite(x).all() or not np.isfinite(l).all() or np.any(x<0):raise ValueError('Finite queue state required')
    return mu+(1-mu*td)*(x*mu-l)


def cvar_workload_headroom(errors,*,confidence=.95,service_rate=50.,maximum_delay_s=.3,risk_limit=0.):
    """CVaR(H)<=psi iff workload + headroom <= online_servers * mu."""
    mu=float(service_rate);td=float(maximum_delay_s)
    if mu<=0 or td<=1/mu or not np.isfinite([mu,td,risk_limit]).all():raise ValueError('Invalid native QoS parameters')
    return empirical_cvar(errors,confidence,axis=0)+(mu-risk_limit)/(mu*td-1)
