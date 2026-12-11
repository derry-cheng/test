import itertools
from types import SimpleNamespace
import numpy as np
import pytest
from scipy import sparse
from aicdr.contract_v2.meter_polytope import MeterPolytope,task_age_maps,block_meter_matrix
from aicdr.contract_v2.meter_envelope import split_rank_radius,normalized_profile_score,profile_envelope
from aicdr.contract_v2.qos_cvar import empirical_cvar,queueing_loss,cvar_workload_headroom
from aicdr.contract_v2.credit_hull import clipped_loss_hulls,onehot_row_bounds


def test_measurement_support_residual_corrected_dual_and_energy_coupling():
    # x+y=5 in a physical box; event meter fixes y in [1,2].
    m=MeterPolytope([0,0],[6,6],[[1,1],[0,1]],[5,1],[5,2])
    r=m.minimum([1,0]);assert r.primal==pytest.approx(3.)
    assert 3.-1e-7<=r.lower<=3.
    assert m.verify([1,0],r.dual)==pytest.approx(r.lower,abs=1e-12)
    for x,y in [(3,2),(4,1),(3.5,1.5)]:assert r.lower<=x+1e-9
    with pytest.raises(ValueError):m.verify([1,0],-np.ones_like(r.dual))


def test_meter_conditioning_is_monotone_on_shared_feasible_set():
    old=MeterPolytope([0,0],[6,6],[[1,1]],[5],[5])
    new=MeterPolytope([0,0],[6,6],[[1,1],[0,1]],[5,1],[5,2])
    for c in [[1,0],[1,-1],[2,3],[-1,4]]:
        assert new.minimum(c).lower>=old.minimum(c).lower-1e-7


def test_empty_meter_intersection_does_not_silently_expand_box():
    m=MeterPolytope([0],[1],[[1]],[2],[3])
    with pytest.raises(RuntimeError):m.minimum([1])


def test_counterfactual_observability_and_nullspace_ambiguity():
    # Total-only meter identifies the sum, not either individual task.
    m=MeterPolytope([0,0],[10,10],[[1,1]],[5],[5])
    assert m.minimum([1,1]).primal==pytest.approx(5.)
    assert m.minimum([1,0]).primal==pytest.approx(0.)
    assert -m.minimum([-1,0]).primal==pytest.approx(5.)
    identified=MeterPolytope([0,0],[10,10],[[1,1],[1,0]],[5,2],[5,2])
    assert identified.minimum([1,-1]).primal==pytest.approx(-1.)


def test_age_maps_preserve_full_job_energy_and_meter_block_means():
    a,z=task_age_maps([2,3],[0,1],[1,1],[0,0],[2,0],2,4)
    w=np.arange(1,6.)
    assert (a@w).sum()==pytest.approx(w.sum())
    assert (z@w).sum()==pytest.approx(w.sum())
    b=block_meter_matrix(2,4,2)
    assert b.shape==(4,8)
    np.testing.assert_allclose(b@np.arange(8.),[.5,2.5,4.5,6.5])
    with pytest.raises(ValueError):task_age_maps([3],[0],[1],[0],[2],2,4)


def test_split_rank_preserves_infinite_sample_size_limit():
    assert np.isinf(split_rank_radius(np.arange(10.),.05)['radius'])
    f=split_rank_radius(np.arange(10.),.1)
    assert f['rank']==10 and f['radius']==9.
    with pytest.raises(ValueError):split_rank_radius([], .1)


def test_profile_score_and_envelope_exact_cover():
    y=np.array([2.,6.,3.]);c=np.array([4.,4.,4.]);s=normalized_profile_score(y,c)
    lo,hi=profile_envelope(c,s['two_sided_score'],s['scale_w'])
    assert np.all(lo<=y) and np.all(y<=hi)
    assert s['two_sided_score']==pytest.approx(.5)


@pytest.mark.parametrize('gamma',[0.,.5,.75,.9,.95])
def test_native_cvar_affine_elimination(gamma):
    from scipy.optimize import linprog
    errors=np.array([-9.,-2.,1.,2.,8.,20.,25.]);loss=queueing_loss(10,460+errors)
    n=len(loss);fit=linprog(np.r_[1.,np.full(n,1/((1-gamma)*n))],A_ub=np.c_[-np.ones(n),-np.eye(n)],b_ub=-loss,bounds=[(None,None)]+[(0,None)]*n,method='highs')
    assert fit.success
    expected=float(14*(460+cvar_workload_headroom(errors,confidence=gamma)-500))
    assert float(empirical_cvar(loss,gamma))==pytest.approx(fit.fun,abs=1e-9)
    assert expected==pytest.approx(fit.fun,abs=1e-9)


def test_cvar_fractional_tail_not_rounded_top_k():
    assert empirical_cvar([1.,2.,3.,10.],.625)==pytest.approx((10+.5*3)/1.5)


def test_credit_hull_lines_valid_everywhere_in_exact_domain():
    rng=np.random.default_rng(19)
    for _ in range(200):
        a=float(rng.uniform(0,8));cap=float(rng.uniform(0,a));lo=float(rng.uniform(0,3));hi=lo+float(rng.uniform(.01,10))
        lower,upper=clipped_loss_hulls(a,cap,lo,hi);x=np.linspace(lo,hi,401);y=np.minimum(cap,np.maximum(a-x,0))
        for slope,intercept in lower:assert np.max(slope*x+intercept-y)<1e-9
        for slope,intercept in upper:assert np.max(y-slope*x-intercept)<1e-9


