#!/usr/bin/env python3
"""Independent saved-box replay and fresh archival of reference conic supports."""
from common import *
import numpy as np,pandas as pd,time
from scipy import sparse
from aicdr.contract_v2.robust_ac import TaskBoxAC,verify_self_map,_quad
from aicdr.revision.ac_relaxation import ACRelaxation
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from pypower.idx_bus import VMIN,VMAX
from pypower.idx_gen import PMIN,PMAX,QMIN,QMAX
from network import FrozenNetwork
R=O/'robust_reserve';V=O/'joint_verification';V.mkdir(exist_ok=True)

def replay_support(model,load,dual):
    b=model.rhs.copy();b[:len(model.load_rows)]=load.ravel()/model.base
    for kind,start,size in model.cone_blocks:
        y=dual[start:start+size]
        if kind=='nonnegative':assert y.min(initial=0)>=-1e-13
        if kind=='soc':assert y[0]>=np.linalg.norm(y[1:])-1e-12
    r=model.objective+model.matrix.T@dual
    correction=np.minimum(r*model.lower,r*model.upper).sum(dtype=np.longdouble)
    raw=-b.astype(np.longdouble)@dual.astype(np.longdouble)+correction
    reserve=1e-10*(1+abs(b*dual).sum()+abs(r*np.maximum(abs(model.lower),abs(model.upper))).sum())
    lower=float((raw-reserve)*model.cost_scale+model.constant)
    gradient=-dual[:len(model.load_rows)]/model.base*model.cost_scale
    return lower,gradient

def check_slot(box,cert):
    proof=verify_self_map(cert);assert proof['verified'],proof
    x=cert['x0'];rad=cert['state_radius'];rho=cert['rho'];lin=-cert['inverse_jacobian']@cert['task_equation']
    C=cert['inverse_jacobian'];J=2*np.einsum('kij,j->ki',box.F,x);K=np.einsum('ik,kab->iab',C,box.F)
    rem=abs(C@(_quad(box.F,x)-cert['target']))+abs(np.eye(box.nx)-C@J)@rad+_quad(abs(K),rad)+2e-12
    # Producer uses extended precision for the nominal residual; permit the
    # declared machine reserve when comparing independently rounded operations.
    assert np.max(rem-cert['state_remainder'])<2e-11
    rem=np.maximum(rem,cert['state_remainder']);A=cert['task_load'];load=cert['load']
    def output(Q,offset,H):
        center=_quad(Q,x)+offset;g=2*np.einsum('kij,j->ki',Q,x)
        slope=g@lin+H;remainder=abs(g)@rem+_quad(abs(Q),rad)+2e-8
        width=abs(slope)@rho+remainder
        return center,slope,remainder,center-width,center+width
    pg=output(box.S.real[box.gb],load[:9][box.gb],A[box.gb]);pg=[a.copy() for a in pg]
    for j in range(len(box.gb)):
        if j!=box.slack:pg[0][j]=cert['scheduled_pg'][j];pg[1][j]=0;pg[2][j]=0;pg[3][j]=pg[4][j]=pg[0][j]
    qg=output(box.S.imag[box.gb],load[9:][box.gb],A[9+box.gb])
    vv=output(box.V,np.zeros(9),np.zeros((9,len(rho))))
    vl,vu=vv[3].copy(),vv[4].copy();vl[box.gb]=vu[box.gb]=_quad(box.V,x)[box.gb]
    rr=output(box.branchS.real,np.zeros(len(box.branchS)),np.zeros((len(box.branchS),len(rho))))
    ii=output(box.branchS.imag,np.zeros(len(box.branchS)),np.zeros((len(box.branchS),len(rho))))
    flow=np.hypot(np.maximum(abs(rr[3]),abs(rr[4])),np.maximum(abs(ii[3]),abs(ii[4])))
    margins=[np.min(pg[3]-box.case['gen'][:,PMIN]),np.min(box.case['gen'][:,PMAX]-pg[4]),np.min(qg[3]-box.case['gen'][:,QMIN]),np.min(box.case['gen'][:,QMAX]-qg[4]),np.min(vl-box.case['bus'][:,VMIN]**2),np.min(box.case['bus'][:,VMAX]**2-vu),np.min(box.ratings-flow)]
    assert min(margins)>=-3e-8,margins
    costs=box.case['gencost'][:,4:7];der=2*costs[:,0]*pg[0]+costs[:,1]
    c0=float(np.sum(costs[:,0]*pg[0]**2+costs[:,1]*pg[0]+costs[:,2]))
    cg=der@pg[1];cr=float(abs(der)@pg[2]+np.sum(costs[:,0]*(abs(pg[1])@rho+pg[2])**2)+1e-7)
    assert abs(c0-cert['cost_nominal'])<1e-7
    assert np.max(abs(cg-cert['cost_affine']))<1e-7
    assert cr-cert['cost_remainder']<1e-7
    return proof,pg,min(margins)

