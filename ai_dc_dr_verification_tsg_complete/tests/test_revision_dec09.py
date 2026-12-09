import numpy as np
import pytest
from aicdr.revision.physical_credit import physical_credit_transport,maximal_rectangular_credit
from aicdr.revision.grouped_risk import certify_grouped_paid_risk
from aicdr.revision.causal_ac import transition_residuals

@pytest.mark.parametrize('seed',range(12))
def test_physical_transport_general_event_meter(seed):
 r=np.random.default_rng(seed);bh,b,pm,p=r.uniform(0,4,(4,3,17))
 v=physical_credit_transport(bh,b,pm,p)
 assert v['physical_excess_mwh']<=v['joint_bound_mwh']+1e-12
 assert v['joint_bound_mwh']<=v['component_bound_mwh']+1e-12

def test_event_undermeasurement_is_not_cancelled():
 v=physical_credit_transport([2],[2],[0],[2],dt_hours=1)
 assert v['physical_excess_mwh']==2 and v['event_undermeasurement_mwh']==2

@pytest.mark.parametrize('seed',range(8))
def test_rectangular_credit_is_feasible_and_maximal(seed):
 rng=np.random.default_rng(seed);bl=rng.random(16)*3;bu=bl+rng.random(16);pl=rng.random(16);pu=pl+rng.random(16)
 v=maximal_rectangular_credit(bl,bu,pl,pu)
 np.testing.assert_allclose(v['credit_mw'],np.maximum(bl-pu,0))
 for _ in range(10):
  b=rng.uniform(bl,bu);p=rng.uniform(pl,pu)
  assert np.all(v['credit_mw']<=np.maximum(b-p,0)+1e-12)

def test_procurement_ceiling_and_empty_credit():
 v=maximal_rectangular_credit([4],[5],[1],[2],quantity_mwh=.1)
 assert v['paid_mwh']==pytest.approx(.1)
 assert maximal_rectangular_credit([0],[1],[2],[3])['paid_mwh']==0

@pytest.mark.parametrize('which',range(3))
def test_invalid_physical_rectangle(which):
 args=([2],[1],[0],[1]) if which==0 else ([0],[1],[2],[1]) if which==1 else ([0],[np.nan],[0],[1])
 with pytest.raises(ValueError):maximal_rectangular_credit(*args)

def test_correlated_replicates_do_not_manufacture_sample_size():
 x=np.linspace(.01,.2,100)[:,None,None];a=np.ones_like(x,bool)
 one=certify_grouped_paid_risk(x,a,contract_bound=1)
 many=certify_grouped_paid_risk(np.repeat(x,8,axis=1),np.repeat(a,8,axis=1),contract_bound=1)
 np.testing.assert_allclose(one['mean_upper'],many['mean_upper'])
 np.testing.assert_allclose(one['cvar_upper'],many['cvar_upper'])

def test_missing_admitted_labels_are_conservative():
 x=np.zeros((100,2,1));a=np.ones_like(x,bool)
 full=certify_grouped_paid_risk(x,a,contract_bound=1)
 x[-20:]=np.nan;missing=certify_grouped_paid_risk(x,a,contract_bound=1)
 assert missing['missing_labels'][-1,0]==40
 assert missing['mean_upper'][-1,0]>=full['mean_upper'][-1,0]

def test_empty_admission_has_no_population_certificate():
 result=certify_grouped_paid_risk(np.zeros((3,2,1)),np.zeros((3,2,1)),contract_bound=1)
 assert np.isinf(result['mean_upper']).all()

def test_terminal_transition_remains_checked():
 x=transition_residuals(np.zeros((4,1)),initial_generation_mw=[0],terminal_generation_mw=[2],ramp_up_mw_per_hour=[1],ramp_down_mw_per_hour=[1],dt_hours=1)
 assert x['checked_transitions']==5 and x['terminal_transition_violation_mw']==1

