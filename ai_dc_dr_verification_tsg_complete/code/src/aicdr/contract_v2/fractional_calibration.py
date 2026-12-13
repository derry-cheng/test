"""Exact linear-fractional credit calibration with chronological risk budgets."""
from __future__ import annotations
import time
import numpy as np
import cvxpy as cp
from .functional_calibration import temporal_design


def fit_overlap_cone(pending,truth_credit,mean_budget,tail_budget,*,knots=1,mass=1.,slot_hours=.25,tail_level=.9,scale=1.):
    started=time.perf_counter();X=temporal_design(pending,knots)/scale
    y=np.asarray(truth_credit,float).reshape(X.shape[:2])/scale
    nd,nc,nv=X.shape;nj=np.asarray(pending).shape[-1]
    if mass<=0 or scale<=0 or not np.isfinite(y).all() or np.any(y<0):raise ValueError('Finite nonnegative credit and positive scaling required')
    if y.sum()<=1e-15:return dict(weights=[0.]*nv,knots=knots,mass=mass,maximum_violation_mwh=0.,elapsed_seconds=time.perf_counter()-started,status='zero_history')
    # Charnes-Cooper variables; denominator is strictly positive on this data.
    tau=cp.Variable(nonneg=True);W=cp.Variable(nv,nonneg=True)
    q=cp.reshape(X.reshape(-1,nv)@W,(nd,nc),order='C');overlap=cp.Variable((nd,nc),nonneg=True)
    excess=cp.Variable((nd,nc),nonneg=True);eta=cp.Variable();hinge=cp.Variable(nd,nonneg=True)
    k=max(1,int(np.ceil((1-tail_level)*nd-1e-12)))
    losses=slot_hours*cp.sum(excess,axis=1)
    cons=[cp.sum(q)+float(y.sum())*tau==1,overlap<=q,overlap<=y*tau,excess>=q-y*tau,
          cp.sum(losses)/nd<=mean_budget/scale*tau,hinge>=losses-eta,eta+cp.sum(hinge)/k<=tail_budget/scale*tau,
          cp.sum(cp.reshape(W,(nj,knots),order='C'),axis=0)<=mass*tau]
    prob=cp.Problem(cp.Maximize(2*cp.sum(overlap)),cons)
    prob.solve(solver='CLARABEL',max_threads=1,tol_gap_abs=1e-9,tol_gap_rel=1e-9,tol_feas=1e-10,max_iter=300)
    if W.value is None or tau.value is None or tau.value<=0 or prob.status not in ['optimal','optimal_inaccurate']:raise RuntimeError('Fractional calibration '+str(prob.status))
    w=np.maximum(np.asarray(W.value)/float(tau.value),0.);qhat=np.einsum('dcp,p->dc',X,w)*scale;truth=y*scale
    losses=np.maximum(qhat-truth,0).sum(axis=1)*slot_hours
    violation=max(0.,float(losses.mean()-mean_budget),float(np.sort(losses)[-k:].mean()-tail_budget))
    if violation>1e-8:raise ArithmeticError('Fractional risk budget residual')
    return dict(weights=w.tolist(),knots=knots,mass=mass,status=prob.status,calibration_f1=float(2*np.minimum(qhat,truth).sum()/(qhat.sum()+truth.sum())),maximum_violation_mwh=violation,elapsed_seconds=time.perf_counter()-started)
