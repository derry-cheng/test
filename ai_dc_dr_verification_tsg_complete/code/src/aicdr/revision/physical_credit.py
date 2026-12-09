"""Tight rectangular metering certificates for physically payable energy.

Powers are MW and interval lengths are hours. Measurement envelopes must be
established independently of the unknown event outcome. An empirical residual
quantile alone is not a deterministic physical envelope.
"""
from __future__ import annotations
import numpy as np


def _aligned(*arrays):
    values = tuple(np.asarray(a, dtype=float) for a in arrays)
    if not values or any(v.shape != values[0].shape for v in values):
        raise ValueError('All arrays must refer to the same physical cells')
    if not all(np.isfinite(v).all() for v in values):
        raise ValueError('Finite physical arrays required')
    return values


def physical_credit_transport(estimated_baseline, reference_baseline,
                              event_meter, physical_event, *, dt_hours=.25):
    """F_phys <= sum([bhat-b0]+ + [p-pmeter]+) dt, for arbitrary errors.

    The same-cell cancellation sharpens the right hand side to
    sum([bhat-b0+p-pmeter]+) dt. Both are returned so budget allocation
    can preserve cancellation or use separate certified component bounds.
    """
    bh, b0, pm, p = _aligned(estimated_baseline, reference_baseline,
                             event_meter, physical_event)
    if not np.isfinite(dt_hours) or dt_hours <= 0:
        raise ValueError('Positive finite interval required')
    nominal = np.maximum(bh-pm, 0)
    truth = np.maximum(b0-p, 0)
    false = float(np.maximum(nominal-truth, 0).sum()*dt_hours)
    b = float(np.maximum(bh-b0, 0).sum()*dt_hours)
    e = float(np.maximum(p-pm, 0).sum()*dt_hours)
    joint = float(np.maximum(bh-b0+p-pm, 0).sum()*dt_hours)
    return dict(physical_excess_mwh=false,baseline_exposure_mwh=b,
                event_undermeasurement_mwh=e,joint_bound_mwh=joint,
                component_bound_mwh=b+e,numerical_slack_mwh=joint-false)


def maximal_rectangular_credit(baseline_lower, baseline_upper,
                               event_lower, event_upper, *, quantity_mwh=None,
                               dt_hours=.25):
    """Largest cellwise credit valid for every point in a closed rectangle.

    For b in [bL,bU] and p in [pL,pU], min [b-p]+ = [bL-pU]+.
    An optional procurement ceiling uniformly scales this credit and cannot
    increase its physical excess. It does not certify the input envelopes.
    """
    bl,bu,pl,pu = _aligned(baseline_lower,baseline_upper,event_lower,event_upper)
    if np.any(bl>bu) or np.any(pl>pu) or min(bl.min(initial=0),pl.min(initial=0))<0:
        raise ValueError('Ordered nonnegative physical intervals required')
    if not np.isfinite(dt_hours) or dt_hours<=0:
        raise ValueError('Positive finite interval required')
    credit=np.maximum(bl-pu,0);available=float(credit.sum()*dt_hours)
    if quantity_mwh is None:quantity=available
    else:
        quantity=float(quantity_mwh)
        if not np.isfinite(quantity) or quantity<0:raise ValueError('Nonnegative finite quantity required')
    alpha=0. if available==0 else min(1.,quantity/available)
    return dict(credit_mw=alpha*credit,available_mwh=available,
                paid_mwh=alpha*available,payment_scale=alpha,
                guarantee='Pointwise maximal credit on the supplied physical rectangle')
