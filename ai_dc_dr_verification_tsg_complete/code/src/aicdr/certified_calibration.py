"""Convex credit calibration with explicit primal/dual residuals.

All constraints use the original upper-ceil tail convention.  The coherent
posterior basis averages complete queue scenarios rather than combining
coordinatewise quantiles into potentially incoherent trajectories.
"""
from __future__ import annotations
from typing import Any
import math
import time
import numpy as np
from scipy import sparse
import clarabel


def coherent_rank_basis(scenarios: np.ndarray, groups: int = 4) -> np.ndarray:
    """Return (day, ..., groups) averages of ranked *whole* trajectories."""
    x = np.asarray(scenarios, dtype=float)
    if x.ndim < 3 or not np.isfinite(x).all() or np.any(x < 0):
        raise ValueError('Expected finite nonnegative day/scenario/trajectory data')
    if groups < 1 or x.shape[1] % groups:
        raise ValueError('Scenario count must be divisible by the group count')
    energies = x.reshape(x.shape[0], x.shape[1], -1).sum(axis=-1)
    order = np.argsort(energies, axis=1, kind='stable')
    selected = np.take_along_axis(x, order[(...,)+(None,)*(x.ndim-2)], axis=1)
    parts = [a.mean(axis=1) for a in np.split(selected, groups, axis=1)]
    result = np.stack(parts, axis=-1)
    if not np.allclose(result.mean(axis=-1), x.mean(axis=1), rtol=1e-12, atol=1e-15):
        raise ArithmeticError('Rank averaging failed to preserve the posterior mean')
    return result


def _inputs(candidates, truth, meter, level, dt):
    c, y, m = map(lambda z: np.asarray(z, float), (candidates, truth, meter))
    if c.ndim < 3 or c.shape[:-1] != y.shape or y.shape != m.shape:
        raise ValueError('Candidate, truth and meter shapes do not agree')
    if not all(np.isfinite(a).all() for a in (c,y,m)) or not 0 <= level < 1 or dt <= 0:
        raise ValueError('Nonfinite inputs or invalid tail/interval parameter')
    d, k = len(c), c.shape[-1]
    cells = int(np.prod(y.shape[1:]))
    scale = max(float(np.mean(np.abs(y))), 1e-9)
    tail = max(1, int(math.ceil((1-level)*d)))
    return c,y,m,d,k,cells,scale,tail


