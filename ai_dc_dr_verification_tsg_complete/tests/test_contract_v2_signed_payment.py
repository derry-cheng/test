import numpy as np
import pytest
from aicdr.contract_v2.allocation import allocate_safe_credit

def test_signed_delivery_caps_sum_of_positive_cell_credits():
    out=allocate_safe_credit([4.,4.],[3.,3.],1.,signed_delivery_cap_mwh=.2)
    assert out.paid_mwh==pytest.approx(.2)
    assert out.cell_credit_mw.sum()*.25==pytest.approx(.2)

def test_nonpositive_signed_delivery_cannot_receive_payment():
    out=allocate_safe_credit([4.,4.],[3.,3.],1.,signed_delivery_cap_mwh=-.01)
    assert out.paid_mwh==0.
    assert np.all(out.cell_credit_mw==0.)

def test_nonfinite_signed_bound_rejected():
    with pytest.raises(ValueError):
        allocate_safe_credit([1.],[1.],1.,signed_delivery_cap_mwh=np.nan)
