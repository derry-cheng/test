"""Exact absolute-error and fractional-overlap calibration with empirical risk rows."""
from __future__ import annotations
import math,time,warnings
import numpy as np
from scipy import sparse
from scipy.optimize import linprog


def fit_credit_objective(candidates, truth, meter, mean_budget_mwh, tail_budget_mwh,
                         *, objective='absolute', tail_level=.9, slot_hours=.25,
                         max_iterations=50):
    started=time.perf_counter()
    c,y,m=(np.asarray(x,float) for x in (candidates,truth,meter))
    if c.shape[:-1]!=y.shape or y.shape!=m.shape or c.ndim<3 or not len(c):
        raise ValueError('Aligned nonempty historical candidate/truth/meter arrays required')
    if not all(np.isfinite(x).all() for x in (c,y,m)) or np.min(c-m[...,None]) < -1e-10 or np.min(y-m)<-1e-10:
        raise ValueError('This LP requires the nonnegative common-meter credit domain')
    if objective not in ('absolute','fractional') or min(mean_budget_mwh,tail_budget_mwh)<0 or slot_hours<=0 or not 0<=tail_level<1:
        raise ValueError('Invalid objective or risk parameters')
    nd,nk=len(c),c.shape[-1]; nc=int(np.prod(y.shape[1:])); ne=nd*nc
    scale=max(float(np.mean(y-m)),1e-9)
    A=(c-m[...,None]).reshape(ne,nk)/scale; target=(y-m).ravel()/scale
    et=nk; ht=et+ne; nu=ht+ne; u=nu+1; nv=u+nd
    # e>=prediction-truth; h>=truth-prediction. All credit errors share the same weights.
    R1=sparse.hstack([sparse.csr_matrix(A),-sparse.eye(ne),sparse.csr_matrix((ne,ne+1+nd))])
    R2=sparse.hstack([-sparse.csr_matrix(A),sparse.csr_matrix((ne,ne)),-sparse.eye(ne),sparse.csr_matrix((ne,1+nd))])
    L=sparse.kron(sparse.eye(nd),np.ones((1,nc)),format='csr')
    mean=sparse.lil_matrix((1,nv));mean[0,et:ht]=slot_hours*scale/nd
    tail=sparse.hstack([sparse.csr_matrix((nd,nk)),L*slot_hours*scale,sparse.csr_matrix((nd,ne)),-np.ones((nd,1)),-sparse.eye(nd)])
    tk=max(1,int(math.ceil((1-tail_level)*nd-1e-12)))
    risk=sparse.lil_matrix((1,nv));risk[0,nu]=1.;risk[0,u:]=1/tk
    Aub=sparse.vstack([R1,R2,mean,tail,risk],format='csc')
    b=np.r_[target,-target,mean_budget_mwh,np.zeros(nd),tail_budget_mwh]
    eq=sparse.csr_matrix((np.ones(nk),(np.zeros(nk),np.arange(nk))),shape=(1,nv))
    history=[];ratio=0.;sol=None
    for iteration in range(max_iterations if objective=='fractional' else 1):
        obj=np.zeros(nv);obj[et:nu]=1/ne
        if objective=='fractional':obj[:nk]=-ratio*A.sum(axis=0)/ne
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options detected')
            sol=linprog(obj,A_ub=Aub,b_ub=b,A_eq=eq,b_eq=[1.],bounds=(0,None),method='highs',options={'threads':1,'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
        if not sol.success:raise RuntimeError('Credit calibration LP: '+sol.message)
        w=sol.x[:nk];p=A@w;den=float(p.sum()+target.sum());err=float(abs(p-target).sum())
        new=0. if den<=1e-12 else err/den
        history.append(dict(iteration=iteration+1,ratio=new,residual=(err-ratio*den)/ne))
        if objective=='absolute' or abs(new-ratio)<1e-9:break
        ratio=new
    else:raise RuntimeError('Fractional credit objective did not converge')
    prediction=np.tensordot(c,w,axes=([-1],[0]));loss=np.maximum(prediction-y,0).reshape(nd,-1).sum(axis=1)*slot_hours
    residual=max(float(np.maximum(Aub@sol.x-b,0).max(initial=0)),abs(float(w.sum()-1)))
    violation=max(0.,float(loss.mean()-mean_budget_mwh),float(np.sort(loss)[-tk:].mean()-tail_budget_mwh))
    if residual>2e-7 or violation>1e-8:raise ArithmeticError('Independent calibration LP check failed')
    return dict(weights=w.tolist(),objective_kind=objective,calibration_credit_f1=1-new,
                calibration_mse_mw2=float(np.mean((prediction-y)**2)),calibration_mean_false_mwh=float(loss.mean()),
                calibration_tail_false_mwh=float(np.sort(loss)[-tk:].mean()),maximum_violation_mwh=violation,
                primal_residual=residual,solver_success=True,iterations=len(history),fractional_history=history,
                elapsed_seconds=time.perf_counter()-started,guarantee='Exact LP/fractional optimum on the completed calibration cohort; population validity is evaluated separately')