def main():
    began=time.perf_counter();z=dict(np.load(P/'results/revision_r7/scaling_slice/plans/n8_day77_enumerated_slice.npz'))
    old=dict(np.load(P/'results/revision_r5/definitive_scaling/plans/n8_day77_network_separated.npz'))
    identical=['starts','destinations','returned_profiles_mw','estimated_baseline','quantity_mwh','reference_profiles','power','runtime']
    assert all(np.array_equal(z[k],old[k]) for k in identical)
    net=FrozenNetwork(z['event']);oracle=CertifiedACContractOracle(net,z['reference_profiles'],topologies=[-1,1,2,4,5,7,8],energy_cost_floor=True)
    models={k:ACRelaxation(oracle.cases[k],1) for k in oracle.topologies};cache={};dual_saved={k:[] for k in oracle.topologies}
    # Archive independently evaluated duals for every distinct reference load.
    reference={}
    for s in range(8):
        for k in oracle.topologies:
            ref=oracle.reference_paths[s][k];bounds=[];grads=[]
            for load in ref['loads']:
                key=(k,load.tobytes())
                if key not in cache:
                    cert=models[k].solve(load[None]);low,grad=replay_support(models[k],load,cert.dual)
                    assert abs(low-cert.lower_cost_usd)<1e-7
                    cache[key]=(low,grad);dual_saved[k].append((load.copy(),cert.dual.copy(),low))
                lo,gr=cache[key];bounds.append(lo);grads.append(gr)
            reference[s,k]=(float(sum(bounds)),np.asarray(grads))
    for k,records in dual_saved.items():
        model=models[k];matrix=model.matrix.tocsr()
        np.savez_compressed(V/f'conic_k{k}.npz',loads=np.asarray([x[0] for x in records]),duals=np.asarray([x[1] for x in records]),lower_costs=np.asarray([x[2] for x in records]),matrix_data=matrix.data,matrix_indices=matrix.indices,matrix_indptr=matrix.indptr,matrix_shape=matrix.shape,objective=model.objective,rhs=model.rhs,lower=model.lower,upper=model.upper,cost_scale=model.cost_scale,constant=model.constant,base=model.base,load_rows=len(model.load_rows))
        dump(V/f'cones_k{k}.json',model.cone_blocks)
    rows=[];slots=0
    for path in sorted((R/'certificates').glob('*.npz')):
        tag=path.stem;isref=tag.startswith('ref_');tag=tag.removeprefix('ref_');a,b,c=tag.split('_');s=int(a[1:]);k=int(b[1:]);radius=float(c[1:]);box=TaskBoxAC(oracle.cases[k]);data=dict(np.load(path));nt=len(data['x0']);last=oracle.boundaries[k]['initial_generation_mw'];lastlin=np.zeros_like(data['pg_affine'][0]);lastrem=np.zeros_like(last)
        minmargin=float('inf');minramp=float('inf');maxcon=0
        for t in range(nt):
            cert={key:v[t] for key,v in data.items()};proof,pg,margin=check_slot(box,cert)
            change=abs(pg[0]-last)+abs(pg[1]-lastlin)@cert['rho']+pg[2]+lastrem
            minramp=min(minramp,float(np.min(oracle.rates*.25-change)))
            last,lastlin,lastrem=pg[:3];minmargin=min(minmargin,margin);maxcon=max(maxcon,proof['contraction']);slots+=1
        terminal=oracle.boundaries[k]['terminal_generation_mw'];minramp=min(minramp,float(np.min(oracle.rates*.25-abs(last-terminal)-abs(lastlin)@cert['rho']-lastrem)))
        assert minramp>=-3e-8
        row=dict(reference=isref,scenario=s,topology=k,radius=radius,slots=nt,verified=True,minimum_engineering_margin=minmargin,minimum_ramp_margin_mw=minramp,maximum_contraction=maxcon)
        if not isref:
            refdata=dict(np.load(R/'certificates'/f'ref_{tag}.npz'));low,grads=reference[s,k]
            slope=np.einsum('ti,tij->j',grads,refdata['task_load'])-.25*data['cost_affine'].sum(axis=0)
            margin=low-.25*(data['cost_nominal'].sum()+data['cost_remainder'].sum())-abs(slope)@cert['rho']-float(z['resource_cost_usd'])-10*float(z['quantity_mwh'])
            assert margin>0;row['independent_replay_margin_usd']=margin
            ref_slope=np.einsum('ti,tij->j',grads,refdata['task_load']);event_slope=.25*data['cost_affine'].sum(axis=0)
            saving=float((abs(ref_slope)+abs(event_slope)-abs(ref_slope-event_slope))@cert['rho'])
            row['uncoupled_margin_usd']=margin-saving;row['shared_dependence_value_usd']=saving
        rows.append(row)
    df=pd.DataFrame(rows);assert len(df)==336;df.to_csv(V/'trajectory_checks.csv',index=False)
    dump(V/'audit.json',dict(trajectories=len(df),slot_enclosures=slots,all_verified=bool(df.verified.all()),maximum_contraction=float(df.maximum_contraction.max()),minimum_ramp_margin_mw=float(df.minimum_ramp_margin_mw.min()),minimum_joint_margin_usd=float(df.independent_replay_margin_usd.min()),distinct_reference_duals=len(cache),fresh_plan_matches_certified_plan=True,matched_fields=identical,source_sha256=sha(__file__),elapsed_seconds=time.perf_counter()-began,roundoff_tolerance=3e-8))
    print((V/'audit.json').read_text())
if __name__=='__main__':main()
