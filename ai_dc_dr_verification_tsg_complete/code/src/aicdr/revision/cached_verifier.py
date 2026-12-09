"""Exact-matrix reuse for independent chronological AC witness checks.

Network matrices are reused only for identical topology and rating arrays.
No physical input, interval, or transition is rounded or discarded.
"""
from __future__ import annotations
from copy import deepcopy
import hashlib
import numpy as np
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.idx_bus import VMIN,VMAX
from pypower.idx_gen import GEN_BUS,PMIN,PMAX,QMIN,QMAX
from pypower.idx_brch import F_BUS,T_BUS,RATE_A
from .causal_ac import transition_residuals,accepted

class CachedTrajectoryVerifier:
    def __init__(self):
        self.models={};self.network_builds=0;self.calls=0

    def _network(self,case):
        h=hashlib.sha256(str(case['baseMVA']).encode())
        for field in ('bus','branch','gen','gencost'):
            a=np.ascontiguousarray(case[field]);h.update(str((a.shape,a.dtype.str)).encode());h.update(a.tobytes())
        key=h.digest()
        if key not in self.models:
            c=ext2int(deepcopy(case));y,yf,yt=makeYbus(c['baseMVA'],c['bus'],c['branch'])
            self.models[key]=(c,y.toarray(),yf.toarray(),yt.toarray());self.network_builds+=1
        return self.models[key]

    def verify(self,case,loads,voltage,pg,qg,**obligations):
        c,y,yf,yt=self._network(case);self.calls+=1
        l,v,p,q=map(np.asarray,(loads,voltage,pg,qg));nb=len(c['bus']);ng=len(c['gen'])
        if l.ndim!=2 or not len(l) or l.shape[1]!=2*nb or v.shape!=(len(l),nb) or p.shape!=(len(l),ng) or q.shape!=p.shape:
            raise ValueError('Inconsistent complete-path dimensions')
        if not all(np.isfinite(a).all() for a in (l,v,p,q)):raise ValueError('Nonfinite electrical path')
        injection=-l[:,:nb].astype(complex)-1j*l[:,nb:]
        for j,bus in enumerate(c['gen'][:,GEN_BUS].astype(int)):injection[:,bus]+=p[:,j]+1j*q[:,j]
        mismatch=v*(v@y.T).conj()*c['baseMVA']-injection
        f,t=(c['branch'][:,i].astype(int) for i in (F_BUS,T_BUS))
        sf=v[:,f]*(v@yf.T).conj()*c['baseMVA'];st=v[:,t]*(v@yt.T).conj()*c['baseMVA']
        ratings=np.where(c['branch'][:,RATE_A]>0,c['branch'][:,RATE_A],np.inf)
        bad=lambda a:float(np.maximum(a,0).max(initial=0.))
        co=c['gencost'][:,4:7]
        result=dict(maximum_nodal_residual_mva=float(abs(mismatch).max()),
            maximum_apparent_loading=float((np.maximum(abs(sf),abs(st))/ratings).max()),
            maximum_voltage_violation_pu=max(bad(c['bus'][:,VMIN]-abs(v)),bad(abs(v)-c['bus'][:,VMAX])),
            maximum_generator_active_violation_mw=max(bad(c['gen'][:,PMIN]-p),bad(p-c['gen'][:,PMAX])),
            maximum_generator_reactive_violation_mvar=max(bad(c['gen'][:,QMIN]-q),bad(q-c['gen'][:,QMAX])),
            generation_cost_usd=float(obligations.get('dt_hours',.25)*np.sum(co[:,0]*p*p+co[:,1]*p+co[:,2])))
        result.update(transition_residuals(p,**obligations))
        result['certificate_success']=accepted(result) and result['maximum_ramp_violation_mw']<=1e-5
        result['global_ac_optimality_claimed']=False
        return result
