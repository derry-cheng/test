import numpy as np
import pytest

from aicdr.nov29_conditional_queue import ConditionalServiceLaw, queue_profiles
from aicdr.nov29_credit_calibration import fit_credit_overlap
from aicdr.verification_rebuild import credit_metrics


def test_pre_gate_fifo_preserves_submission_order_with_reversed_ids():
    # Job2 was submitted earlier than job1; both wait at the gate. IDs must
    # not replace the submission order when relative release times are negative.
    p=queue_profiles([-5.,-10.],[1,1],[1,2],[False,False],[0,0],[0,0],
                     [[900.,900.]],[[100.,200.]],capacity=1,horizon_slots=2)
    np.testing.assert_allclose(p,[[.0002,.0001]],atol=1e-14)


def test_active_release_couples_pending_load_and_preserves_components():
    p=queue_profiles([0.,0.],[1,1],[1,2],[True,False],[900.,0.],[.0001,0.],
                     [[2700.,900.]],[[0.,200.]],capacity=1,horizon_slots=3,
                     return_components=True)
    np.testing.assert_allclose(p['total'],[[.0001,.0001,.0002]])
    np.testing.assert_allclose(p['carry_in']+p['pending'],p['total'])
    np.testing.assert_allclose(p['pending'],[[0,0,.0002]])


def test_observed_survival_is_respected_when_leaf_needs_ancestor_support():
    x=np.arange(12.)[:,None];duration=np.r_[np.full(6,100.),np.full(6,5000.)]
    model=ConditionalServiceLaw(n_estimators=4,min_samples_leaf=1,max_depth=5).fit(x,duration,np.full(12,100.))
    d,p,a=model.sample([[0.]],np.array([1000.]),32,np.random.default_rng(4))
    assert np.all(d>1000.) and np.all(p==100.)
    assert a['ancestor_backoffs']>0


def test_exact_marginal_curve_integrates_joint_power_and_occupancy():
    model=ConditionalServiceLaw(n_estimators=1,min_samples_leaf=2,max_depth=1).fit(
        [[0.],[1.]],[450.,1350.],[100.,200.])
    curve=model.expected_pending_power_curve([[.5]],horizon_slots=3)
    np.testing.assert_allclose(curve,[[125.,50.,0.]])
    assert np.all(np.diff(curve,axis=1)<=0)


def test_current_feature_whitelist_ignores_future_outcome_columns():
    import importlib.util
    from pathlib import Path
    import pandas as pd
    path=Path(__file__).resolve().parents[1]/'experiments/exp38_conditional_queue/run.py'
    spec=importlib.util.spec_from_file_location('conditional_queue_runner_test',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    meta=pd.DataFrame({'time_submit':[1000.,2000.],'timelimit':[60,120],'requested_gpus':[1,2]},index=[11,12])
    prediction=pd.DataFrame({'predicted_runtime_seconds':[100.,200.],'predicted_energy_mwh':[1e-4,2e-4]},index=meta.index)
    points={name:prediction for name in ('physical','declaration_ridge','extra_trees')}
    before=module.features(meta,points)
    augmented=meta.assign(time_end=[1e9,2e9],actual_energy_mwh=[1e10,2e10],actual_runtime_seconds=[1e7,2e7])
    np.testing.assert_array_equal(before,module.features(augmented,points))


def test_common_meter_credit_is_invariant_to_nonresponsive_background():
    pending=np.array([[[2.,1.]]]);truth_pending=np.array([[[1.5,1.2]]])
    c1=np.array([[[7.,4.]]]);c2=np.array([[[100.,20.]]])
    a=credit_metrics(c1+pending,c1+truth_pending,c1)
    b=credit_metrics(c2+pending,c2+truth_pending,c2)
    for k in ('false_credit_mwh','under_credit_mwh','paid_credit_mwh','f1'):
        assert a[k]==pytest.approx(b[k],abs=1e-12)


def test_credit_fractional_solver_matches_exhaustive_two_weight_search():
    c=np.array([[[[0.,2.],[1.,3.]]],[[[1.,3.],[0.,2.]]]])
    truth=np.array([[[1.2,1.7]],[[1.8,.6]]]);meter=np.full_like(truth,.4)
    fit=fit_credit_overlap(c,truth,meter,total_budget=.2,tail_budget=.3,tail_count=1,time_limit=5)
    assert fit['success']
    scores=[]
    for w in np.linspace(0,1,5001):
        pred=c[...,0]*w+c[...,1]*(1-w);false=np.maximum(np.maximum(pred-meter,0)-np.maximum(truth-meter,0),0).sum(axis=(1,2))*.25
        if false.mean()<=.2+1e-12 and false.max()<=.3+1e-12:scores.append(credit_metrics(pred,truth,meter)['f1'])
    assert fit['calibration_f1']>=max(scores)-1e-6
    assert fit['calibration_mean_false_mwh']<=.2+1e-8
    assert fit['calibration_tail_false_mwh']<=.3+1e-8
    assert fit['maximum_positive_part_error_scaled']<1e-7
    assert fit['maximum_constraint_violation_scaled']<1e-7
    assert all(v['mip_gap']<=1e-8 for v in fit['iterations'])


def test_fractional_solver_does_not_assign_f1_to_zero_service_population():
    with pytest.raises(ValueError,match='positive total reference response'):
        fit_credit_overlap(np.ones((2,1,2,2)),np.ones((2,1,2)),np.ones((2,1,2)))


def test_zero_credit_cells_cannot_create_spurious_overlap():
    c=np.array([[[[0.,0.],[1.,2.]]]])
    truth=np.array([[[2.,1.5]]]);meter=np.array([[[1.,1.]]])
    fit=fit_credit_overlap(c,truth,meter,time_limit=5)
    assert fit['success']
    pred=np.tensordot(c,np.array(fit['weights']),axes=([-1],[0]))
    assert fit['calibration_f1']==pytest.approx(credit_metrics(pred,truth,meter)['f1'],abs=1e-8)
    assert fit['calibration_f1']<1.
