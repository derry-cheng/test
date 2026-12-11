#!/usr/bin/env python3
"""Regenerate unavailable DC-control plans; retain the common fixed-site floor.

Fresh plans have new identifiers and are never passed off as recovered bytes.
All selections are frozen before the scoring module reads outcomes.
"""
from common import *
import numpy as np,pandas as pd,time,importlib
from concurrent.futures import ProcessPoolExecutor,as_completed
sys.path[:0]=[str(P/'experiments/revision_20261209'),str(P/'experiments/revision_20261208_r2')]
R=O/'market_recovery';R.mkdir(exist_ok=True)
for name in ['cells','plans','electrical','selected_cells','selection_by_cell','realized','scored_cells']:(R/name).mkdir(exist_ok=True)


def regenerate(spec):
 import matched_market as mod
 mod.O=R
 return mod.cell(spec)


def score(name):
 import score_contracts as mod
 mod.O=R
 return mod.score_cell(name)


def main():
 old=pd.read_csv(P/'results/revision_20261209/market_closure/scored_offers.csv')
 missing=old[old.plan_path.notna() & ~old.plan_path.fillna('').map(lambda x:(P/x).is_file())].copy()
 specs=[(int(r.day),r.regime,r.data_domain,r.service_scope) for r in missing.itertuples()]
 dump(R/'protocol_frozen.json',dict(source_sha256=sha(__file__),unavailable_historical_plans=len(specs),specs=specs,scope='Fresh reruns of missing plans only, existing complete plans kept frozen',common_fixed_incumbent_pool=True,labels_read=False,workers=1,threads_per_worker=1))
 cfg=json.loads((P/'results/revision_20261208_r2/contracts/protocol.json').read_text());dump(R/'protocol.json',cfg)
 todo=[s for s in specs if not (R/'cells'/f'n8_day{s[0]}_{s[1]}_{s[2]}_{s[3]}.json').exists()];done=len(specs)-len(todo)
 with ProcessPoolExecutor(max_workers=1,max_tasks_per_child=1) as ex:
  fs=[ex.submit(regenerate,s) for s in todo]
  for f in as_completed(fs):
   out=f.result();done+=1;print('DC regeneration',done,'/',len(specs),round(done/len(specs)*100,1),'%',out,flush=True)
 core=pd.read_csv(P/'results/revision_20261209/evidence/scored_offers.csv');names=[]
 for day,regime,domain,scope in specs:
  name=f'n8_day{day}_{regime}_{domain}_{scope}.json';fresh=json.loads((R/'cells'/name).read_text())['rows'][0]
  candidates=[]
  if fresh.get('commit_pre') and fresh.get('plan_path') and (P/fresh['plan_path']).is_file():candidates.append(fresh)
  fixed=core[(core.target_jobs==8)&(core.day==day)&core.regime.eq(regime)&core.data_domain.eq(domain)&core.service_scope.eq(scope)&core.method.isin(['JointFixed','PooledFixed'])&core.commit_pre]
  for r in fixed.to_dict('records'):
   # Copy planning fields only: the core file also contains archived outcomes.
   forbidden=['realized','settled','physical_service','risk_loss_upper','scoring','score_status','full_cycle_energy']
   candidates.append({k:v for k,v in r.items() if not any(k.startswith(x) for x in forbidden)})
  if candidates:
   chosen=max(candidates,key=lambda x:float(x.get('minimum_policy_margin_usd',-np.inf)))
   row={**chosen,'method':'DCMarketSpatial','common_fixed_floor_retained':chosen is not fresh,'fresh_missing_plan_rerun':True}
  else:row={**fresh,'fresh_missing_plan_rerun':True}
  dump(R/'selected_cells'/name,dict(rows=[row]));names.append(name)
 import score_contracts as scorer
 for name in names:dump(R/'selection_by_cell'/name,dict(cells={name:sha(R/'selected_cells'/name)},scoring_code_sha256=sha(scorer.__file__),selected_before_label_read=True))
 dump(R/'selection_frozen.json',dict(cells={n:sha(R/'selected_cells'/n) for n in names},labels_read=False,code_sha256=sha(__file__)))
 todo=[n for n in names if not (R/'scored_cells'/n).exists()];done=len(names)-len(todo)
 with ProcessPoolExecutor(max_workers=1,max_tasks_per_child=1) as ex:
  fs=[ex.submit(score,n) for n in todo]
  for f in as_completed(fs):
   out=f.result();done+=1;print('DC scored',done,'/',len(names),round(done/len(names)*100,1),'%',out,flush=True)
 repl=[r for n in names for r in json.loads((R/'scored_cells'/n).read_text())['rows']]
 new=pd.concat([old.drop(missing.index),pd.DataFrame(repl)],ignore_index=True)
 new=new.drop(columns=['electrical_witnesses','policy_family'],errors='ignore');new.to_csv(R/'scored_offers.csv',index=False)
 assert len(new)==520
 nmissing=int((new.commit_pre & ~new.plan_path.fillna('').map(lambda x:(P/x).is_file())).sum())
 dump(R/'manifest.json',dict(conditions=len(new),fresh_reruns=len(specs),unavailable_committed_plans=nmissing,output_sha256=sha(R/'scored_offers.csv'),all_conditions_retained=True))
 print('Market comparison available',len(new),'conditions; unavailable committed plans',nmissing,flush=True)
if __name__=='__main__':
 import argparse
 a=argparse.ArgumentParser();a.add_argument('--after-scaling',action='store_true');args=a.parse_args()
 if args.after_scaling:
  # In-turn resource coordination, never a future-delivery service.
  while not (O/'scaling/all_programs.csv').exists():time.sleep(2)
 main()
