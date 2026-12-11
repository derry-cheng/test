"""Complete-cycle generation-cost floor from conserved workload energy.

The relaxation removes network, site, ramp, and generator bounds. It retains
nonnegative added demand and its total energy. For passive AC networks and
nondecreasing aggregate generation cost, the resulting value bounds every
feasible complete-cycle AC policy from below.
"""
from __future__ import annotations
import numpy as np
from scipy.optimize import brentq


def conserved_energy_cost_floor(native_load_mw,task_energy_mwh,quadratic_costs,*,slot_hours=.25,reserve_usd=1e-6):
    base=np.asarray(native_load_mw,float);cost=np.asarray(quadratic_costs,float)
    if base.ndim!=1 or not len(base) or cost.ndim!=2 or cost.shape[1]!=3 or not np.isfinite(base).all() or not np.isfinite(cost).all() or np.any(base<0) or np.any(cost[:,0]<=0) or task_energy_mwh<0 or slot_hours<=0:
        raise ValueError('Finite nonnegative load/energy and strictly convex costs required')
    a,b,c=cost.T;curvature=1/np.sum(1/a);linear=curvature*np.sum(b/a)
    if np.min(2*curvature*base+linear)<0:raise ValueError('Aggregate cost must be nondecreasing on the physical load domain')
    target=float(task_energy_mwh/slot_hours)
    if target==0:total=base.copy();level=float(base.min())
    else:
        level=brentq(lambda level:float(np.maximum(level-base,0).sum()-target),float(base.min()),float(base.max()+target),xtol=1e-12)
        total=np.maximum(base,level)
    price=2*curvature*total+linear;generation=(price[:,None]-b[None,:])/(2*a[None,:])
    value=float((a[None,:]*generation**2+b[None,:]*generation+c[None,:]).sum()*slot_hours)
    correction=reserve_usd+1e-10*abs(value)
    return dict(lower_cost_usd=value-correction,unrounded_relaxation_cost_usd=value,constant_marginal_threshold=level,
                redistributed_load_mw=total-base,relaxed_generation_mw=generation,
                energy_residual_mwh=float(abs((total-base).sum()*slot_hours-task_energy_mwh)),floating_reserve_usd=correction)
