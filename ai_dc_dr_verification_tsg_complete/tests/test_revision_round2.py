"""Independent AC parity and chronological-calibration interface checks."""
from pathlib import Path
import sys
import numpy as np
import pytest
P=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(P/'code/src'),str(P/'vendor')]
from aicdr.batched_ac import native_voltage_batch
from aicdr.ac_common_domain import connected_outages
from aicdr.causal_trajectory import SignatureServiceLaw
from pypower.case9 import case9
from pypower.runpf import runpf
from pypower.ppoption import ppoption
from pypower.idx_bus import PD,QD,VM,VA
from pypower.idx_gen import PG
from pypower.idx_brch import BR_STATUS

@pytest.mark.parametrize('topology',[-1,1,2,4,5,7,8])
def test_batched_newton_matches_independent_power_flow(topology):
    base=case9();base['gen']=base['gen'].astype(float)
    if topology>=0:base['branch'][topology,BR_STATUS]=0
    scales=np.array([.5,.7,.8]);pd=scales[:,None]*base['bus'][:,PD];qd=scales[:,None]*base['bus'][:,QD];pg=scales[:,None]*base['gen'][:,PG]
    ans=native_voltage_batch(base,pd,qd,pg,np.ones(3))
    assert ans['converged'].all()
    for i in range(3):
        c={k:(v.copy() if isinstance(v,np.ndarray) else v) for k,v in base.items()};c['bus'][:,PD]=pd[i];c['bus'][:,QD]=qd[i];c['gen'][:,PG]=pg[i]
        r,ok=runpf(c,ppoption(VERBOSE=0,OUT_ALL=0,PF_TOL=1e-10));assert ok
        np.testing.assert_allclose(ans['voltage'][i],r['bus'][:,VM]*np.exp(1j*np.deg2rad(r['bus'][:,VA])),rtol=1e-8,atol=1e-9)
        np.testing.assert_allclose(ans['pg'][i],r['gen'][:,PG],rtol=1e-8,atol=1e-8)

def test_batched_certificate_checks_native_limits():
    b=case9();pd=b['bus'][:,PD][None]*.7;qd=b['bus'][:,QD][None]*.7;pg=b['gen'][:,PG][None]*.7
    a=native_voltage_batch(b,pd,qd,pg,np.array([.01]));assert a['converged'][0];assert not a['certificate_success'][0]

def test_signature_posterior_preserves_pairs_and_survival():
    x=np.zeros((20,10),np.float32);x[:,0]=np.repeat([1,2],10);d=np.arange(1,21)*900.;p=np.arange(1,21)*10.
    law=SignatureServiceLaw(n_estimators=4,min_samples_leaf=2,random_state=8).fit(x,d,p)
    dd,pp,a=law.sample(x[:2],np.array([900.,1800.]),4000,np.random.default_rng(4))
    assert (dd>np.array([900.,1800.])[None]).all();np.testing.assert_allclose(pp,dd/90.)
    c=law.expected_pending_power_curve(x[:1]);assert np.all(np.diff(c,axis=1)<=1e-10)
    d0,p0,_=law.sample(x[:1],np.zeros(1),30000,np.random.default_rng(5));emp=(np.clip((d0[:,0,None]-np.arange(8)*900)/900,0,1)*p0[:,0,None]).mean(axis=0)
    np.testing.assert_allclose(c[0],emp,atol=.8)
