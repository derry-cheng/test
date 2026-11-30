"""Independent mathematical and interface checks for the unified contract."""
from pathlib import Path
import sys, importlib.util, itertools
import numpy as np
import pandas as pd
import pytest
P=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(P/'code/src'),str(P/'vendor'),str(P/'experiments/exp33_spatial_contract')]
from aicdr.metering_bounds import interval_energy_wh,credit_transport_bound,top_tail,risk_budget_after_meter_error
from aicdr.causal_trajectory import RequestEncoder
from aicdr.certified_dispatch_contract import DispatchOracle,solve_redispatch_quote
from aicdr.nov29_value_contract import compile_schedule
from aicdr.spatial_contract import replay_schedule
from network import FrozenNetwork


def test_timestamp_integration_and_rejection():
    assert interval_energy_wh([0,900,2700,3600],[100,100,100,100],300,3300)==pytest.approx(100*3000/3600)
    assert interval_energy_wh([0,3600],[0,200],0,3600)==pytest.approx(100)
    with pytest.raises(ValueError):interval_energy_wh([0,0],[100,100],0,1)
    with pytest.raises(ValueError):interval_energy_wh([0,1],[100,100],0,2)


def test_transport_and_tail_subadditivity():
    rng=np.random.default_rng(1201);a=[];b=[];d=[]
    for _ in range(100):
        values=rng.uniform(0,2,(5,4,8))
        z=credit_transport_bound(*values)
        assert z['false_credit_mwh']<=z['total_bound_mwh']+1e-12
        a.append(z['false_credit_mwh']);b.append(z['workload_bound_mwh']);d.append(z['carry_error_bound_mwh'])
    assert top_tail(a)<=top_tail(b)+top_tail(d)+1e-12
    assert not risk_budget_after_meter_error(.1,.2,[.3,.4])['admissible']
    assert risk_budget_after_meter_error(1.,2.,[.1,.2])['admissible']


def test_feature_whitelist_excludes_future_fields():
    meta=pd.DataFrame(dict(requested_gpus=[1,2],timelimit=[60,120],time_submit=[1000,2000]),index=[10,20])
    raw=pd.DataFrame(dict(mem_req=[1000,2**63+2000],cpus_req=[4,8],id_user=[1,2],partition=['a','b'],constraints=['x','y'],time_end=[3000,9000],actual_power=[100,250]),index=[10,20])
    before=RequestEncoder.frame(meta,raw);raw['time_end']=1e10;raw['actual_power']=-1000
    pd.testing.assert_frame_equal(before,RequestEncoder.frame(meta,raw))
    assert before.memory_mib.tolist()==[1000.,2000.]
    encoder=RequestEncoder().fit(before)
    assert np.isfinite(encoder.transform(before)).all()


def test_dual_cost_cuts_are_global_on_perturbed_loads():
    rng=np.random.default_rng(1202)
    oracle=DispatchOracle(FrozenNetwork([True,False],branch_rating_factor=.7))
    points=[]
    for _ in range(12):
        load=oracle.source.base_load[:,0].copy();load[[4,5,7,8]]+=rng.uniform(0,12,4)
        points.append((load,oracle.dispatch(load)))
    for x,v in points:
        assert v['dual_cost']<=v['primal_cost']+1e-7
        assert v['constraint_violation']<2e-7
        for y,w in points:
            assert v['dual_cost']+v['nodal_gradient']@(y-x)<=w['primal_cost']+1e-6


def tiny(allowed=None):
    nt=4;runtime=np.array([[1,2],[2,1]]);power=np.array([[2.,1.],[1.,2.]])
    origin=np.array([0,1]);event=np.array([True,True,False,False])
    refs=np.stack([replay_schedule(np.zeros(2,int),origin,r,p,n_sites=2,n_slots=nt) for r,p in zip(runtime,power)])
    estimate=refs.mean(axis=0)
    kw=dict(reservation_runtime_slots=np.array([2,2]),transfer_delay_slots=np.zeros((2,2),int),transfer_size_mib=np.zeros(2),link_capacity_mib=np.full((2,2),100.),power_capacity_mw=np.array([10.,10.]),baseline_scenarios_mw=refs,estimated_baseline_mw=estimate,event_mask=event,mean_false_credit_budget_mwh=10.,tail_false_credit_budget_mwh=10.,tail_level=.5,waiting_cost_per_gpu_slot=.01,migration_cost_per_mib=0.)
    if allowed is not None:kw['allowed_sites']=allowed
    program=compile_schedule(np.zeros(2,int),np.full(2,4),runtime,origin,np.ones(2),power,np.zeros((2,nt)),np.full(2,2.),**kw)
    return program,DispatchOracle(FrozenNetwork(event,site_buses=[4,5]))


def test_quote_matches_finite_enumeration_and_seed_subset():
    p,o=tiny();info,w=solve_redispatch_quote(p,o,time_limit=10,absolute_gap=1e-6,relative_gap=1e-7)
    assert w is not None
    ref=[o.trajectory(x) for x in p.references];ceiling=np.minimum(p.estimate,p.references.mean(axis=0));best=0.
    for d in itertools.product(range(2),repeat=2):
        for t in itertools.product(range(3),repeat=2):
            profiles=np.stack([replay_schedule(np.array(t),np.array(d),r,pw,n_sites=2,n_slots=4) for r,pw in zip(p.runtime,p.power)])
            service=float(((p.references-profiles)[:,:,p.event].sum(axis=(1,2))*.25).min())
            payable=float((np.maximum(ceiling[None]-profiles,0)[:,:,p.event].sum(axis=(1,2))*.25).min())
            # Resource charging is read from the exact block coefficients.
            inds=[np.flatnonzero((p.owners==j)&(p.destinations==d[j])&(p.starts==t[j]))[0] for j in range(2)]
            resource=float(p.resource[inds].sum())
            economic=min((v['lower']-o.trajectory(x)['upper']-resource)/10 for v,x in zip(ref,profiles))
            best=max(best,min(service,payable,economic))
    assert w['quantity_mwh']==pytest.approx(best,abs=2e-5)
    assert info['objective_upper']+2e-5>=best
    pf,of=tiny(np.eye(2,dtype=bool));fixed,wf=solve_redispatch_quote(pf,of,time_limit=10)
    assert wf is not None
    seeded,ws=solve_redispatch_quote(p,o,time_limit=10,incumbent_witness=wf)
    assert seeded['seed_accepted']
    assert ws['quantity_mwh']>=wf['quantity_mwh']-1e-7
