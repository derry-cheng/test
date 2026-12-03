"""Horizon-wide AC loss-recourse witnesses with unchanged physical ramp limits.

The preventive DC dispatch remains a lower active-generation entitlement. AC
losses may be supplied by any generator within its native upward headroom.
Native AC balance, voltage, apparent power and generator constraints, together
with all chronological generator ramp inequalities, define the witness problem.
A nonlinear solver supplies a candidate; independent equations certify only
primal feasibility, never global AC optimality.
"""
from __future__ import annotations
import copy, io, time, warnings
from contextlib import redirect_stdout, redirect_stderr
import numpy as np
from scipy import sparse
from pypower.case9 import case9
from pypower.idx_bus import BUS_I, PD, QD, VM, VA, VMIN, VMAX
from pypower.idx_gen import GEN_BUS, PG, QG, PMIN, PMAX, QMIN, QMAX
from pypower.idx_brch import F_BUS,T_BUS,BR_STATUS,RATE_A


def native_case():
    case=case9()
    for key in ('bus','gen','branch','gencost'):case[key]=np.asarray(case[key],float)
    return case


def state_model(descriptors: np.ndarray, *, aggregate: bool=True):
    """Tie matching load states with numerical generation indices and exact floors.

    Each compressed active floor is the componentwise maximum of all DC
    entitlements represented by that state. Shared controls therefore satisfy
    every original floor. This is a conservative witness restriction; a fully
    expanded formulation is available if that restriction has no certificate.
    """
    rows=np.asarray(descriptors,float)
    if rows.ndim!=2 or rows.shape[1]!=23 or not np.isfinite(rows).all():
        raise ValueError('Expected time-by-23 immutable electrical descriptors')
    if np.any(rows[:,-2:]!=rows[0,-2:]):raise ValueError('One topology/rating per trajectory')
    if aggregate:
        # Numerical state indices only: original loads and generation floors
        # remain unrounded in every equation and independent residual check.
        key=np.c_[rows[:,:18],np.floor(rows[:,18:21]/1e-5)]
        _,first,inverse=np.unique(key,axis=0,return_index=True,return_inverse=True)
        loads=rows[first,:18]
    else:
        loads=rows[:,:18].copy();inverse=np.arange(len(rows))
    k=len(loads);floors=np.full((k,3),-np.inf)
    np.maximum.at(floors,inverse,rows[:,18:21])
    counts=np.bincount(inverse,minlength=k)
    edges=np.unique(np.sort(np.c_[inverse[:-1],inverse[1:]],axis=1),axis=0)
    edges=edges[edges[:,0]!=edges[:,1]]
    return loads,floors,counts,edges,inverse


def verify_witness(descriptors, voltage, pg, qg, *, ramp_fraction=.12):
    from pypower.ext2int import ext2int
    from pypower.makeYbus import makeYbus
    rows=np.asarray(descriptors,float);v=np.asarray(voltage,complex);p=np.asarray(pg,float);q=np.asarray(qg,float)
    if v.shape!=(len(rows),9) or p.shape!=(len(rows),3) or q.shape!=p.shape:raise ValueError('Witness dimensions differ')
    if not all(np.isfinite(x).all() for x in (v,p,q)):raise ValueError('Nonfinite witness')
    base=native_case();base['branch'][:,RATE_A]*=rows[0,-2]
    if int(rows[0,-1])>=0:base['branch'][int(rows[0,-1]),BR_STATUS]=0
    c=ext2int(copy.deepcopy(base));y,yf,yt=makeYbus(c['baseMVA'],c['bus'],c['branch'])
    y,yf,yt=y.toarray(),yf.toarray(),yt.toarray();gb=c['gen'][:,GEN_BUS].astype(int)
    injection=-rows[:,:9]-1j*rows[:,9:18];injection[:,gb]+=p+1j*q
    mismatch=v*(v@y.T).conj()*c['baseMVA']-injection
    sf=v[:,c['branch'][:,F_BUS].astype(int)]*(v@yf.T).conj()*c['baseMVA']
    st=v[:,c['branch'][:,T_BUS].astype(int)]*(v@yt.T).conj()*c['baseMVA']
    rating=np.where(c['branch'][:,RATE_A]>0,c['branch'][:,RATE_A],np.inf)
    loading=float(np.max(np.maximum(abs(sf),abs(st))/rating))
    voltage_violation=float(np.maximum(np.maximum(c['bus'][:,VMIN]-abs(v),abs(v)-c['bus'][:,VMAX]),0).max())
    pbad=float(np.maximum(np.maximum(c['gen'][:,PMIN]-p,p-c['gen'][:,PMAX]),0).max())
    qbad=float(np.maximum(np.maximum(c['gen'][:,QMIN]-q,q-c['gen'][:,QMAX]),0).max())
    floor=float(np.maximum(rows[:,18:21]-p,0).max())
    ramp=float(np.maximum(abs(np.diff(p,axis=0))-ramp_fraction*c['gen'][:,PMAX],0).max()) if len(p)>1 else 0.
    balance=float(abs(mismatch).max());recourse=p-rows[:,18:21]
    cost=float(.25*np.sum(c['gencost'][:,4]*p*p+c['gencost'][:,5]*p+c['gencost'][:,6]))
    ok=bool(loading<=1+1e-6 and voltage_violation<=1e-6 and pbad<=1e-5 and qbad<=1e-5 and floor<=1e-5 and ramp<=1e-5 and balance<=1e-5)
    return dict(certificate_success=ok,maximum_apparent_loading=loading,maximum_voltage_violation_pu=voltage_violation,
        maximum_generator_active_violation_mw=pbad,maximum_generator_reactive_violation_mvar=qbad,
        maximum_downward_recourse_violation_mw=floor,maximum_ramp_violation_mw=ramp,
        maximum_nodal_residual_mva=balance,generation_cost_usd=cost,maximum_unit_loss_recourse_mw=float(recourse.max()),
        maximum_total_loss_recourse_mw=float(recourse.sum(axis=1).max()),global_ac_optimality_claimed=False)


