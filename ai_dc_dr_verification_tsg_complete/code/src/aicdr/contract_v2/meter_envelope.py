"""Date-block split calibration of complete task-age measurement envelopes.

Coverage is a marginal statement for exchangeable date blocks at a fixed
split. The functions do not assert exchangeability for chronological traces,
conditional coverage, facility coverage, or a guarantee for adaptive reuse.
"""
from __future__ import annotations
import math
import numpy as np


def split_rank_radius(calibration_scores, alpha: float) -> dict:
    """Finite-sample split-conformal upper quantile, including the +infinity rank."""
    scores=np.asarray(calibration_scores,float)
    if scores.ndim!=1 or len(scores)==0 or not np.isfinite(scores).all() or np.any(scores<0):
        raise ValueError('Nonempty finite nonnegative independent-block scores required')
    if not 0<alpha<1:raise ValueError('alpha must be in (0,1)')
    rank=int(math.ceil((len(scores)+1)*(1-alpha)-1e-12))
    radius=float(np.sort(scores)[rank-1]) if rank<=len(scores) else math.inf
    return dict(radius=radius,rank=rank,calibration_blocks=len(scores),alpha=float(alpha),
                finite=bool(np.isfinite(radius)),coverage_assumption='exchangeability of calibration and target date blocks')


def normalized_profile_score(measured, center, *, scale_floor_w: float=1.) -> dict:
    y,c=np.asarray(measured,float),np.asarray(center,float)
    if y.ndim!=1 or y.shape!=c.shape or len(y)==0 or not np.isfinite(y).all() or not np.isfinite(c).all() or np.any(y<0) or np.any(c<0) or not np.isfinite(scale_floor_w) or scale_floor_w<=0:
        raise ValueError('Aligned nonnegative finite complete profiles required')
    scale=max(float(c.max()),scale_floor_w)
    err=y-c
    return dict(scale_w=scale,two_sided_score=float(np.max(abs(err))/scale),
                upper_score=float(max(0.,float(err.max()))/scale),
                lower_score=float(max(0.,float((-err).max()))/scale))


def profile_envelope(center,radius,scale_w):
    c=np.asarray(center,float)
    if c.ndim!=1 or not np.isfinite(c).all() or np.any(c<0) or radius<0 or np.isnan(radius) or not np.isfinite(scale_w) or scale_w<=0:
        raise ValueError('Finite center/scale and a nonnegative radius required')
    return np.maximum(0.,c-radius*scale_w),c+radius*scale_w
