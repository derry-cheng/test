#!/usr/bin/env python3
"""Matched actual-task master solves; screening, oracle, and gap costs stay visible."""
from common import *
import numpy as np,pandas as pd,time,traceback
from concurrent.futures import ProcessPoolExecutor,as_completed
from aicdr.nov29_value_contract import compile_schedule
from aicdr.nov29_contract import accuracy_domain_certificate
from aicdr.certified_dispatch_contract import solve_redispatch_quote
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from network import FrozenNetwork
R=O/'scaling';R.mkdir(exist_ok=True)


def run_one(spec):
 target,day,variant=spec;tag=f'n{target}_day{day}_{variant}';start=time.perf_counter()
 z=dict(np.load(P/f'results/revision_20261208_r2/contracts/inputs/n{target}_day{day}.npz'))
 n=len(z['origin']);nt=len(z['event']);scale=80000/target
 result=dict(target_jobs=target,actual_jobs=n,day=day,variant=variant,regime='nominal',domain='prepositioned',scope='aggregate',independent_jobs=n,replication_factor=scale,concurrent_workers=int(os.environ.get('R4_WORKERS','1')))
 fit=json.loads((P/'results/exp45_unified_contract/calibration_fits.json').read_text())[str(target)]
 old=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
 cap=np.maximum(1,np.ceil(np.bincount(z['origin'],weights=z['requested_gpus'],minlength=4)*1.5))
 anchor=float(z['anchor'][:,z['event']].sum()*.25);estimate=z['baseline_Joint']
 result.update(accuracy_domain_certificate(z['reference_profiles'],z['event'],fit['accuracy_budget_mw2'],estimate))
 seedpath=P/f'results/revision_20261208_r2/contracts/plans/n{target}_day{day}_nominal_prepositioned_aggregate_JointSpatial.npz'
 seed=dict(np.load(seedpath)) if seedpath.exists() else None
 try:
  t=time.perf_counter();net=FrozenNetwork(z['event'],branch_rating_factor=1.)
  oracle=CertifiedACContractOracle(net,z['reference_profiles'],topologies=[-1,1,2,4,5,7,8],power_factor=.95,ramp_fraction_per_slot=.12,energy_cost_floor=True,voltage_relaxation="chordal" if (variant.startswith("chordal_") or variant=="hull_chordal") else "soc")
  result['reference_initialization_seconds']=time.perf_counter()-t
  t=time.perf_counter();program=compile_schedule(np.zeros(n,int),z['deadline'],z['runtime'],z['origin'],z['requested_gpus'],z['power'],np.zeros((4,nt)),cap,reservation_runtime_slots=z['reservation'],transfer_delay_slots=np.zeros((4,4),int),transfer_size_mib=np.zeros(n),link_capacity_mib=np.full((4,4),old['link_mib_per_slot']),power_capacity_mw=cap*.0003*scale,baseline_scenarios_mw=z['reference_profiles'],estimated_baseline_mw=estimate,event_mask=z['event'],participating_sites=np.ones(4,bool),mean_false_credit_budget_mwh=fit['mean_rate']*anchor,tail_false_credit_budget_mwh=fit['tail_rate']*anchor,tail_level=.75,waiting_cost_per_gpu_slot=old['waiting_cost_per_native_gpu_slot_usd']*scale,migration_cost_per_mib=old['migration_cost_per_mib_usd']*scale)
  result['compilation_seconds']=time.perf_counter()-t
  credit=dict(reference_starts=np.zeros(n,int),reference_sites=z['origin'],relative_radius=.05)
  info,witness=solve_redispatch_quote(program,oracle,price=10.,time_limit=float(os.environ.get('R7_SOLVE_SECONDS','60')),max_iterations=100,fixed_quantity=.01,maximize_margin=True,minimum_margin=1e-5,incumbent_witness=seed,master_backend='persistent',credit_certificate=credit,cost_cut_mode='topology_interval' if variant in ['interval_cuts','separated_interval'] else 'aggregate',master_slice_seconds=10. if variant in ['interval_cuts','aggregate_sliced','enumerated_slice'] else None,network_formulation='separated' if variant in ['network_separated','separated_interval','chordal_separated','hull_separated','hull_chordal','enumerated','enumerated_hull','enumerated_slice'] else 'explicit',credit_hull=variant.startswith('hull_') or variant=='enumerated_hull',master_solution_limit=1 if variant in ['enumerated','enumerated_hull'] else None,exclude_verified_assignments=variant in ['enumerated','enumerated_hull','enumerated_slice'])
  result.update({k:v for k,v in info.items() if k not in ['history','guarantee']});result['history']=info['history'];result['commit_pre']=bool(witness is not None and result['frozen_baseline_accuracy_pass'])
  if witness is not None:
   (R/'plans').mkdir(exist_ok=True);np.savez_compressed(R/'plans'/f'{tag}.npz',**z,estimated_baseline=estimate,gpu_capacity=cap,participants=np.ones(4,bool),**witness)
   result['plan_path']=str((R/'plans'/f'{tag}.npz').relative_to(P));result['plan_sha256']=sha(P/result['plan_path'])
   result['relative_gap_upper']=None if info['objective_upper'] is None else info['absolute_gap']/max(1e-10,abs(info['objective_upper']))
   (R/'electrical').mkdir(exist_ok=True)
   for s,profile in enumerate(witness['returned_profiles_mw']):
    value=oracle.scenario_trajectory(profile,s);arrays={}
    for topology,record in value['ac_paths'].items():
     pre='intact' if topology==-1 else f'outage{topology}'
     arrays.update({f'{pre}_{k}':np.asarray(v) for k,v in record['witness'].items()})
     for field in ['loads','initial','terminal','ramp_rates']:arrays[f'{pre}_{field}']=record[field]
    np.savez_compressed(R/'electrical'/f'{tag}_s{s}.npz',**arrays)
  result.update(status_scope='actual MILP solve; no accuracy pre-screen shortcut',ac_calls=oracle.ac_calls,soc_calls=oracle.soc_calls,ac_seconds=oracle.ac_seconds,soc_seconds=oracle.soc_seconds)
 except Exception as exc:
  result.update(feasible=False,commit_pre=False,exception=type(exc).__name__+': '+str(exc),traceback=traceback.format_exc())
 result['end_to_end_seconds']=time.perf_counter()-start;dump(R/f'{tag}.json',result)
 return tag,result.get('feasible'),result.get('objective_lower'),result.get('objective_upper'),result['end_to_end_seconds']


