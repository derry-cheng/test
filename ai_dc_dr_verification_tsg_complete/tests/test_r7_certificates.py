import itertools
import numpy as np
import pytest
from scipy import sparse
from scipy.optimize import linprog
from aicdr.contract_v2.meter_design import design_meters
from aicdr.contract_v2.robust_ac import TaskBoxAC,verify_self_map
from aicdr.contract_v2.fractional_calibration import fit_overlap_cone
from aicdr.contract_v2.functional_calibration import predict_functional


def test_meter_design_matches_exhaustive_minimum():
    H=np.ones((1,3));eps=np.array([.01]);ch=[np.eye(3)[i:i+1] for i in range(3)];e=[np.array([.01]) for _ in ch]
    c=np.array([1.,0.,-1.]);lim=.05
    result=design_meters(np.zeros(3),np.ones(3),H,eps,ch,e,c,[lim])
    brute=[]
    for bits in itertools.product([0,1],repeat=3):
        ids=np.flatnonzero(bits);A=np.vstack([H]+[ch[i] for i in ids]);bb=2*np.r_[eps,*[e[i] for i in ids]]
        sol=linprog(-c,A_ub=np.r_[A,-A],b_ub=np.r_[bb,bb],bounds=[(-1,1)]*3)
        if -sol.fun<=lim+1e-7:brute.append(sum(bits))
    assert result.optimal and result.cost==min(brute)
    assert result.widths[0]<=lim+1e-7


def test_meter_design_does_not_take_outcomes():
    result=design_meters(np.zeros(2),np.ones(2),np.ones((1,2)),np.array([0.]),[np.array([[1.,0.]])],[np.array([0.])],[1.,-1.],[0.])
    assert result.selected.tolist()==[0]


def test_meter_design_rejects_impossible_resolution():
    with pytest.raises(ValueError,match='full channel family'):
        design_meters([0.],[1.],sparse.csr_matrix((0,1)),[],[np.ones((1,1))],[[.1]],[1.],[.01])


def test_rectangular_ac_forms_match_phasors():
    from pypower.case9 import case9
    from pypower.makeYbus import makeYbus
    box=TaskBoxAC(case9());rng=np.random.default_rng(842)
    v=(1+rng.normal(0,.01,9))*np.exp(1j*rng.normal(0,.02,9));v*=np.exp(-1j*np.angle(v[box.ref]));x=np.r_[v.real,v.imag[box.nonref]]
    Y,*_=makeYbus(box.base,box.case['bus'],box.case['branch'])
    assert np.allclose(np.einsum('kij,i,j->k',box.S,x,x),v*(Y@v).conj()*box.base,atol=1e-10)


def test_saved_self_map_detects_bad_radius():
    cert=dict(quadratic=np.array([[[.1]]]),x0=[1.],inverse_jacobian=[[5.]],state_radius=[.1],task_equation=[[1.]],target=[.1],rho=[.001])
    assert verify_self_map(cert)['verified']
    cert['state_radius']=[1e-5]
    assert not verify_self_map(cert)['verified']


def test_fractional_calibration_preserves_budget():
    rng=np.random.default_rng(53);X=rng.uniform(.01,.1,(8,2,4,3));truth=.8*X[...,0]+.2*X[...,1]
    result=fit_overlap_cone(X,truth,.001,.002,knots=1,mass=2.,scale=.05)
    pred=predict_functional(X,result);loss=np.maximum(pred-truth,0).sum((1,2))*.25
    assert loss.mean()<=.001+1e-8 and loss.max()<=.002+1e-8
    assert result['calibration_f1']>.999


def test_persistent_solution_limit_has_valid_bound():
    from aicdr.contract_v2.persistent_master import PersistentMaster
    solver=PersistentMaster();c=np.array([-2.,-3.,-1.]);A=sparse.csr_matrix([[1.,1.,1.]])
    result=solver.solve(c,A,[-np.inf],[2.],[0.]*3,[1.]*3,[1]*3,time_limit=2.,solution_limit=1)
    assert result.mip_dual_bound<=-5.+1e-6
    if result.x is not None:assert float(c@result.x)>=result.mip_dual_bound-1e-6
