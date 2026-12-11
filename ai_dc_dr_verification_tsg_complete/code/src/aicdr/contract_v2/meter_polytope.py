"""Exact meter-conditioned support certificates for shared task-age power.

All observations enter at settlement. A commitment-time planner may use only
pre-outcome scenarios. Bounds use nonnegative LP duals plus a finite-box
stationarity correction, so a solver status alone never certifies credit.
"""
from __future__ import annotations
from dataclasses import dataclass
import warnings,time
import numpy as np
from scipy import sparse
from scipy.optimize import linprog

@dataclass
class SupportCertificate:
    lower: float
    primal: float
    dual: np.ndarray
    witness: np.ndarray
    primal_violation: float
    rounding_reserve: float
    seconds: float

class MeterPolytope:
    def __init__(self,lower,upper,matrix=None,row_lower=None,row_upper=None):
        self.lower=np.asarray(lower,float);self.upper=np.asarray(upper,float)
        if self.lower.ndim!=1 or self.upper.shape!=self.lower.shape or not np.isfinite(self.lower).all() or not np.isfinite(self.upper).all() or np.any(self.lower>self.upper):
            raise ValueError('Finite ordered task-age power bounds required')
        n=len(self.lower)
        a=sparse.csr_matrix((0,n)) if matrix is None else sparse.csr_matrix(matrix)
        lo=np.empty(0) if row_lower is None else np.asarray(row_lower,float)
        hi=np.empty(0) if row_upper is None else np.asarray(row_upper,float)
        if a.shape[1]!=n or a.shape[0]!=len(lo) or lo.shape!=hi.shape or np.isnan(lo).any() or np.isnan(hi).any() or np.any(lo>hi) or not np.isfinite(a.data).all():
            raise ValueError('Aligned finite-coefficient measurement rows required')
        ih=np.isfinite(hi);il=np.isfinite(lo)
        self.G=sparse.vstack([a[ih],-a[il]],format='csr');self.h=np.r_[hi[ih],-lo[il]]
        self.calls=0;self.seconds=0.;self.cache={}

    def minimum(self,coefficients) -> SupportCertificate:
        c=np.asarray(coefficients,float).ravel()
        if c.shape!=self.lower.shape or not np.isfinite(c).all():raise ValueError('Aligned finite support vector required')
        key=c.tobytes()
        if key in self.cache:return self.cache[key]
        started=time.perf_counter()
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options detected')
            fit=linprog(c,A_ub=self.G if len(self.h) else None,b_ub=self.h if len(self.h) else None,
                        bounds=np.c_[self.lower,self.upper],method='highs',
                        options={'threads':1,'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
        if not fit.success:raise RuntimeError('Measurement polytope lacks a solved feasible support: '+fit.message)
        x=np.asarray(fit.x);lam=np.maximum(-np.asarray(fit.ineqlin.marginals),0.) if len(self.h) else np.empty(0)
        station=c+self.G.T@lam
        correction=np.minimum(station*self.lower,station*self.upper).sum(dtype=np.longdouble)
        reserve=1e-10*(1+float(abs(lam*self.h).sum())+float(abs(station*np.maximum(abs(self.lower),abs(self.upper))).sum()))
        dual=float(-np.dot(lam.astype(np.longdouble),self.h.astype(np.longdouble))+correction)-reserve
        primal=float(c@x)
        violation=max(float(np.maximum(self.G@x-self.h,0).max(initial=0.)),float(np.maximum(self.lower-x,0).max(initial=0.)),float(np.maximum(x-self.upper,0).max(initial=0.)))
        if dual>primal+1e-6:raise ArithmeticError('Support dual exceeds its feasible primal')
        if violation>2e-6:raise ArithmeticError('Support witness has a measurement residual')
        elapsed=time.perf_counter()-started;self.calls+=1;self.seconds+=elapsed
        result=SupportCertificate(dual,primal,lam,x,violation,reserve,elapsed);self.cache[key]=result
        return result

    def verify(self,coefficients,dual):
        c=np.asarray(coefficients,float).ravel();lam=np.asarray(dual,float)
        if c.shape!=self.lower.shape or lam.shape!=self.h.shape or not np.isfinite(c).all() or not np.isfinite(lam).all() or np.any(lam<0):raise ValueError('Aligned nonnegative dual multipliers required')
        station=c+self.G.T@lam
        reserve=1e-10*(1+float(abs(lam*self.h).sum())+float(abs(station*np.maximum(abs(self.lower),abs(self.upper))).sum()))
        return float(-np.dot(lam.astype(np.longdouble),self.h.astype(np.longdouble))+np.minimum(station*self.lower,station*self.upper).sum(dtype=np.longdouble))-reserve


def task_age_maps(lengths,reference_sites,response_sites,reference_starts,response_starts,n_sites,n_slots):
    lengths=np.asarray(lengths,int);rsite=np.asarray(reference_sites,int);zsite=np.asarray(response_sites,int);rs=np.asarray(reference_starts,int);zs=np.asarray(response_starts,int)
    if any(a.shape!=lengths.shape for a in [rsite,zsite,rs,zs]) or np.any(lengths<1) or np.any(rs<0) or np.any(zs<0) or np.any(rs+lengths>n_slots) or np.any(zs+lengths>n_slots) or min(rsite.min(),zsite.min())<0 or max(rsite.max(),zsite.max())>=n_sites:raise ValueError('Complete in-domain task-age mappings required')
    rows0=[];rowsz=[];cols=[];at=0
    for n,d0,dz,t0,tz in zip(lengths,rsite,zsite,rs,zs):
        age=np.arange(n);cols.extend(at+age);rows0.extend(d0*n_slots+t0+age);rowsz.extend(dz*n_slots+tz+age);at+=n
    A0=sparse.csr_matrix((np.ones(at),(rows0,cols)),shape=(n_sites*n_slots,at));Az=sparse.csr_matrix((np.ones(at),(rowsz,cols)),shape=A0.shape)
    return A0,Az


def block_meter_matrix(n_sites,n_slots,width):
    if min(n_sites,n_slots,width)<1:raise ValueError('Positive meter dimensions required')
    rows=[];cols=[];vals=[];row=0
    for d in range(n_sites):
        for t in range(0,n_slots,width):
            slots=np.arange(t,min(t+width,n_slots));rows.extend([row]*len(slots));cols.extend(d*n_slots+slots);vals.extend([1/len(slots)]*len(slots));row+=1
    return sparse.csr_matrix((vals,(rows,cols)),shape=(row,n_sites*n_slots))