def main():
 import argparse
 ap=argparse.ArgumentParser();ap.add_argument('--targets',default='8,32,64');ap.add_argument('--variants',default='network_separated,enumerated,enumerated_hull');ap.add_argument('--workers',type=int,default=1);ap.add_argument('--output-root',default='scaling');args=ap.parse_args()
 global R
 R=O/args.output_root;R.mkdir(exist_ok=True)
 if not 1<=args.workers<=2:raise ValueError('This memory-bounded experiment permits one or two workers')
 os.environ['R4_WORKERS']=str(args.workers)
 specs=[(n,77 if n==8 else 88,v) for n in map(int,args.targets.split(',')) for v in args.variants.split(',')]
 protocol=dict(specs=specs,workers=args.workers,threads_per_worker=1,solver_seconds=float(os.environ.get('R7_SOLVE_SECONDS','60')),max_iterations=100,master_slice_seconds=10,all_instances_solved=True,outcomes_read=False,source_sha256=sha(__file__),solver_sha256=sha(P/'code/src/aicdr/certified_dispatch_contract.py'))
 dump(R/'protocol_frozen.json',protocol)
 todo=[spec for spec in specs if not (R/f'n{spec[0]}_day{spec[1]}_{spec[2]}.json').exists()]
 if args.workers==1:
  for i,spec in enumerate(todo):
   print('NEW SOLVE',spec,flush=True);print(run_one(spec),flush=True)
   print('CUT BENCHMARK',i+1,'/',len(specs),flush=True)
 else:
  import multiprocessing
  with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('fork')) as pool:
   futures=[pool.submit(run_one,spec) for spec in todo]
   for i,future in enumerate(as_completed(futures)):
    print(future.result(),flush=True);print('CUT BENCHMARK',i+1,'/',len(specs),flush=True)
 records=[json.loads((R/f'n{s[0]}_day{s[1]}_{s[2]}.json').read_text()) for s in specs]
 pd.DataFrame([{k:v for k,v in r.items() if k not in ('history','traceback')} for r in records]).to_csv(R/'summary.csv',index=False)
if __name__=='__main__':main()
