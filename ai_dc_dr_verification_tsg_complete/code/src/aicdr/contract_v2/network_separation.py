"""Exact phase-I separation of chronological preventive DC feasibility.

Every generated cut comes from nonnegative LP dual multipliers and an explicit
finite-generator-box residual correction. It remains valid even when numerical
stationarity is imperfect. Initial, internal and terminal ramp rows are retained.
"""
from __future__ import annotations
import time,warnings
import numpy as np
from scipy import sparse
from scipy.optimize import linprog

class TemporalFeasibilitySeparator:
    def __init__(self,oracle,slot_hours=.25):
        self.oracle=oracle;net=oracle.source;self.nt=nt=net.n_slots;self.nr=nr=net.n_sites
        ng=len(oracle.a);self.ng=ng;self.calls=0;self.seconds=0.;self.cache={}
        perm=sparse.csc_matrix((np.ones(nr*nt),([t*nr+d for d in range(nr) for t in range(nt)],np.arange(nr*nt))),shape=(nr*nt,nr*nt))
        sites=np.zeros((len(oracle.system.bus),nr));sites[net.site_buses,np.arange(nr)]=1.
        Gbal=sparse.kron(sparse.eye(nt),np.ones((1,ng)),format='csr')
        Pbal=sparse.kron(sparse.eye(nt),np.ones((1,nr)),format='csr')@perm
        Gflow=sparse.kron(sparse.eye(nt),oracle.factors@oracle.cg,format='csr')
        Pflow=sparse.kron(sparse.eye(nt),oracle.factors@sites,format='csr')@perm
        total=net.base_load.sum(axis=0);baseflow=(oracle.factors@net.base_load).T.ravel();rating=np.tile(oracle.rating,nt)
        mats=[Gbal,-Gbal,Gflow,-Gflow];rhs=[total,-total,rating+baseflow,rating-baseflow];maps=[Pbal,-Pbal,Pflow,-Pflow]
        if hasattr(oracle,'generation_rows'):
            ramps,lo,hi=oracle.generation_rows(nt)
            finitehi=np.isfinite(hi);finitelo=np.isfinite(lo)
            mats.extend([ramps[finitehi],-ramps[finitelo]])
            rhs.extend([np.asarray(hi)[finitehi],-np.asarray(lo)[finitelo]])
            maps.extend([sparse.csr_matrix((int(finitehi.sum()),nr*nt)),sparse.csr_matrix((int(finitelo.sum()),nr*nt))])
        self.G=sparse.vstack(mats,format='csr');self.K=sparse.vstack(maps,format='csr');self.rhs=np.concatenate(rhs)
        self.lower=np.tile(oracle.system.gen[:,9],nt);self.upper=np.tile(oracle.system.gen[:,8],nt)
        if np.any(self.lower>self.upper) or not np.isfinite(self.lower).all() or not np.isfinite(self.upper).all():raise ValueError('Finite ordered generation box required')
        self.A=sparse.hstack([self.G,-np.ones((len(self.rhs),1))],format='csc')
        self.c=np.r_[np.zeros(nt*ng),1.]
        self.bounds=np.c_[np.r_[self.lower,0.],np.r_[self.upper,np.inf]]

    def check(self,profile,tolerance=2e-7):
        p=np.asarray(profile,float)
        if p.shape!=(self.nr,self.nt) or not np.isfinite(p).all():raise ValueError('Unmodified complete load profile required')
        key=p.tobytes()
        if key in self.cache:return self.cache[key]
        started=time.perf_counter();rhs=self.rhs+self.K@p.ravel()
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options detected')
            result=linprog(self.c,A_ub=self.A,b_ub=rhs,bounds=self.bounds,method='highs',options={'threads':1,'dual_feasibility_tolerance':1e-9,'primal_feasibility_tolerance':1e-9})
        self.calls+=1;self.seconds+=time.perf_counter()-started
        if not result.success:raise RuntimeError('DC phase-I solve unavailable: '+result.message)
        g=np.asarray(result.x[:-1]);residual=float(np.maximum(self.G@g-rhs,0).max(initial=0.))
        # lambda >= 0 and sum(lambda) <= 1 are the dual constraints associated
        # with a nonnegative unbounded phase-I slack. Correct them explicitly.
        lam=np.maximum(-np.asarray(result.ineqlin.marginals),0.)
        lam/=max(1.,float(lam.sum())*(1+1e-12))
        station=np.asarray(self.G.T@lam).ravel()
        boxfloor=float(np.minimum(station*self.lower,station*self.upper).sum())
        reserve=1e-9*(1+float(np.abs(lam*rhs).sum())+abs(boxfloor))
        dual=float(-lam@rhs+boxfloor-reserve)
        grad=-np.asarray(self.K.T@lam).ravel().reshape(self.nr,self.nt)
        if dual>float(result.fun)+2e-7:raise ArithmeticError('Phase-I dual exceeds its primal objective')
        feasible=residual<=tolerance
        if not feasible and dual<=tolerance:raise ArithmeticError('An uncertified phase-I residual cannot exclude a task assignment')
        answer=dict(feasible=bool(feasible),violation_mw=residual,phase_one_objective=float(result.fun),dual_lower=dual,
                    gradient=grad,generation=g.reshape(self.nt,self.ng).T,reserve=reserve,
                    dual_nonnegative_violation=float(np.maximum(-lam,0).max(initial=0.)),dual_slack_violation=max(0.,float(lam.sum()-1.)))
        self.cache[key]=answer;return answer
