"""Exact one-hot/resource bounds and convex-hull cuts for capped credit losses."""
from __future__ import annotations
import numpy as np
from scipy import sparse


def onehot_row_bounds(row,owners,n_jobs,requested_gpus=None,capacity=None):
    """Bounds a nonnegative task-profile row without dropping any feasible task.

    The upper resource bound is the exact fractional-knapsack relaxation. Its
    density ordering solves that LP, and does not choose a workload schedule.
    """
    r=sparse.csr_matrix(row);owner=np.asarray(owners,int)
    if r.shape!=(1,len(owner)) or np.any(r.data<0) or not np.isfinite(r.data).all():raise ValueError('Nonnegative task row required')
    counts=np.bincount(owner,minlength=n_jobs);present=np.bincount(owner[r.indices],minlength=n_jobs)
    maxima=np.zeros(n_jobs);minima=np.full(n_jobs,np.inf)
    np.maximum.at(maxima,owner[r.indices],r.data);np.minimum.at(minima,owner[r.indices],r.data)
    minima[(present<counts)|~np.isfinite(minima)]=0.
    low=float(minima.sum());high=float(maxima.sum())
    if requested_gpus is not None and capacity is not None:
        weights=np.asarray(requested_gpus,float)
        if weights.shape!=(n_jobs,) or np.any(weights<=0) or not np.isfinite(weights).all() or not np.isfinite(capacity) or capacity<0:raise ValueError('Positive task resources and finite capacity required')
        order=np.argsort(-maxima/weights,kind='stable');remaining=float(capacity);upper=0.
        for j in order:
            fraction=min(1.,max(0.,remaining)/weights[j]);upper+=maxima[j]*fraction;remaining-=weights[j]*fraction
            if remaining<=0:break
        high=min(high,upper)
    reserve=1e-10*(1+abs(high)+abs(low))
    return max(0.,low-reserve),max(high+reserve,low)


def clipped_loss_hulls(estimate,cap,lower,upper):
    """Supporting lines of the exact 1D lower/upper convex hull on [lower,upper]."""
    a,c,lo,hi=map(float,(estimate,cap,lower,upper))
    if not np.isfinite([a,c,lo,hi]).all() or c<0 or lo>hi:raise ValueError('Finite ordered loss domain required')
    if hi-lo<1e-12:return [],[]
    xs=sorted(set([lo,hi]+[x for x in [a-c,a] if lo<x<hi]));points=[(x,min(c,max(0.,a-x))) for x in xs]
    def hull(lower_hull):
        stack=[]
        for p in points:
            while len(stack)>=2:
                q,r=stack[-2:];cross=(r[0]-q[0])*(p[1]-r[1])-(r[1]-q[1])*(p[0]-r[0])
                if (cross<=1e-14 if lower_hull else cross>=-1e-14):stack.pop()
                else:break
            stack.append(p)
        return [((v[1]-u[1])/(v[0]-u[0]),u[1]-(v[1]-u[1])/(v[0]-u[0])*u[0]) for u,v in zip(stack[:-1],stack[1:])]
    return hull(True),hull(False)
