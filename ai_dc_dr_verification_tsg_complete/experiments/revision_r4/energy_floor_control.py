#!/usr/bin/env python3
"""Equal-budget ablation: coupled credit and persistent rows, without the energy floor."""
from common import *
import numpy as np,pandas as pd
import scaling_refinement as base
R=O/'energy_floor_control';R.mkdir(exist_ok=True)
def main():
 specs=[(8,77,'coupled_long_budget'),(32,88,'coupled_long_budget'),(64,88,'coupled_long_budget')]
 dump(R/'protocol_frozen.json',dict(specs=specs,solver_seconds=120,maximum_iterations=60,workers=1,threads=1,credit_radius=.05,energy_floor=False,source_sha256=sha(__file__),comparison='Same inputs, original seed, causal policy, task support and search budget as strengthened energy-floor solves'))
 old=base.solve_redispatch_quote
 def solve(p,oracle,**kw):
  kw.update(time_limit=120.,max_iterations=60,master_backend='persistent',credit_certificate=dict(reference_starts=np.zeros(p.n_jobs,int),reference_sites=origin,relative_radius=.05))
  return old(p,oracle,**kw)
 base.solve_redispatch_quote=solve;base.R=R;rows=[]
 for i,spec in enumerate(specs):
  global origin
  origin=np.load(P/f'results/revision_20261208_r2/contracts/inputs/n{spec[0]}_day{spec[1]}.npz')['origin']
  path=R/f'n{spec[0]}_day{spec[1]}_{spec[2]}.json'
  if not path.exists():print('Equal-budget control',i+1,'/',len(specs),base.run_one(spec),flush=True)
  rows.append({k:v for k,v in json.loads(path.read_text()).items() if k not in ['history','traceback']})
 pd.DataFrame(rows).to_csv(R/'summary.csv',index=False)
 print('Equal-budget controls complete',flush=True)
if __name__=='__main__':main()
