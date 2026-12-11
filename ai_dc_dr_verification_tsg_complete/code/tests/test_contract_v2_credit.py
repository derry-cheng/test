import itertools
import numpy as np
import pytest
from scipy import sparse
from aicdr.contract_v2 import task_maps,certify_box,largest_quote,allocate_safe_credit,allocate_scenario_credit


def test_task_box_support_matches_exhaustive_vertices():
    rng=np.random.default_rng(72)
    for _ in range(30):
        a=rng.integers(0,2,(7,5));b=rng.integers(0,2,(7,5));p=rng.uniform(.1,1,5);rad=.25*p
        e=certify_box(a,b,p,rad)
        values=np.stack([(a-b)@(p+rad*np.array(v)) for v in itertools.product([-1,1],repeat=5)])
        np.testing.assert_allclose(e.cell_lower_mw,values.min(axis=0),atol=1e-13)
        assert abs(e.signed_lower_mwh-values.sum(axis=1).min()*.25)<1e-12
        assert np.all(e.cell_safe_mw>=e.independent_safe_mw-1e-13)
        for r in values: assert np.all(e.cell_safe_mw<=np.maximum(r,0)+1e-12)


def test_common_tasks_cancel_exactly():
    a=np.array([[1,1],[1,0]],float);b=np.array([[1,0],[1,0]],float)
    e=certify_box(a,b,[5,1],[4,.1])
    np.testing.assert_allclose(e.cell_safe_mw,[.9,0])
    np.testing.assert_allclose(e.independent_safe_mw,[0,0])
    assert e.common_error_saved_mwh==4


def test_task_execution_map_does_not_clip_incomplete_recovery():
    with pytest.raises(ValueError):task_maps([0],[0],[3],[1],[3],n_sites=2,n_slots=5)
    a,b=task_maps([0],[0],[2],[1],[3],n_sites=2,n_slots=5)
    assert a.sum()==b.sum()==3


def test_maximum_quote_combines_credit_delivery_and_cost():
    e=certify_box([[1,0],[0,1]],[[0,0],[0,0]],[2,2],[.2,.2])
    assert largest_quote(e,[2,2],4,10)==pytest.approx(.4)
    assert largest_quote(e,[2,2],100,10)==pytest.approx(.9)
    a=allocate_safe_credit([2,2],e.cell_safe_mw,.4)
    assert a.paid_mwh==pytest.approx(.4)
    assert np.all(a.cell_credit_mw<=e.cell_safe_mw)


def test_zero_quantity_and_no_supported_cells():
    a=allocate_safe_credit([1,2],[0,0],1)
    assert a.paid_mwh==0 and not a.cell_credit_mw.any()
    with pytest.raises(ValueError):allocate_safe_credit([1],[-1],1)
    with pytest.raises(ValueError):certify_box([[1]],[[0]],[1],[2])


def test_joint_risk_lp_exact_and_not_proportional():
    # Most predicted credit is unsupported; uniform splitting would waste budget.
    out=allocate_scenario_credit([9.,1.],[[0.,1.],[0.,1.]],.25,0,0)
    np.testing.assert_allclose(out.cell_credit_mw,[0.,1.],atol=1e-9)
    assert out.paid_mwh==pytest.approx(.25)
    assert out.maximum_constraint_violation<1e-9


def test_scenario_risk_lp_reserves_meter_error():
    a=allocate_scenario_credit([2.,2.],[[0.,1.],[1.,0.]],1,.2,.3,tail_level=.5,physical_reserve_mwh=[.1,.1])
    assert a.scenario_excess_mwh.mean()<=.2+1e-8
    assert a.scenario_excess_mwh.max()<=.3+1e-8
    with pytest.raises(RuntimeError):allocate_scenario_credit([1],[[1]],1,0,0,physical_reserve_mwh=[.1])


def test_exact_forecast_objectives_obey_same_risk_rows():
    from aicdr.contract_v2.forecast import fit_credit_objective
    c=np.array([[[0.,1.,2.]],[[0.,1.,2.]],[[0.,1.,2.]]]);y=np.ones((3,1));m=np.zeros_like(y)
    for objective in ('absolute','fractional'):
        r=fit_credit_objective(c,y,m,0.,0.,objective=objective)
        assert r['calibration_credit_f1']>1-1e-8
        assert r['maximum_violation_mwh']<1e-9