def solve_temporal_ac(descriptors, *, aggregate=True, ramp_fraction=.12, max_iterations=100):
    from pypower.runopf import runopf
    from pypower.ppoption import ppoption
    started=time.monotonic();rows=np.asarray(descriptors,float)
    loads,floors,counts,edges,inverse=state_model(rows,aggregate=aggregate)
    base=native_case();base['branch'][:,RATE_A]*=rows[0,-2]
    if int(rows[0,-1])>=0:base['branch'][int(rows[0,-1]),BR_STATUS]=0
    K=len(loads);nb=9*K;ng=3*K
    buses=[];gens=[];branches=[];costs=[]
    for s in range(K):
        b=base['bus'].copy();g=base['gen'].copy();br=base['branch'].copy();cost=base['gencost'].copy()
        b[:,BUS_I]+=9*s;b[:,PD]=loads[s,:9];b[:,QD]=loads[s,9:18]
        g[:,GEN_BUS]+=9*s;g[:,PMIN]=np.maximum(g[:,PMIN],floors[s]);g[:,PG]=np.minimum(g[:,PMAX],g[:,PMIN]+1.)
        br[:,[F_BUS,T_BUS]]+=9*s;cost[:,4:]*=counts[s]/counts.max()
        buses.append(b);gens.append(g);branches.append(br);costs.append(cost)
    case=dict(version='2',baseMVA=base['baseMVA'],bus=np.vstack(buses),gen=np.vstack(gens),branch=np.vstack(branches),gencost=np.vstack(costs))
    rr=[];cc=[];vv=[]
    for e,(s,t) in enumerate(edges):
        for j in range(3):
            rr.extend([3*e+j,3*e+j]);cc.extend([2*nb+3*s+j,2*nb+3*t+j]);vv.extend([1.,-1.])
    case['A']=sparse.csr_matrix((vv,(rr,cc)),shape=(3*len(edges),2*nb+2*ng))
    lim=np.tile(ramp_fraction*base['gen'][:,PMAX]/base['baseMVA'],len(edges))
    case['l']=-lim;case['u']=lim
    buf=io.StringIO()
    with redirect_stdout(buf),redirect_stderr(buf),warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result=runopf(case,ppoption(VERBOSE=0,OUT_ALL=0,OPF_ALG=560,PDIPM_MAX_IT=max_iterations,OPF_VIOLATION=1e-8,PDIPM_FEASTOL=1e-9,PDIPM_GRADTOL=1e-7,PDIPM_COMPTOL=1e-7,PDIPM_COSTTOL=1e-8))
    voltage=(result['bus'][:,VM]*np.exp(1j*np.deg2rad(result['bus'][:,VA]))).reshape(K,9)[inverse]
    pg=result['gen'][:,PG].reshape(K,3)[inverse];qg=result['gen'][:,QG].reshape(K,3)[inverse]
    metrics=verify_witness(rows,voltage,pg,qg,ramp_fraction=ramp_fraction)
    metrics.update(solver_success=bool(result['success']),elapsed_seconds=time.monotonic()-started,
        original_intervals=len(rows),compressed_states=K,temporal_edges=len(edges),aggregate=bool(aggregate),solver_message=str(result.get('raw',{}).get('output',{}).get('message','')))
    return metrics,dict(voltage=voltage,pg=pg,qg=qg)
