import numpy as np
from scipy import sparse
from scipy.optimize import milp,Bounds,LinearConstraint
from aicdr.contract_v2.persistent_master import PersistentMaster

def test_append_bound_and_solution_parity():
    rng=np.random.default_rng(23);n=12;c=-rng.uniform(0,1,n);w=rng.integers(1,10,n)
    A=sparse.csr_matrix(w[None,:]);lo=np.array([-np.inf]);hi=np.array([30.])
    p=PersistentMaster();vl=np.zeros(n);vu=np.ones(n);integer=np.ones(n,np.uint8)
    for k in range(4):
        cold=milp(c,integrality=integer,bounds=Bounds(vl,vu),constraints=LinearConstraint(A,lo,hi))
        warm=p.solve(c,A,lo,hi,vl,vu,integer,time_limit=10)
        assert warm.status==0 and cold.status==0
        assert abs(warm.fun-cold.fun)<1e-8
        # Exact exclusion of the previous binary solution, preserving all other assignments.
        selected=np.flatnonzero(warm.x>.5);row=np.full(n,-1.);row[selected]=1.
        A=sparse.vstack([A,row],format='csr');lo=np.r_[lo,-np.inf];hi=np.r_[hi,len(selected)-1]
    assert p.appended_rows==3


def test_compiled_support_matches_direct_task_box_for_every_assignment():
    from itertools import product
    from aicdr.nov29_value_contract import compile_schedule
    from aicdr.spatial_contract import replay_schedule
    from aicdr.contract_v2.compiled_credit import CompiledCreditSupport
    from aicdr.contract_v2.physical import task_maps,certify_box
    rt=np.array([[1,2],[2,1]]);power=np.array([[1.,2.],[1.5,.7]]);origin=np.array([0,1]);nt=4
    refs=np.stack([replay_schedule([0,0],origin,r,p,n_sites=2,n_slots=nt) for r,p in zip(rt,power)])
    pr=compile_schedule([0,0],[4,4],rt,origin,[1,1],power,np.zeros((2,nt)),[2,2],reservation_runtime_slots=[2,2],baseline_scenarios_mw=refs,estimated_baseline_mw=refs.mean(axis=0),event_mask=[True,True,False,False],mean_false_credit_budget_mwh=10,tail_false_credit_budget_mwh=10)
    support=CompiledCreditSupport(pr,[0,0],origin,.2);ceiling=refs.mean(axis=0).ravel()
    blocks=[np.flatnonzero(pr.owners==j) for j in range(2)]
    for selected in product(*blocks):
        w=np.zeros(len(pr.starts));w[list(selected)]=1
        profiles=np.stack([(b@w).reshape(2,nt) for b in pr.blocks]);caps,signed=support.evaluate(w,profiles,ceiling)
        for s in range(2):
            a,b=task_maps([0,0],origin,pr.starts[list(selected)],pr.destinations[list(selected)],rt[s],n_sites=2,n_slots=nt,service_mask=pr.service_mask)
            direct=certify_box(a,b,power[s],.2*power[s]);mask=pr.service_mask.ravel()
            assert abs(signed[s]-direct.signed_lower_mwh)<1e-10
            assert np.allclose(caps[s,mask],np.minimum(direct.cell_safe_mw,np.maximum(ceiling-profiles[s].ravel(),0)[mask]))