def test_onehot_fractional_resource_bound_contains_every_feasible_assignment():
    rng=np.random.default_rng(91);owners=np.repeat(np.arange(5),3);gpus=np.array([1,2,4,1,2]);capacity=6
    for _ in range(20):
        row=rng.uniform(0,10,15)*(rng.random(15)<.6)
        low,high=onehot_row_bounds(sparse.csr_matrix(row[None]),owners,5,gpus,capacity)
        for selection in itertools.product(range(3),repeat=5):
            idx=3*np.arange(5)+selection
            active=row[idx]>0
            if gpus[active].sum()<=capacity:
                value=row[idx].sum();assert low-1e-8<=value<=high+1e-8


def test_phase_one_cut_never_excludes_a_valid_chronological_profile():
    from aicdr.contract_v2.network_separation import TemporalFeasibilitySeparator
    gen=np.zeros((1,10));gen[0,8]=10
    source=SimpleNamespace(n_slots=2,n_sites=1,site_buses=np.array([1]),base_load=np.array([[0.,0.],[1.,1.]]))
    system=SimpleNamespace(bus=np.zeros((2,1)),gen=gen)
    oracle=SimpleNamespace(source=source,system=system,a=np.array([1.]),factors=np.array([[0.,-1.]]),cg=np.array([[1.],[0.]]),rating=np.array([5.]),
        generation_rows=lambda nt:(sparse.csr_matrix([[1.,0.],[0.,1.],[-1.,1.]]),np.array([0.,0.,-2.]),np.array([4.,4.,2.])))
    sep=TemporalFeasibilitySeparator(oracle)
    assert sep.check(np.array([[1.,1.]]))['feasible']
    anchor=np.array([[10.,0.]]);bad=sep.check(anchor);assert not bad['feasible'] and bad['dual_lower']>0
    for a,b in itertools.product(np.linspace(0,3,7),repeat=2):
        if abs(a-b)<=2:
            point=np.array([[a,b]]);assert sep.check(point)['feasible']
            support=bad['dual_lower']+np.sum(bad['gradient']*(point-anchor))
            assert support<=1e-7


def test_psd_svec_isometry_and_projected_dual():
    from aicdr.revision.ac_relaxation import smat_upper,svec_upper,project_psd_triangle
    rng=np.random.default_rng(27);a=rng.normal(size=(6,6));a=(a+a.T)/2;b=rng.normal(size=(6,6));b=(b+b.T)/2
    np.testing.assert_allclose(smat_upper(svec_upper(a)),a,atol=1e-14)
    assert svec_upper(a)@svec_upper(b)==pytest.approx(float(np.trace(a@b)))
    assert np.linalg.eigvalsh(smat_upper(project_psd_triangle(svec_upper(a)))).min()>=-1e-12


def test_chordal_cost_certificate_below_independent_feasible_ac_cost():
    from aicdr.revision.ac_relaxation import ACRelaxation
    from aicdr.revision.native_ac import NativeACPolicy
    from aicdr.revision.dual_verifier import verify_conic_cost_dual
    from pypower.case9 import case9
    case=case9();loads=np.r_[case['bus'][:,2],case['bus'][:,3]][None]
    model=ACRelaxation(case,1,voltage_relaxation='chordal');cert=model.solve(loads)
    policy=NativeACPolicy(case,loads[0]);metrics,w=policy.solve()
    assert metrics['certificate_success']
    a,b,c=case['gencost'][:,4:7].T;upper=float((a*w['pg']**2+b*w['pg']+c).sum()*.25)
    assert cert.lower_cost_usd<=upper+1e-5
    independently=verify_conic_cost_dual(model,loads,cert.dual)
    assert independently['lower_cost_usd']==pytest.approx(cert.lower_cost_usd,abs=1e-9)
    bad=cert.dual.copy()
    for kind,start,size in model.cone_blocks:
        if kind=='psd':bad[start:start+size]=0;bad[start]=-1.;break
    with pytest.raises(ArithmeticError):verify_conic_cost_dual(model,loads,bad)


def test_functional_credit_calibration_respects_original_risk_constraints():
    from aicdr.contract_v2.functional_calibration import fit_functional_credit,predict_functional
    pending=np.array([[[[0.,1.],[0.,2.]]],[[[0.,2.],[0.,1.]]],[[[0.,1.],[0.,1.]]]])
    truth=pending[:,:,:,1]
    f=fit_functional_credit(pending,truth,0.,0.,knots=1,ridge=0)
    pred=predict_functional(pending,f)
    assert np.maximum(pred-truth,0).sum()<1e-6
    assert f['maximum_violation_mwh']<1e-8

@pytest.mark.parametrize('separated',[False,True])
def test_strengthened_quote_matches_tiny_exact_domain(separated):
    from test_revision_dec01 import tiny
    from aicdr.certified_dispatch_contract import solve_redispatch_quote
    p,o=tiny()
    base,w=solve_redispatch_quote(p,o,time_limit=20,absolute_gap=1e-6,relative_gap=1e-7)
    assert w is not None
    p2,o2=tiny()
    got,v=solve_redispatch_quote(p2,o2,time_limit=20,absolute_gap=1e-6,relative_gap=1e-7,
        incumbent_witness=w,credit_hull=True,
        network_formulation='separated' if separated else 'explicit')
    assert v is not None
    assert got['seed_accepted']
    assert got['objective_upper']+2e-5>=base['objective_lower']
    assert v['quantity_mwh']==pytest.approx(w['quantity_mwh'],abs=2e-5)
