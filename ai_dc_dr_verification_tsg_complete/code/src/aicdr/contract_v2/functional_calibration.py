"""Convex functional credit calibration with complete-date risk epigraphs.

The temporal model learns a continuous piecewise-linear coefficient function.
Nonnegative coefficients preserve zero credit when every task predictor is zero.
The old simplex is contained in both models, so its optimum remains feasible.
Regularization and model choice are fixed using completed pre-evaluation dates.
"""
from __future__ import annotations
import time
import numpy as np
import cvxpy as cp


def temporal_design(pending: np.ndarray, knots: int) -> np.ndarray:
    """Return date-by-cell-by-parameter predictors; input is date/site/time/law."""
    a=np.asarray(pending,float)
    if a.ndim!=4 or not np.isfinite(a).all() or np.any(a < -1e-10):
        raise ValueError("Finite nonnegative date/site/slot/law predictors required")
    if knots not in (1,3):
        raise ValueError("The protocol permits a shared coefficient or three knots")
    nd,nr,nt,nj=a.shape
    if knots==1:return a.reshape(nd,nr*nt,nj)
    grid=np.linspace(0.,nt-1,knots)
    basis=np.array([np.interp(np.arange(nt),grid,np.eye(knots)[k]) for k in range(knots)]).T
    return (a[...,None]*basis[None,None,:,None,:]).reshape(nd,nr*nt,nj*knots)


def fit_functional_credit(pending,truth_credit,mean_budget,tail_budget,*,knots=1,
                          ridge=0.01,slot_hours=.25,tail_level=.9,scale=1.):
    began=time.perf_counter();X=temporal_design(pending,knots)/scale
    y=np.asarray(truth_credit,float).reshape(X.shape[:2])/scale
    if np.any(y < -1e-10) or not np.isfinite(y).all():raise ValueError("Nonnegative credit truth required")
    nd,nc,nv=X.shape;nj=np.asarray(pending).shape[-1]
    if nd<2 or min(mean_budget,tail_budget)<0 or ridge<0 or scale<=0:raise ValueError("Invalid calibration parameters")
    W=cp.Variable(nv,nonneg=True);q=cp.reshape(X.reshape(-1,nv)@W,(nd,nc),order='C')
    excess=cp.Variable((nd,nc),nonneg=True);eta=cp.Variable();hinge=cp.Variable(nd,nonneg=True)
    loss=scale*slot_hours*cp.sum(excess,axis=1)
    k=max(1,int(np.ceil((1-tail_level)*nd-1e-12)))
    cons=[excess>=q-y,cp.sum(loss)/nd<=mean_budget,hinge>=loss-eta,eta+cp.sum(hinge)/k<=tail_budget]
    # The norm regularizes an identifiable prediction surface, not its arbitrary
    # scale in watts. A zero-ridge fit is included in predeclared validation.
    shape=cp.reshape(W,(nj,knots),order='C')
    pen=cp.sum_squares(W)/nv
    if knots>1:pen+=cp.sum_squares(shape[:,1:]-shape[:,:-1])/(nj*(knots-1))
    problem=cp.Problem(cp.Minimize(cp.sum_squares(q-y)/(nd*nc)+ridge*pen),cons)
    problem.solve(solver='CLARABEL',max_threads=1,tol_gap_abs=1e-9,tol_gap_rel=1e-9,tol_feas=1e-9,max_iter=300)
    if problem.status not in ('optimal','optimal_inaccurate') or W.value is None:
        raise RuntimeError('Functional calibration '+str(problem.status))
    w=np.maximum(np.asarray(W.value),0.);pred=np.einsum('dcp,p->dc',X,w)*scale
    true=np.maximum(np.asarray(truth_credit).reshape(nd,nc),0)
    f=np.maximum(pred-true,0).sum(axis=1)*slot_hours
    residual=max(0.,float(f.mean()-mean_budget),float(np.sort(f)[-k:].mean()-tail_budget))
    if residual>1e-8:raise ArithmeticError('Functional calibration risk residual exceeds tolerance')
    return dict(weights=w.tolist(),knots=knots,ridge=ridge,objective=float(problem.value),status=problem.status,
                mean_excess_mwh=float(f.mean()),tail_excess_mwh=float(np.sort(f)[-k:].mean()),
                maximum_violation_mwh=residual,elapsed_seconds=time.perf_counter()-began)


def predict_functional(pending,fit):
    X=temporal_design(pending,int(fit['knots']))
    return np.einsum('dcp,p->dc',X,np.asarray(fit['weights'])).reshape(np.asarray(pending).shape[:3])
