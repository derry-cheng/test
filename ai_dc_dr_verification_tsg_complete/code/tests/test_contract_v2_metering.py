import numpy as np
import pytest
from aicdr.contract_v2.metering import interval_profile_w

def test_partial_final_bin_and_energy_conservation():
    t=np.arange(0,1901,100.);p=np.full(len(t),100.)
    power,e=interval_profile_w(t,p,0,1000)
    np.testing.assert_allclose(power,[100,100/9])
    assert e.sum()==pytest.approx(100*1000/3600)

def test_exact_integral_linear_power_and_arbitrary_endpoints():
    t=np.arange(0,3001,60.);p=50+.1*t
    v,e=interval_profile_w(t,p,17,2705)
    expected=(50*(2705-17)+.05*(2705**2-17**2))/3600
    assert e.sum()==pytest.approx(expected,abs=1e-10)
    assert np.all(v>=0)

def test_no_gap_filling_or_extrapolation():
    with pytest.raises(ValueError):interval_profile_w([0,150,300],[1,1,1],0,300)
    with pytest.raises(ValueError):interval_profile_w([0,60,120],[1,1,1],0,150)


def test_age_map_preserves_energy_peak_and_shared_error():
    from aicdr.contract_v2.physical import task_age_maps,certify_box
    a,b,offsets=task_age_maps([0],[0],[1],[1],[3],n_sites=2,n_slots=4)
    p=np.array([1.,4.,2.]);r=np.array([.1,.2,.1])
    assert np.array_equal(offsets,[0,3])
    assert (a@p).max()==(b@p).max()==4
    assert (a@p).sum()==(b@p).sum()==7
    full=certify_box(a,b,p,r)
    assert full.signed_lower_mwh==0
