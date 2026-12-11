#!/usr/bin/env python3
"""Source-equation audit and disclosed native-domain capacity controls."""
from common import *
import numpy as np,pandas as pd,time
from scipy.optimize import linprog
from aicdr.contract_v2.qos_cvar import empirical_cvar,queueing_loss,cvar_workload_headroom
from aicdr.contract_v2.native_capacity import solve_native_capacity
R=O/'native_qos_control';R.mkdir(exist_ok=True);(R/'plans').mkdir(exist_ok=True);(R/'inputs').mkdir(exist_ok=True)

def epigraph_cvar(values,gamma):
 v=np.asarray(values,float);n=len(v);c=np.r_[1.,np.ones(n)/((1-gamma)*n)]
 A=np.c_[-np.ones(n),-np.eye(n)]
 import warnings
 with warnings.catch_warnings():
  warnings.filterwarnings('ignore',message='Unrecognized options detected')
  r=linprog(c,A_ub=A,b_ub=-v,bounds=[(None,None)]+[(0,None)]*n,method='highs',options={'threads':1})
 if not r.success:raise RuntimeError(r.message)
 return float(r.fun)

def main():
 begin=time.perf_counter();rng=np.random.default_rng(2026120905)
 protocol=dict(source_doi='10.1109/TSG.2025.3623107',source_equations={'power':'1','queueing':'9,14','CVaR':'19--21','capacity':'22--23','cost_reference':'24'},
  source_parameters=dict(servers=[100000,80000,60000],pue=[1.2,1.3,1.5],idle_w=200,peak_w=500,kappa=1.1,mu=50,maximum_delay_s=.3,max_utilization=.9,queue_allowance_slots=6,confidence=.95),
  domain='prepositioned data, zero backup storage, continuous aggregate server counts; full 30-hour recovery for 24-hour arrivals',
  input='disclosed deterministic daily request profiles plus fixed Gaussian error samples, not the unavailable source-paper city trace',
  calibration_scenarios=200,evaluation_scenarios=10000,error_scales=[.05,.10,.20],seed=2026120905,
  original_figure_replication=False,shared_task_set_comparison=False,original_credit_f1_changed=False,
  event_start_hours=list(range(0,24,2)),initial_development_event=[16,18],complete_event_census=True,code_sha256=sha(__file__),module_sha256=sha(P/'code/src/aicdr/contract_v2/native_capacity.py'))
 dump(R/'protocol_frozen.json',protocol)
 tests=[]
 for i in range(120):
  n=int(rng.choice([7,8,20,41]));gamma=float(rng.choice([.75,.9,.95]));eps=rng.normal(0,50,n);online=rng.uniform(2,20);nominal=rng.uniform(0,online*50)
  loss=queueing_loss(online,nominal+eps);native=epigraph_cvar(loss,gamma);closed=float(empirical_cvar(loss,gamma));head=cvar_workload_headroom(eps,confidence=gamma)
  affine=float(14*(nominal+head-online*50))
  tests.append(dict(case=i,samples=n,confidence=gamma,epigraph_cvar=native,sorted_cvar=closed,eliminated_loss=affine,epigraph_error=abs(native-closed),affine_error=abs(native-affine)))
 pd.DataFrame(tests).to_csv(R/'source_equation_checks.csv',index=False)
 nr,nt=3,30;cap=np.array([100000,80000,60000.]);pue=np.array([1.2,1.3,1.5]);t=np.arange(24)
 # All profile choices are protocol inputs; evaluation outcomes never select them.
 arrivals=np.zeros((nr,nt))
 for d in range(nr):arrivals[d,:24]=cap[d]*50*(.48+.12*np.sin(2*np.pi*(t-5+2*d)/24)+.04*np.cos(4*np.pi*(t+d)/24))
 ds=dt=arrivals/2;prices=np.tile(np.r_[np.where((t>=16)&(t<20),120.,np.where((t>=8)&(t<16),70.,40.)),np.full(6,40.)],(nr,1));event=np.zeros(nt,bool);event[16:18]=True
 norm=rng.standard_normal((200,nr,nt));evaluation=rng.standard_normal((10000,nr,nt));records=[]
 np.savez_compressed(R/'inputs/frozen_inputs.npz',arrivals_ds=ds,arrivals_dt=dt,prices=prices,event=event,server_capacity=cap,pue=pue,standardized_calibration_errors=norm,standardized_evaluation_errors=evaluation)
 for scale in protocol['error_scales']:
  err=norm*arrivals[None]*scale;test=evaluation*arrivals[None]*scale
  common=dict(server_capacity=cap,pue=pue,prices=prices,event=event)
  ref=solve_native_capacity(ds,dt,err,**common,objective='cost',risk_control=True)
  np.savez_compressed(R/'plans'/f'reference_{scale:g}.npz',power_mw=ref['power_mw'],workload=ref['workload'],online_servers=ref['online_servers'])
  for hour in protocol['event_start_hours']:
   event=np.zeros(nt,bool);event[hour:hour+2]=True;common['event']=event
   for method,risk,spatial in [('QoS-capacity',False,True),('QoS-CVaR-fixed',True,False),('QoS-CVaR-spatial',True,True)]:
    out=solve_native_capacity(ds,dt,err,**common,reference_power=ref['power_mw'],risk_control=risk,spatial=spatial)
    h=queueing_loss(out['online_servers'],out['workload'][None]+test);tail=empirical_cvar(h,.95,axis=0)
    record={k:v for k,v in out.items() if k not in ['workload','online_servers','power_mw','flow','flow_columns']}
    record.update(method=method,event_start_hour=hour,error_scale=scale,evaluation_qos_violation_fraction=float((h>1e-8).mean()),evaluation_maximum_cell_cvar=float(tail.max()),
     complete_cycle_cost_difference_usd=out['energy_cost_usd']-ref['energy_cost_usd'],source='native model audit on disclosed constructed inputs')
    records.append(record);np.savez_compressed(R/'plans'/f'{method}_{scale:g}_event{hour}.npz',power_mw=out['power_mw'],workload=out['workload'],online_servers=out['online_servers'],flow=out['flow'])
    print('NATIVE QoS',scale,method,record['signed_event_reduction_mwh'],record['maximum_primal_residual'],flush=True)
 pd.DataFrame(records).to_csv(R/'native_capacity_results.csv',index=False)
 dump(R/'audit.json',dict(source_equation_trials=len(tests),native_capacity_solves=len(records),native_reference_solves=3,
  maximum_epigraph_difference=max(t['epigraph_error'] for t in tests),maximum_elimination_difference=max(t['affine_error'] for t in tests),
  maximum_primal_residual=max(r['maximum_primal_residual'] for r in records),elapsed_seconds=time.perf_counter()-begin,
  full_published_benchmark_replicated=False,main_shared_task_baseline_replaced=False))
 print(pd.DataFrame(records).to_string(index=False),flush=True)
if __name__=='__main__':main()
