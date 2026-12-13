"""Pre-outcome minimum-cost metering by exact ambiguity-separation cuts.

A channel is a group of linear observations with known absolute error limits.
The design uses only geometry, equipment bounds, costs and a contract tolerance;
no measured outcome is supplied. Each omitted-channel cut is necessary for every
feasible design. Termination on the finite channel domain proves global optimality.
"""
from __future__ import annotations
from dataclasses import dataclass
import time
import warnings
import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp, linprog

@dataclass
class MeterDesign:
    selected: np.ndarray
    cost: float
    widths: np.ndarray
    cuts: list[list[int]]
    iterations: int
    optimal: bool
    seconds: float
    maximum_dual_gap: float
    proof: dict


def design_meters(lower, upper, base_matrix, base_error, channels, channel_errors,
                  responses, tolerances, costs=None, *, time_limit=60.) -> MeterDesign:
    lo=np.asarray(lower,float);hi=np.asarray(upper,float)
    H=sparse.csr_matrix(base_matrix);eps=np.asarray(base_error,float)
    C=np.atleast_2d(np.asarray(responses,float));tol=np.atleast_1d(np.asarray(tolerances,float))
    A=[sparse.csr_matrix(a) for a in channels];ee=[np.asarray(e,float).ravel() for e in channel_errors]
    n=len(lo);m=len(A);cost=np.ones(m) if costs is None else np.asarray(costs,float)
    if not m or lo.shape!=hi.shape or np.any(lo>hi) or C.shape[1]!=n or H.shape!=(len(eps),n) or tol.shape!=(len(C),):
        raise ValueError('Incompatible finite meter-design geometry')
    if any(a.shape!=(len(e),n) for a,e in zip(A,ee)) or cost.shape!=(m,) or np.any(cost<=0) or np.any(tol<0):
        raise ValueError('Positive channel costs and aligned error bands required')
    if not all(np.isfinite(x).all() for x in [lo,hi,C,tol,cost,eps,*ee]) or min([eps.min(initial=0),*[e.min(initial=0) for e in ee]])<0:
        raise ValueError('Finite nonnegative errors required')
    began=time.perf_counter();cuts=[];maxgap=0.;iteration=0;witness_log=[]
    # The difference of two bounded task vectors lies in this symmetric box.
    radius=hi-lo
    while True:
        iteration+=1;remaining=time_limit-(time.perf_counter()-began)
        if remaining<=0:raise TimeoutError('Meter design has not obtained a proof within its budget')
        constraints=() if not cuts else LinearConstraint(sparse.csr_matrix(([1. for row in cuts for _ in row],([k for k,row in enumerate(cuts) for _ in row],[j for row in cuts for j in row])),shape=(len(cuts),m)),np.ones(len(cuts)),np.full(len(cuts),np.inf))
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options detected')
            master=milp(cost,integrality=np.ones(m),bounds=Bounds(np.zeros(m),np.ones(m)),constraints=constraints,options={'time_limit':remaining,'mip_rel_gap':0.,'threads':1})
        if master.status!=0 or master.x is None:raise RuntimeError('Meter-cover master has no proven optimum')
        selected=np.flatnonzero(master.x>.5)
        mats=[H]+[A[j] for j in selected];errors=[eps]+[ee[j] for j in selected]
        B=sparse.vstack(mats,format='csr');b=2*np.concatenate(errors)
        G=sparse.vstack([B,-B],format='csr');h=np.r_[b,b]
        widths=[];newcuts=[];support_duals=[]
        for c,limit in zip(C,tol):
            with warnings.catch_warnings():
                warnings.filterwarnings('ignore',message='Unrecognized options detected')
                sol=linprog(-c,A_ub=G,b_ub=h,bounds=np.c_[-radius,radius],method='highs',options={'threads':1,'dual_feasibility_tolerance':1e-9,'primal_feasibility_tolerance':1e-9})
            if not sol.success:raise RuntimeError('Ambiguity support failed')
            lam=np.maximum(-np.asarray(sol.ineqlin.marginals),0.)
            r=-c+G.T@lam
            reserve=2e-10*(1+np.abs(lam*h).sum()+np.abs(r*radius).sum())
            upper=float(lam@h+np.abs(r)@radius+reserve)
            support_duals.append(lam.copy())
            primal=float(c@sol.x);maxgap=max(maxgap,upper-primal);widths.append(upper)
            if upper>limit+1e-7:
                if primal<=limit+1e-7:raise ArithmeticError('Ambiguity decision is inside numerical proof tolerance')
                offenders=[j for j in range(m) if j not in selected and np.any(np.abs(A[j]@sol.x)>2*ee[j]+1e-8)]
                if not offenders:raise ValueError('The full channel family cannot meet the requested ambiguity tolerance')
                if offenders not in cuts and offenders not in newcuts:
                    newcuts.append(offenders);witness_log.append(dict(difference=sol.x.copy(),selected=selected.copy(),objective=c.copy(),tolerance=limit,offenders=offenders))
        if not newcuts:
            proof=dict(lower=lo,upper=hi,G_data=G.data,G_indices=G.indices,G_indptr=G.indptr,G_shape=G.shape,h=h,responses=C,duals=np.asarray(support_duals),widths=np.asarray(widths),tolerances=tol,witnesses=witness_log)
            return MeterDesign(selected,float(cost[selected].sum()),np.asarray(widths),cuts,iteration,True,time.perf_counter()-began,maxgap,proof)
        cuts.extend(newcuts)