@pytest.mark.parametrize('topology',[-1,1,2,4,5,7,8])
def test_cached_verifier_preserves_original_equations(topology):
 from aicdr.revision.cached_verifier import CachedTrajectoryVerifier
 from aicdr.revision.causal_ac import verify_trajectory
 from pypower.case9 import case9
 from pypower.runpf import runpf
 from pypower.ppoption import ppoption
 from pypower.idx_bus import PD,QD,VM,VA
 from pypower.idx_gen import PG,QG
 from pypower.idx_brch import BR_STATUS
 case=case9()
 if topology>=0:case['branch'][topology,BR_STATUS]=0
 solved,ok=runpf(case,ppoption(VERBOSE=0,OUT_ALL=0,PF_TOL=1e-11));assert ok
 loads=np.tile(np.r_[solved['bus'][:,PD],solved['bus'][:,QD]],(3,1))
 voltage=np.tile(solved['bus'][:,VM]*np.exp(1j*np.deg2rad(solved['bus'][:,VA])),(3,1))
 pg=np.tile(solved['gen'][:,PG],(3,1));qg=np.tile(solved['gen'][:,QG],(3,1))
 limits=dict(initial_generation_mw=pg[0],terminal_generation_mw=pg[-1],ramp_up_mw_per_hour=np.ones(3)*20,ramp_down_mw_per_hour=np.ones(3)*20,dt_hours=.25)
 direct=verify_trajectory(case,loads,voltage,pg,qg,**limits);cached=CachedTrajectoryVerifier()
 reused=cached.verify(case,loads,voltage,pg,qg,**limits)
 for key in direct:np.testing.assert_allclose(reused[key],direct[key],rtol=1e-12,atol=1e-9)
 cached.verify(case,loads,voltage,pg,qg,**limits);assert cached.network_builds==1
 changed=loads.copy();changed[1,0]+=1
 assert not cached.verify(case,changed,voltage,pg,qg,**limits)['certificate_success']
 changed_limits=dict(limits,terminal_generation_mw=pg[-1]+100)
 assert cached.verify(case,loads,voltage,pg,qg,**changed_limits)['terminal_transition_violation_mw']>0

def test_conic_dual_is_recomputed_without_solver():
 from aicdr.revision.ac_relaxation import ACRelaxation
 from aicdr.revision.dual_verifier import verify_conic_cost_dual
 from pypower.case9 import case9
 c=case9();model=ACRelaxation(c,1);loads=np.r_[c['bus'][:,2],c['bus'][:,3]][None]
 cert=model.solve(loads);checked=verify_conic_cost_dual(model,loads,cert.dual)
 assert checked['solver_invoked'] is False
 assert checked['lower_cost_usd']==pytest.approx(cert.lower_cost_usd,abs=1e-7)
 bad=cert.dual.copy()
 block=next(x for x in model.cone_blocks if x[0]=='nonnegative');bad[block[1]]=-1
 with pytest.raises(ArithmeticError):verify_conic_cost_dual(model,loads,bad)

@pytest.mark.parametrize('outcome',['realized_paid_mwh','realized_net_margin_usd','settled','score_status'])
def test_policy_selection_excludes_outcomes(outcome):
 from aicdr.revision.policy_union import select_verified_policy
 rows=[dict(method=x,commit_pre=True,minimum_policy_margin_usd=v,plan_path=x) for x,v in [('a',1.),('b',2.)]]
 rows[0][outcome]=1
 with pytest.raises(ValueError):select_verified_policy(rows,family=['a','b'],output_method='Proposed')
 # The strengthened market closure enforces the same pre-outcome schema.
 import importlib.util
 from pathlib import Path
 path=Path(__file__).resolve().parents[1]/'experiments/revision_20261209/close_market_witnesses.py'
 spec=importlib.util.spec_from_file_location('market_closure_for_test',path)
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 with pytest.raises(ValueError):module.planning_only(rows[0])

def test_policy_selection_matches_inputs_and_retains_witness():
 from aicdr.revision.policy_union import select_verified_policy
 rows=[dict(method=x,commit_pre=True,minimum_policy_margin_usd=v,plan_path=x,input_sha256='same') for x,v in [('a',1.),('b',2.)]]
 result=select_verified_policy(rows,family=['a','b'],output_method='Proposed')
 assert result['plan_path']=='b' and result['minimum_policy_margin_usd']==2 and not result['selection_uses_outcomes']
 rows[0]['input_sha256']='different'
 with pytest.raises(ValueError):select_verified_policy(rows,family=['a','b'],output_method='Proposed')
