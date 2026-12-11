"""Posterior Bayes action for expected energy overlap with joint-tail constraints."""
from __future__ import annotations
import time,warnings
import numpy as np
from scipy import sparse
from scipy.optimize import linprog


def posterior_overlap_action(credit_scenarios,mean_budget_mwh,tail_budget_mwh,*,slot_hours=.25,tail_level=.9,max_iterations=40):
    y=np.asarray(credit_scenarios,float)
    if y.ndim!=2 or not len(y) or not np.isfinite(y).all() or np.any(y<0):raise ValueError('Nonnegative scenario-by-cell credits required')
    if min(mean_budget_mwh,tail_budget_mwh)<0 or slot_hours<=0 or not 0<=tail_level<1:raise ValueError('Invalid risk parameters')
    ns,nc=y.shape;scale=max(float(y.mean()),1e-9);t=y/scale;ne=ns*nc;ov=nc;ex=ov+ne;nu=ex+ne;u=nu+1;nv=u+ns
    repeat=sparse.vstack([sparse.eye(nc)]*ns,format='csr')
    rows=[sparse.hstack([-repeat,sparse.eye(ne),sparse.csr_matrix((ne,ne+1+ns))]),sparse.hstack([repeat,sparse.csr_matrix((ne,ne)),-sparse.eye(ne),sparse.csr_matrix((ne,1+ns))])]
    rhs=[np.zeros(ne),t.ravel()]
    mean=sparse.lil_matrix((1,nv));mean[0,ex:nu]=scale*slot_hours/ns;rows.append(mean);rhs.append([mean_budget_mwh])
    L=sparse.kron(sparse.eye(ns),np.ones((1,nc)),format='csr')
    tail=sparse.hstack([sparse.csr_matrix((ns,nc+ne)),L*scale*slot_hours,-np.ones((ns,1)),-sparse.eye(ns)])
    rows.append(tail);rhs.append(np.zeros(ns));tk=max(1,int(np.ceil((1-tail_level)*ns-1e-12)))
    risk=sparse.lil_matrix((1,nv));risk[0,nu]=1.;risk[0,u:]=1/tk;rows.append(risk);rhs.append([tail_budget_mwh])
    A=sparse.vstack(rows,format='csc');b=np.concatenate(rhs)
    bounds=np.c_[np.zeros(nv),np.r_[t.max(axis=0),t.ravel(),np.full(ne+1+ns,np.inf)]]
    ratio=0.;history=[];start=time.perf_counter()
    for iteration in range(max_iterations):
        c=np.zeros(nv);c[:nc]=ratio/nc;c[ov:ex]=-2/ne
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options detected')
            result=linprog(c,A_ub=A,b_ub=b,bounds=bounds,method='highs',options={'threads':1,'dual_feasibility_tolerance':1e-9,'primal_feasibility_tolerance':1e-9})
        if not result.success:raise RuntimeError('Posterior overlap LP: '+result.message)
        q=result.x[:nc];num=2*np.minimum(q[None],t).sum()/ns;den=q.sum()+t.sum()/ns;new=0. if den<=1e-12 else float(num/den)
        history.append(dict(iteration=iteration+1,ratio=new,residual=float(num-ratio*den)))
        if abs(new-ratio)<1e-9:break
        ratio=new
    else:raise RuntimeError('Posterior fractional action did not converge')
    power=q*scale;loss=np.maximum(power[None]-y,0).sum(axis=1)*slot_hours
    violation=max(0.,float(loss.mean()-mean_budget_mwh),float(np.sort(loss)[-tk:].mean()-tail_budget_mwh))
    if violation>1e-8:raise ArithmeticError('Posterior risk verification failed')
    return power,dict(posterior_f1=new,mean_excess_mwh=float(loss.mean()),tail_excess_mwh=float(np.sort(loss)[-tk:].mean()),maximum_violation_mwh=violation,iterations=len(history),history=history,elapsed_seconds=time.perf_counter()-start,guarantee='Optimal Bayes action under the declared finite posterior; calibration and physical coverage are separate obligations')
