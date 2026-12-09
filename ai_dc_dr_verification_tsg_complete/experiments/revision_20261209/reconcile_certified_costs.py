#!/usr/bin/env python3
"""Bind fresh conic lower bounds, full AC paths, and all realized payments."""
from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];R=P/'results/revision_20261209'
def main():
 paths=R/'evidence/electrical_verification.csv';bounds=R/'conic_certificates/trajectory_cost_bounds.csv';offers=R/'evidence/scored_offers.csv'
 a=pd.read_csv(paths);b=pd.read_csv(bounds)
 lookup=a[['path','topology','trajectory_sha256']].merge(b[['trajectory_sha256','reference_cost_lower_usd','feasible_policy_cost_usd']],on='trajectory_sha256',validate='many_to_one').set_index(['path','topology'])
 rows=[];boundary_cache={};maximum_boundary_difference=0.
 for r in pd.read_csv(offers).itertuples():
  if getattr(r,'realized_electrical_pass',False)!=True:continue
  savings=[]
  for k in (-1,1,2,4,5,7,8):
   reference=lookup.loc[r.realized_reference_ac_path,k];event=lookup.loc[r.realized_ac_path,k]
   # This explicitly reproduces the 1e-6 USD reserve in the frozen oracle.
   savings.append(reference.reference_cost_lower_usd-event.feasible_policy_cost_usd-1e-6)
  pair=(r.realized_reference_ac_path,r.realized_ac_path)
  if pair not in boundary_cache:
   error=0.
   with np.load(P/pair[0]) as reference,np.load(P/pair[1]) as event:
    for topology in (-1,1,2,4,5,7,8):
     prefix='intact' if topology==-1 else f'outage{topology}'
     for field in ('initial','terminal','ramp_rates'):
      error=max(error,float(abs(reference[prefix+'_'+field]-event[prefix+'_'+field]).max()))
   boundary_cache[pair]=error
  maximum_boundary_difference=max(maximum_boundary_difference,boundary_cache[pair])
  if maximum_boundary_difference>1e-10:raise ArithmeticError('Reference/event boundary states or ramp obligations differ')
  saving=float(min(savings));net=saving-r.resource_cost_usd-10*r.realized_paid_mwh
  rows.append(dict(source_cell=r.source_cell,method=r.method,regenerated_saving_usd=saving,saved_saving_usd=r.realized_conservative_ac_saving_usd,saving_difference_usd=saving-r.realized_conservative_ac_saving_usd,regenerated_net_margin_usd=net,saved_net_margin_usd=r.realized_net_margin_usd,margin_difference_usd=net-r.realized_net_margin_usd,settled=bool(r.settled)))
 result=pd.DataFrame(rows);tol=2e-5
 if result[['saving_difference_usd','margin_difference_usd']].abs().to_numpy().max()>tol:raise ArithmeticError('Fresh independent dual and payment reconstruction disagree')
 if (result.loc[result.settled,'regenerated_net_margin_usd']<=0).any():raise ArithmeticError('A settled offer lacks positive independently certified value')
 result.to_csv(R/'evidence/fresh_dual_margin_reconciliation.csv',index=False)
 manifest=dict(comparisons=len(result),maximum_reference_event_boundary_difference_mw=maximum_boundary_difference,topologies_per_comparison=7,largest_saving_difference_usd=float(result.saving_difference_usd.abs().max()),largest_net_margin_difference_usd=float(result.margin_difference_usd.abs().max()),comparison_tolerance_usd=tol,oracle_reserve_usd=1e-6,all_settled_margins_positive=True,sources={str(f.relative_to(P)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [paths,bounds,offers,Path(__file__)]})
 (R/'evidence/fresh_dual_margin_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
