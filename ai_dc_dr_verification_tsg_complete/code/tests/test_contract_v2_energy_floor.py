import numpy as np
from aicdr.contract_v2.energy_floor import conserved_energy_cost_floor

def test_energy_floor_below_all_conserved_trajectories():
    rng=np.random.default_rng(89);base=np.array([100.,250.,180.,140.]);cost=np.array([[.11,5.,150.],[.085,1.2,600.],[.1225,1.,335.]])
    floor=conserved_energy_cost_floor(base,15.,cost);a,b,c=cost.T
    assert floor['energy_residual_mwh']<1e-10
    for _ in range(500):
        added=rng.dirichlet(np.ones(4))*60;total=base+added
        lam=(total+(b/(2*a)).sum())/(1/(2*a)).sum();g=(lam[:,None]-b)/(2*a)
        value=float((a*g*g+b*g+c).sum()*.25)
        assert floor['lower_cost_usd']<=value+1e-7

def test_flat_native_load_has_flat_optimal_load():
    ans=conserved_energy_cost_floor(np.full(8,200.),12.,[[.1,2,3],[.2,4,5]])
    assert np.allclose(ans['redistributed_load_mw'],6.)
