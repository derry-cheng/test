"""Globally solved finite-validation credit-overlap calibration.

Positive credit is represented with its exact two-branch graph; F1 is solved
by Dinkelbach iterations whose inner problems are mixed-integer linear
programs. Every iteration retains its primal/dual gap and actual risk checks.
"""
from __future__ import annotations
import time
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix


def fit_credit_overlap(candidates, no_event, event, total_budget=None,
                       tail_budget=None, tail_count=None, time_limit=45.):
    c=np.asarray(candidates,float);truth=np.asarray(no_event,float);meter=np.asarray(event,float)
    days=c.shape[0];per_day=int(np.prod(c.shape[1:-1]));n=c.shape[-1];cells=days*per_day
    scale=max(float(truth.mean()),1e-9);a=c.reshape(cells,n)/scale;m=meter.reshape(cells)/scale
    r=np.maximum(truth.reshape(cells)/scale-m,0.)
    if float(r.sum())<=0:
        raise ValueError("Credit F1 calibration requires positive total reference response")
    lo=a.min(axis=1)-m;hi=a.max(axis=1)-m
    uncertain=np.flatnonzero((lo<0)&(hi>0));binary={int(j):k for k,j in enumerate(uncertain)}
    p0=n;o0=p0+cells;z0=o0+cells;e0=z0+len(uncertain);eta=e0+days;t0=eta+1;size=t0+days
    lower=np.zeros(size);upper=np.full(size,np.inf);upper[:n]=1;upper[p0:o0]=np.maximum(hi,0);upper[o0:z0]=r
    upper[z0:e0]=1;integrality=np.zeros(size,int);integrality[z0:e0]=1
    rows=[];cols=[];values=[];lb=[];ub=[]
    def add(mapping,l=-np.inf,u=np.inf):
        row=len(lb)
        for j,v in mapping.items():
            if v:rows.append(row);cols.append(j);values.append(v)
        lb.append(l);ub.append(u)
    add({j:1 for j in range(n)},1,1)
    for i in range(cells):
        add({o0+i:1,p0+i:-1},u=0)
        if hi[i]<=0:continue
        relation={j:-a[i,j] for j in range(n)};relation[p0+i]=1
        if lo[i]>=0:add(relation,-m[i],-m[i])
        else:
            zz=z0+binary[i]
            add(relation,-m[i],np.inf)
            rr=relation.copy();rr[zz]=-lo[i]
            add(rr,u=-m[i]-lo[i])
            add({p0+i:1,zz:-hi[i]},u=0)
    for day in range(days):
        equation={e0+day:1}
        for i in range(day*per_day,(day+1)*per_day):equation[p0+i]=-1;equation[o0+i]=1
        add(equation,0,0)
    if total_budget is not None:add({e0+d:1 for d in range(days)},u=total_budget*days/(.25*scale))
    if tail_budget is not None:
        k=tail_count if tail_count is not None else max(1,int(np.ceil(.1*days)))
        for d in range(days):add({e0+d:1,eta:-1,t0+d:-1},u=0)
        add({eta:1,**{t0+d:1/k for d in range(days)}},u=tail_budget/(.25*scale))
    else:upper[eta:]=0
    matrix=coo_matrix((values,(rows,cols)),shape=(len(lb),size)).tocsc()
    constraints=LinearConstraint(matrix,np.array(lb),np.array(ub));fraction=0.;trace=[];start=time.perf_counter()
    for iteration in range(30):
        objective=np.zeros(size);objective[p0:o0]=fraction;objective[o0:z0]=-2
        result=milp(objective,integrality=integrality,bounds=Bounds(lower,upper),constraints=constraints,
                    options={'time_limit':time_limit,'mip_rel_gap':1e-9,'threads':1,'presolve':True})
        if result.x is None or not result.success:
            return {'success':False,'status':int(result.status),'message':result.message,'iterations':trace,'elapsed_seconds':time.perf_counter()-start,
                    'mip_gap':float(result.mip_gap) if getattr(result,'mip_gap',None) is not None else None}
        w=result.x[:n];b=(a@w).reshape(truth.shape)*scale
        paid=np.maximum(b-meter,0);response=np.maximum(truth-meter,0);overlap=np.minimum(paid,response)
        numerator=2*overlap.sum()/scale;denominator=(paid.sum()+response.sum())/scale
        new_fraction=numerator/denominator;residual=numerator-fraction*denominator
        false=np.maximum(paid-response,0).sum(axis=tuple(range(1,truth.ndim)))*.25
        k=tail_count if tail_count is not None else max(1,int(np.ceil(.1*days)))
        mean=false.mean();tail=np.sort(false)[-k:].mean()
        trace.append({'iteration':iteration,'f1':float(new_fraction),'dinkelbach_residual':float(residual),'mip_gap':float(result.mip_gap or 0.),'nodes':int(result.mip_node_count or 0),'solver_objective':float(result.fun)})
        if abs(residual)<=1e-8*max(1.,denominator):break
        fraction=new_fraction
    else:raise RuntimeError('Dinkelbach iterations did not converge')
    max_constraint_violation=max(float(np.max(np.maximum(np.array(lb)-matrix@result.x,0))),float(np.max(np.maximum(matrix@result.x-np.array(ub),0))))
    return {'success':True,'weights':w.tolist(),'calibration_f1':float(new_fraction),'calibration_mean_false_mwh':float(mean),'calibration_tail_false_mwh':float(tail),
            'total_budget':total_budget,'tail_budget':tail_budget,'iterations':trace,'elapsed_seconds':time.perf_counter()-start,'binary_variables':len(uncertain),'variables':size,
            'maximum_constraint_violation_scaled':max_constraint_violation,'maximum_positive_part_error_scaled':float(np.max(np.abs(result.x[p0:o0]-paid.reshape(-1)/scale))),
            'claim':'Global finite-validation F1 optimum within the logged MILP gaps; no out-of-sample optimality claim.'}
