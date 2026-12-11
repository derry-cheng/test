#!/usr/bin/env python3
"""Preregistered longer exact solves with a conserved-energy cost floor."""
from common import *
import numpy as np,pandas as pd,time
import scaling_refinement as base
R=O/'energy_floor';R.mkdir(exist_ok=True)

def main():
 specs=[(8,77,'coupled_energy_floor'),(32,88,'coupled_energy_floor'),(64,88,'coupled_energy_floor')]
 dump(R/'protocol_frozen.json',dict(specs=specs,workers=1,threads=1,solver_seconds=120,maximum_iterations=60,credit_radius=.05,selection='day77 retained workload illustration, day88 originally audited largest feasible task sets',all_results_retained=True,source_sha256=sha(__file__),oracle_sha256=sha(P/'code/src/aicdr/revision/certified_ac_contract.py')))
 old_oracle=base.CertifiedACContractOracle;old_solve=base.solve_redispatch_quote
 def strengthened(*args,**kw):
  kw['energy_cost_floor']=True
  return old_oracle(*args,**kw)
 def solve(p,oracle,**kw):
  kw.update(time_limit=120.,max_iterations=60,master_backend='persistent',credit_certificate=dict(reference_starts=np.zeros(p.n_jobs,int),reference_sites=current_origin,relative_radius=.05))
  info,w=old_solve(p,oracle,**kw)
  info['global_cost_floors']=oracle.scenario_cost_floors.tolist()
  info['old_loose_floor']=-max(v['lower'] for paths in oracle.reference_paths for v in paths.values())
  info['floor_improvement_usd']=float(oracle.scenario_cost_floors.min()-info['old_loose_floor'])
  return info,w
 base.CertifiedACContractOracle=strengthened;base.solve_redispatch_quote=solve;base.R=R
 rows=[]
 for i,spec in enumerate(specs):
  global current_origin
  current_origin=np.load(P/f'results/revision_20261208_r2/contracts/inputs/n{spec[0]}_day{spec[1]}.npz')['origin']
  path=R/f'n{spec[0]}_day{spec[1]}_{spec[2]}.json'
  if not path.exists():print('energy floor',i+1,'/',len(specs),base.run_one(spec),flush=True)
  rows.append({k:v for k,v in json.loads(path.read_text()).items() if k not in ['history','traceback']})
 pd.DataFrame(rows).to_csv(R/'summary.csv',index=False);print(pd.DataFrame(rows)[['actual_jobs','feasible','commit_pre','objective_lower','objective_upper','relative_gap_upper','floor_improvement_usd']].to_string(index=False),flush=True)
if __name__=='__main__':
 import argparse
 a=argparse.ArgumentParser();a.add_argument('--after-market',action='store_true');arg=a.parse_args()
 if arg.after_market:
  while not (O/'market_recovery/manifest.json').exists():time.sleep(2)
 main()
