"""Independent physical and chronological verification of AC witnesses.

All powers are MW/Mvar, durations hours, and rates MW/hour. Initial and terminal
states are input obligations. They cannot be fitted to an event's output.
"""
from __future__ import annotations
from copy import deepcopy
import numpy as np
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.idx_bus import VMIN, VMAX
from pypower.idx_gen import GEN_BUS, PMIN, PMAX, QMIN, QMAX
from pypower.idx_brch import F_BUS, T_BUS, RATE_A


def _violation(x):
    return float(np.maximum(np.asarray(x), 0).max(initial=0.))


def physical_residuals(case, loads, voltage, pg, qg):
    c = ext2int(deepcopy(case))
    l, v, p, q = (np.asarray(x) for x in (loads, voltage, pg, qg))
    nb, ng = len(c['bus']), len(c['gen'])
    if l.ndim != 2 or not len(l) or l.shape[1] != 2*nb or v.shape != (len(l),nb) or p.shape != (len(l),ng) or q.shape != p.shape:
        raise ValueError('Aligned nonempty time-by-bus and time-by-generator arrays required')
    if not all(np.isfinite(x).all() for x in (l,v,p,q)):
        raise ValueError('Nonfinite physical witness')
    y,yf,yt = makeYbus(c['baseMVA'],c['bus'],c['branch'])
    y,yf,yt = (x.toarray() for x in (y,yf,yt))
    gb = c['gen'][:,GEN_BUS].astype(int)
    injection = -l[:,:nb].astype(complex)-1j*l[:,nb:]
    for j,b in enumerate(gb):
        injection[:,b] += p[:,j]+1j*q[:,j]
    mismatch = v*(v@y.T).conj()*c['baseMVA']-injection
    f,t = (c['branch'][:,i].astype(int) for i in (F_BUS,T_BUS))
    sf = v[:,f]*(v@yf.T).conj()*c['baseMVA']
    st = v[:,t]*(v@yt.T).conj()*c['baseMVA']
    rating = np.where(c['branch'][:,RATE_A]>0,c['branch'][:,RATE_A],np.inf)
    cost=c['gencost'][:,4:7]
    return dict(maximum_nodal_residual_mva=float(abs(mismatch).max()),
        maximum_apparent_loading=float((np.maximum(abs(sf),abs(st))/rating).max()),
        maximum_voltage_violation_pu=max(_violation(c['bus'][:,VMIN]-abs(v)),_violation(abs(v)-c['bus'][:,VMAX])),
        maximum_generator_active_violation_mw=max(_violation(c['gen'][:,PMIN]-p),_violation(p-c['gen'][:,PMAX])),
        maximum_generator_reactive_violation_mvar=max(_violation(c['gen'][:,QMIN]-q),_violation(q-c['gen'][:,QMAX])),
        generation_cost_usd_per_hour=(cost[:,0]*p*p+cost[:,1]*p+cost[:,2]).sum(axis=1).tolist())


def accepted(metrics, balance_tolerance=1e-5, limit_tolerance=1e-6):
    names=['maximum_nodal_residual_mva','maximum_apparent_loading','maximum_voltage_violation_pu',
           'maximum_generator_active_violation_mw','maximum_generator_reactive_violation_mvar']
    if not all(k in metrics and np.isfinite(metrics[k]) for k in names):
        return False
    return bool(metrics[names[0]]<=balance_tolerance and metrics[names[1]]<=1+limit_tolerance
        and metrics[names[2]]<=limit_tolerance and metrics[names[3]]<=balance_tolerance
        and metrics[names[4]]<=balance_tolerance)


def transition_residuals(pg, *, initial_generation_mw, terminal_generation_mw,
                         ramp_up_mw_per_hour, ramp_down_mw_per_hour, dt_hours=.25):
    p=np.asarray(pg,float)
    if p.ndim!=2 or not len(p) or dt_hours<=0 or not np.isfinite(p).all():
        raise ValueError('Nonempty finite trajectory and positive interval required')
    ng=p.shape[1]
    initial,terminal,up,down=(np.asarray(x,float) for x in
        (initial_generation_mw,terminal_generation_mw,ramp_up_mw_per_hour,ramp_down_mw_per_hour))
    if any(x.shape!=(ng,) or not np.isfinite(x).all() for x in (initial,terminal,up,down)) or np.any(up<0) or np.any(down<0):
        raise ValueError('Finite per-generator boundaries and nonnegative ramp rates required')
    increments=np.diff(np.vstack([initial,p,terminal]),axis=0)
    violations=np.maximum(np.maximum(increments-up*dt_hours,-increments-down*dt_hours),0)
    return dict(maximum_ramp_violation_mw=float(violations.max()),
        initial_transition_violation_mw=float(violations[0].max()),
        terminal_transition_violation_mw=float(violations[-1].max()),
        internal_transition_violation_mw=float(violations[1:-1].max(initial=0.)),
        checked_transitions=len(increments),includes_both_boundary_transitions=True)


def verify_trajectory(case, loads, voltage, pg, qg, **transitions):
    dt=float(transitions.get('dt_hours',.25))
    metrics=physical_residuals(case,loads,voltage,pg,qg)
    metrics.update(transition_residuals(pg,**transitions))
    metrics['generation_cost_usd']=dt*sum(metrics.pop('generation_cost_usd_per_hour'))
    metrics['certificate_success']=accepted(metrics) and metrics['maximum_ramp_violation_mw']<=1e-5
    metrics['global_ac_optimality_claimed']=False
    return metrics
