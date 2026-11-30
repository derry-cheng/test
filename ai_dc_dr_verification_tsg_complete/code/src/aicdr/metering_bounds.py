"""Physical-unit metering integrals and deterministic credit-error transport."""
from __future__ import annotations
import numpy as np


def interval_energy_wh(time_seconds, power_watts, left, right):
    """Integrate the piecewise-linear sensor trace, including both endpoints."""
    t=np.asarray(time_seconds,float);p=np.asarray(power_watts,float)
    if t.ndim!=1 or t.shape!=p.shape or len(t)<2 or not np.isfinite(t).all() or not np.isfinite(p).all():
        raise ValueError('Finite paired timestamp/power samples are required')
    if np.any(np.diff(t)<=0) or left<t[0] or right>t[-1] or right<=left:
        raise ValueError('Requested integration interval is outside the ordered trace')
    take=(t>left)&(t<right)
    xx=np.r_[left,t[take],right]-left
    yy=np.r_[np.interp(left,t,p),p[take],np.interp(right,t,p)]
    return float(np.trapezoid(yy,xx)/3600.)


def credit_transport_bound(baseline_new, reference_new, metered_carry,
                           reference_carry, meter, dt_hours=.25):
    """Return the original excess credit and a valid one-sided metering bound.

    For any common event meter x, [[a-x]+-[b-x]+]+ <= [a-b]+.
    Decomposing a-b into pending and carry terms gives F <= A_new + D_carry.
    The result does not require carry power to be invariant under the event.
    """
    bn,b0,cm,c0,m=map(lambda a:np.asarray(a,float),
                     (baseline_new,reference_new,metered_carry,reference_carry,meter))
    if not (bn.shape==b0.shape==cm.shape==c0.shape==m.shape):
        raise ValueError('Meter and cohort arrays must have the same physical cells')
    if dt_hours<=0 or not all(np.isfinite(x).all() for x in (bn,b0,cm,c0,m)):
        raise ValueError('Nonfinite physical inputs or nonpositive interval')
    false=float(np.maximum(np.maximum(bn+cm-m,0)-np.maximum(b0+c0-m,0),0).sum()*dt_hours)
    workload=float(np.maximum(bn-b0,0).sum()*dt_hours)
    carry=float(np.maximum(cm-c0,0).sum()*dt_hours)
    return dict(false_credit_mwh=false,workload_bound_mwh=workload,
                carry_error_bound_mwh=carry,total_bound_mwh=workload+carry,
                numerical_slack_mwh=workload+carry-false)


def top_tail(x,level=.9):
    x=np.asarray(x,float)
    if x.ndim!=1 or not len(x) or not 0<=level<1:
        raise ValueError('A nonempty loss vector and a valid confidence are required')
    k=max(1,int(np.ceil((1-level)*len(x))))
    return float(np.sort(x)[-k:].mean())


def risk_budget_after_meter_error(mean_budget,tail_budget,meter_error_bounds,level=.9):
    """Allocate a declared mean/top-k budget to workload and meter uncertainty.

    A negative remaining budget is an explicit empty risk domain. It is never
    replaced with a feasible zero-workload certificate.
    """
    d=np.asarray(meter_error_bounds,float)
    if d.ndim!=1 or not len(d) or np.any(d<0) or not np.isfinite(d).all():
        raise ValueError('Nonnegative finite per-day meter bounds are required')
    remaining_mean=float(mean_budget-d.mean())
    remaining_tail=float(tail_budget-top_tail(d,level))
    return dict(workload_mean_budget=remaining_mean,workload_tail_budget=remaining_tail,
                admissible=remaining_mean>=0 and remaining_tail>=0,
                mean_meter_budget=float(d.mean()),tail_meter_budget=top_tail(d,level))