def fit_certified_weights(candidates, truth, meter, total_budget=None, tail_budget=None,
                          level=.9, dt=.25) -> dict[str,Any]:
    """Solve the original calibration QP, retaining independently checkable KKT data.

    Residuals are measured on scaled canonical data; credit-risk violations are
    also recomputed in physical MWh.  A tiny residual is a numerical certificate,
    not a rational-arithmetic proof of exact equality.
    """
    started=time.perf_counter()
    c,y,m,d,k,n,scale,tail=_inputs(candidates,truth,meter,level,dt)
    for budget in (total_budget,tail_budget):
        if budget is not None and (not np.isfinite(budget) or budget<0):
            raise ValueError('Risk budgets must be finite and nonnegative')
    a=c.reshape(-1,k)/scale; target=y.ravel()/scale
    threshold=np.maximum(y,m).ravel()/scale
    risk_scale=scale*dt*n
    constrained=total_budget is not None or tail_budget is not None
    ne=d*n if constrained else 0
    nu=k+ne; u0=nu+1
    nv=k+ne+(1+d if tail_budget is not None else 0)
    H=2*(a.T@a)/len(target); q=np.r_[-2*a.T@target/len(target),np.zeros(nv-k)]
    P=sparse.block_diag((sparse.csc_matrix(H),sparse.csc_matrix((nv-k,nv-k))),format='csc')
    matrices=[sparse.csc_matrix((np.ones(k),(np.zeros(k),np.arange(k))),shape=(1,nv))]
    rhs=[np.ones(1)]; cones=[clarabel.ZeroConeT(1)]
    def add(mat,b):
        matrices.append(sparse.csc_matrix(mat));rhs.append(np.asarray(b,float));cones.append(clarabel.NonnegativeConeT(len(b)))
    add(sparse.hstack((-sparse.eye(k),sparse.csc_matrix((k,nv-k)))),np.zeros(k))
    if constrained:
        add(sparse.hstack((sparse.csc_matrix((ne,k)),-sparse.eye(ne),sparse.csc_matrix((ne,nv-k-ne)))),np.zeros(ne))
        add(sparse.hstack((sparse.csc_matrix(a),-sparse.eye(ne),sparse.csc_matrix((ne,nv-k-ne)))),threshold)
        L=sparse.kron(sparse.eye(d),np.ones((1,n))/n,format='csc')
        if total_budget is not None:
            add(sparse.hstack((sparse.csc_matrix((1,k)),sparse.csc_matrix(np.ones((1,ne))/ne),sparse.csc_matrix((1,nv-k-ne)))),[total_budget/risk_scale])
        if tail_budget is not None:
            add(sparse.hstack((sparse.csc_matrix((d,k)),L,-np.ones((d,1)),-sparse.eye(d))),np.zeros(d))
            add(sparse.hstack((sparse.csc_matrix((d,u0)),-sparse.eye(d))),np.zeros(d))
            add(sparse.hstack((sparse.csc_matrix((1,nu)),np.ones((1,1)),np.ones((1,d))/tail)),[tail_budget/risk_scale])
    A=sparse.vstack(matrices,format='csc');b=np.concatenate(rhs)
    settings=clarabel.DefaultSettings();settings.verbose=False;settings.max_iter=300
    settings.tol_gap_abs=1e-10;settings.tol_gap_rel=1e-10;settings.tol_feas=1e-10
    solver=clarabel.DefaultSolver(sparse.triu(P,format='csc'),q,A,b,cones,settings)
    result=solver.solve()
    if str(result.status) not in ('Solved','AlmostSolved'):
        raise RuntimeError('Calibration QP: '+str(result.status))
    x=np.asarray(result.x);z=np.asarray(result.z);s=np.asarray(result.s)
    w=x[:k]; estimate=np.tensordot(c,w,axes=([-1],[0]))
    losses=np.maximum(estimate-np.maximum(y,m),0).reshape(d,-1).sum(axis=1)*dt
    tailrisk=float(np.sort(losses)[-tail:].mean());mean=float(losses.mean())
    violation=max(0.,mean-total_budget if total_budget is not None else 0.,tailrisk-tail_budget if tail_budget is not None else 0.)
    primal=float(.5*x@P@x+q@x+np.mean(target**2))
    dual=float(-.5*x@P@x-b@z+np.mean(target**2))
    cert={'primal_residual_inf':float(np.max(np.abs(A@x+s-b))),
          'dual_residual_inf':float(np.max(np.abs(P@x+q+A.T@z))),
          'dual_cone_violation':float(max(0.,-z[1:].min())),
          'primal_cone_violation':float(max(abs(s[0]),-s[1:].min(),0.)),
          'complementarity_abs':float(abs(s@z)),
          'primal_objective':primal,'dual_objective':dual,'primal_dual_gap':primal-dual,
          'simplex_residual':float(abs(w.sum()-1)), 'minimum_weight':float(w.min())}
    if violation>1e-8 or max(cert['primal_residual_inf'],cert['dual_residual_inf'])>1e-7 or w.min()<-1e-8:
        raise RuntimeError('Independent calibration certificate failed: '+str(cert))
    return dict(weights=w.tolist(),objective=float(np.mean(((estimate-y)/scale)**2)),
        calibration_mse_mw2=float(np.mean((estimate-y)**2)),calibration_mean_false_mwh=mean,
        calibration_tail_false_mwh=tailrisk,total_budget=total_budget,tail_budget=tail_budget,
        tail_count=tail,effective_tail_fraction=tail/d,solver_success=True,solver_status=str(result.status),
        iterations=int(result.iterations),maximum_violation_mwh=violation,certificate=cert,
        elapsed_seconds=time.perf_counter()-started,
        guarantee='Finite calibration population; no population or out-of-sample risk guarantee')


