#!/usr/bin/env python3
"""Run frozen independent conditions with a hard four-CPU process affinity.

Each fresh child computes planning, a matched control, freezes its finite-family
selection, and evaluates outcomes. All policies and all condition identities
are fixed before any child reads outcomes. Every condition is retained.
"""
from __future__ import annotations
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','HIGHS_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,subprocess,argparse,time
from concurrent.futures import ThreadPoolExecutor,as_completed
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
sys.path[:0]=[str(H),str(P/'code/src')]
O=P/'results/revision_20261208_r2/contracts';B=P/'results/revision_20261208_r2/dc_baseline'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def prepare():
 for out,subdirs in ((O,('cells','inputs','plans','electrical','realized','logs','selected_cells','selection_by_cell','scored_cells')),(B,('cells','plans','electrical'))):
  for s in subdirs:(out/s).mkdir(parents=True,exist_ok=True)
 for v in json.loads((O/'inventory.json').read_text()):
  if v['available']:
   src=P/'results/exp45_unified_contract/inputs'/Path(v['path']).name;dst=P/v['path'];dst.write_bytes(src.read_bytes())
   if sha(dst)!=v['sha256']:raise ValueError('Input digest changed')
 freeze=json.loads((O/'input_freeze.json').read_text())
 for path,digest in freeze['sources'].items():
  if sha(P/path)!=digest:raise ValueError('Frozen algorithm changed '+path)
 for key,path in [('protocol_sha256',O/'protocol.json'),('inventory_sha256',O/'inventory.json'),('fit_sha256',P/'results/exp45_unified_contract/calibration_fits.json')]:
  if sha(path)!=freeze[key]:raise ValueError('Frozen protocol changed')

def one(spec):
 from contract_panel import cell,clean,dump
 from dc_market_baseline import cell as control
 from aicdr.revision.policy_union import select_verified_policy
 from score_contracts import score_cell
 n,day,reg=spec;name=f'n{n}_day{day}_{reg}.json';started=time.monotonic()
 cell(spec);rows=json.loads((O/'cells'/name).read_text())['rows'];extra=[]
 for domain in ('input_transfer','prepositioned'):
  for scope in ('aggregate','site0'):
   for suffix in ('Fixed','Spatial'):
    family=('Joint'+suffix,'Pooled'+suffix)
    extra.append(select_verified_policy([r for r in rows if r['data_domain']==domain and r['service_scope']==scope and r['method'] in family],family=family,output_method='Proposed'+suffix))
 if n==8:
  control((day,reg));extra+=json.loads((B/'cells'/name).read_text())['rows']
 dest=O/'selected_cells'/name;dump(dest,dict(rows=rows+extra,source_cell_sha256=sha(O/'cells'/name)))
 # Local selection record and exact algorithm digest precede every outcome read.
 freeze=dict(cells={name:sha(dest)},selected_before_label_read=True,outcome_labels_read=False,planning_code_sha256=sha(H/'contract_panel.py'),control_code_sha256=sha(H/'dc_market_baseline.py'),scoring_code_sha256=sha(H/'score_contracts.py'),selection_code_sha256=sha(P/'code/src/aicdr/revision/policy_union.py'))
 dump(O/'selection_by_cell'/name,freeze)
 scored=score_cell(name)
 print('completed',spec,scored,'seconds',time.monotonic()-started,flush=True)
 return scored

def job(spec):
 name=f'n{spec[0]}_day{spec[1]}_{spec[2]}';log=P/'reports/revision_20261208_r2/cloud'/f'{name}.log';log.parent.mkdir(parents=True,exist_ok=True)
 with log.open('w') as f:
  cmd=f"import sys;sys.path.insert(0,{str(H)!r});from cloud_shard import one;one({spec!r})"
  done=subprocess.run([sys.executable,'-u','-c',cmd],cwd=P,stdout=f,stderr=subprocess.STDOUT)
 return name,done.returncode

def main(shard,total,workers):
 cpus=sorted(os.sched_getaffinity(0))[:workers];os.sched_setaffinity(0,cpus)
 prepare();inv=json.loads((O/'inventory.json').read_text());cfg=json.loads((O/'protocol.json').read_text());specs=[(v['target_jobs'],v['day'],r) for v in inv for r in cfg['regimes']];own=[s for i,s in enumerate(specs) if i%total==shard]
 print('frozen shard',shard,'/',total,'conditions',len(own),'CPU affinity',cpus,flush=True)
 retry=[]
 with ThreadPoolExecutor(max_workers=workers) as pool:
  jobs={pool.submit(job,s):s for s in own}
  for i,f in enumerate(as_completed(jobs),1):
   name,rc=f.result();print('progress',i,'/',len(own),name,'exit',rc,flush=True)
   if rc:retry.append(jobs[f])
 for s in retry:
  name,rc=job(s)
  if rc:raise RuntimeError('Isolated cell remains unavailable '+name)
 manifest=dict(shard=shard,total_shards=total,conditions=own,workers=workers,cpu_affinity=cpus,all_outcomes_frozen_before_scoring=True,files={})
 for root in (O/'cells',O/'plans',O/'electrical',O/'realized',O/'logs',O/'selected_cells',O/'selection_by_cell',O/'scored_cells',B/'cells',B/'plans',B/'electrical'):
  for f in root.rglob('*'):
   if f.is_file():manifest['files'][str(f.relative_to(P))]=sha(f)
 path=P/'reports/revision_20261208_r2'/f'cloud_shard_{shard}.json';path.write_text(json.dumps(manifest,indent=2)+'\n')
 print('verified output files',len(manifest['files']),flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--shard',type=int,required=True);a.add_argument('--total',type=int,default=4);a.add_argument('--workers',type=int,default=4);v=a.parse_args()
 if not(0<=v.shard<v.total and 1<=v.workers<=4 and v.total*v.workers<=16):raise ValueError('At most sixteen numerical CPUs across the declared shards')
 main(v.shard,v.total,v.workers)
