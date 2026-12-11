"""Native divisible-workload QoS-CVaR capacity LP on a common no-storage domain.

Power, queueing loss, reference-cost objective and CVaR follow Han et al.
Temporal work conservation and prepositioned spatial transfer are represented
by equivalent source-time/destination-time flow columns. Battery capacity is
zero, inputs are prepositioned, and server counts are continuous aggregate
variables. No rounding or executable-task claim is made for divisible flows.
"""
from __future__ import annotations
import time,warnings
import numpy as np
from scipy import sparse
from scipy.optimize import linprog
from .qos_cvar import cvar_workload_headroom,queueing_loss,empirical_cvar


def solve_native_capacity(arrivals_ds,arrivals_dt,errors,*,server_capacity,pue,prices,event,
                          queue_allowance_slots=6,slot_hours=1.,service_rate=50.,maximum_delay_s=.3,
                          max_utilization=.9,idle_w=200.,peak_w=500.,facility_multiplier=1.1,
                          confidence=.95,risk_limit=0.,risk_control=True,spatial=True,objective='capacity',reference_power=None):
    began=time.perf_counter();ds=np.asarray(arrivals_ds,float);dt=np.asarray(arrivals_dt,float);eps=np.asarray(errors,float)
    if ds.ndim!=2 or dt.shape!=ds.shape or np.any(ds<0) or np.any(dt<0) or not np.isfinite(ds).all() or not np.isfinite(dt).all():raise ValueError('Finite nonnegative site/time arrivals required')
    nr,nt=ds.shape;cap=np.asarray(server_capacity,float);pue=np.asarray(pue,float);prices=np.broadcast_to(np.asarray(prices,float),ds.shape);event=np.asarray(event,bool)
    if eps.shape[1:]!=ds.shape or cap.shape!=(nr,) or pue.shape!=(nr,) or event.shape!=(nt,) or np.any(cap<=0) or np.any(pue<=0):raise ValueError('Aligned native capacity inputs required')
    if objective not in ('capacity','cost') or not 0<max_utilization<1 or queue_allowance_slots<0 or not 0<=idle_w<peak_w or slot_hours<=0:raise ValueError('Invalid native objective/domain')
    rows=[];cols=[];vals=[];dst=[];source_rhs=[];sources=[];source_index=0;column=0
    for kind,arrival in [('DS',ds),('DT',dt)]:
        for i in range(nr):
            for t in range(nt):
                if arrival[i,t]<=0:continue
                destinations=range(nr) if spatial else [i]
                times=[t] if kind=='DS' else range(t,min(nt,t+queue_allowance_slots+1))
                for j in destinations:
                    for u in times:
                        rows.append(source_index);cols.append(column);vals.append(1.);dst.append(j*nt+u);sources.append((kind,i,t,j,u));column+=1
                source_rhs.append(arrival[i,t]);source_index+=1
    nf=column;nc=nr*nt;nv=nf+nc
    conservation=sparse.csr_matrix((vals,(rows,cols)),shape=(source_index,nv))
    occupancy=sparse.csr_matrix((np.ones(nf),(dst,np.arange(nf))),shape=(nc,nf))
    baseqos=np.full((nr,nt),(service_rate-risk_limit)/(service_rate*maximum_delay_s-1))
    head=cvar_workload_headroom(eps,confidence=confidence,service_rate=service_rate,maximum_delay_s=maximum_delay_s,risk_limit=risk_limit) if risk_control else baseqos
    qos=sparse.hstack([occupancy,-service_rate*sparse.eye(nc)],format='csr')
    util=sparse.hstack([occupancy,-service_rate*max_utilization*sparse.eye(nc)],format='csr')
    # Only the two queueing/resource row families are native to this LP; an AC
    # gate can separately reject a returned workload. No such gate is implied.
    A=sparse.vstack([qos,util],format='csr');b=np.r_[-head.ravel(),np.zeros(nc)]
    k=(facility_multiplier*pue/1e6)[:,None]*np.ones((nr,nt))
    power=sparse.hstack([sparse.diags((k*(peak_w-idle_w)/service_rate).ravel())@occupancy,sparse.diags((k*idle_w).ravel())],format='csr')
    weight=prices.ravel()*slot_hours if objective=='cost' else np.tile(event,nr).astype(float)*slot_hours
    c=np.asarray(weight@power).ravel();bounds=np.c_[np.zeros(nv),np.r_[np.full(nf,float((ds+dt).sum())),np.repeat(cap,nt)]]
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options detected')
        fit=linprog(c,A_ub=A,b_ub=b,A_eq=conservation,b_eq=source_rhs,bounds=bounds,method='highs',options={'threads':1,'primal_feasibility_tolerance':1e-8,'dual_feasibility_tolerance':1e-8})
    if not fit.success:raise RuntimeError('Native capacity LP: '+fit.message)
    x=np.asarray(fit.x);l=np.asarray(occupancy@x[:nf]).reshape(nr,nt);online=x[nf:].reshape(nr,nt);p=np.asarray(power@x).reshape(nr,nt)
    resid=max(float(abs(conservation@x-source_rhs).max(initial=0.)),float(np.maximum(A@x-b,0).max(initial=0.)))
    losses=queueing_loss(online,l[None]+eps,service_rate=service_rate,maximum_delay_s=maximum_delay_s)
    actualtail=empirical_cvar(losses,confidence,axis=0)
    lam=-np.asarray(fit.ineqlin.marginals);y=-np.asarray(fit.eqlin.marginals)
    lam=np.maximum(lam,0.);r=c+A.T@lam+conservation.T@y
    reserve=1e-9*(1+float(abs(lam*b).sum())+float(abs(y*np.asarray(source_rhs)).sum())+float(abs(r*bounds[:,1]).sum()))
    lower=float(-lam@b-y@source_rhs+np.minimum(r*bounds[:,0],r*bounds[:,1]).sum())-reserve
    ref=None if reference_power is None else np.asarray(reference_power,float)
    return dict(workload=l,online_servers=online,power_mw=p,flow=x[:nf],flow_columns=sources,
      objective=float(fit.fun),dual_lower=lower,duality_gap=float(fit.fun-lower),maximum_primal_residual=resid,
      maximum_calibration_qos_cvar=float(actualtail.max()),energy_cost_usd=float(np.sum(prices*p)*slot_hours),
      signed_event_reduction_mwh=None if ref is None else float((ref[:,event]-p[:,event]).sum()*slot_hours),
      elapsed_seconds=time.perf_counter()-began,variables=nv,flow_variables=nf,source_cohorts=source_index,
      risk_control=risk_control,spatial=spatial,objective_kind=objective,
      model_scope='native aggregate QoS-CVaR equations, prepositioned data and zero storage; divisible workload flows')