def fit_overlap_with_mse(candidates,truth,meter,total_budget,tail_budget,mse_cap,
                         level=.9,dt=.25,max_iterations=40) -> dict[str,Any]:
    """Globally solve nonnegative common-meter overlap via fractional SOCP.

    This function requires every candidate and truth to be above the common
    meter. Gate forecasts with positive-part disjunctions are rejected.
    """
    import cvxpy as cp
    started=time.perf_counter()
    c,y,m,d,k,n,scale,tail=_inputs(candidates,truth,meter,level,dt)
    if np.min(c-m[...,None]) < -1e-10 or np.min(y-m)<-1e-10:
        raise ValueError('The common-meter nonnegative-credit domain is required')
    # Scale by response rather than total load for stable energy-overlap solves.
    scale=max(float(np.mean(y-m)),1e-9)
    a=(c-m[...,None]).reshape(-1,k)/scale; target=(y-m).ravel()/scale
    w=cp.Variable(k);overlap=cp.Variable(len(target));excess=cp.Variable(len(target))
    nu=cp.Variable();u=cp.Variable(d)
    pred=a@w; daily=cp.reshape(excess,(d,n),order='C')@np.ones(n)*dt*scale
    constraints=[w>=0,cp.sum(w)==1,overlap>=0,overlap<=pred,overlap<=target,
      excess>=0,excess>=pred-target,cp.sum(daily)/d<=total_budget,
      u>=0,u>=daily-nu,nu+cp.sum(u)/tail<=tail_budget,
      cp.sum_squares(pred-target)/len(target)<=mse_cap/scale**2]
    ratio=cp.Parameter(nonneg=True,value=0.)
    num=2*cp.sum(overlap)/len(target)
    den=(cp.sum(pred)+float(target.sum()))/len(target)
    problem=cp.Problem(cp.Maximize(num-ratio*den),constraints)
    history=[]; old=0.
    for iteration in range(max_iterations):
        ratio.value=old
        problem.solve(solver='CLARABEL',tol_gap_abs=1e-10,tol_gap_rel=1e-10,tol_feas=1e-10,max_iter=300)
        if problem.status not in ('optimal','optimal_inaccurate') or w.value is None:
            raise RuntimeError('Fractional calibration '+str(problem.status))
        new=float(num.value/den.value)
        history.append({'iteration':iteration+1,'parameter':old,'ratio':new,'residual':float(num.value-old*den.value),'status':problem.status})
        if abs(new-old)<1e-9:break
        old=new
    else:raise RuntimeError('Fractional calibration did not converge')
    weights=np.asarray(w.value);p=np.tensordot(c,weights,axes=([-1],[0]))
    losses=np.maximum(p-y,0).reshape(d,-1).sum(axis=1)*dt
    mse=float(np.mean((p-y)**2));mean=float(losses.mean());tr=float(np.sort(losses)[-tail:].mean())
    violation=max(0.,mean-total_budget,tr-tail_budget)
    constraint_violation=max(float(np.max(np.atleast_1d(z.violation()))) for z in constraints)
    if violation>1e-8 or mse>mse_cap+max(1e-14,mse_cap*1e-6):
        raise RuntimeError('Fractional calibration physical constraints failed')
    return dict(weights=weights.tolist(),objective=new,objective_kind='calibration_credit_F1',
      calibration_mse_mw2=mse,mse_cap_mw2=mse_cap,calibration_mean_false_mwh=mean,
      calibration_tail_false_mwh=tr,total_budget=total_budget,tail_budget=tail_budget,
      maximum_violation_mwh=violation,maximum_scaled_constraint_violation=constraint_violation,
      iterations=len(history),solver_success=True,solver_status=problem.status,
      fractional_history=history,elapsed_seconds=time.perf_counter()-started,
      guarantee='Convex inner problems and numerical fractional stationarity on calibration only')
