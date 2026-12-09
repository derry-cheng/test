#!/usr/bin/env python3
"""Reconstruct full-job energy directly from identity-linked public telemetry.

The archived candidate census is retained, including every exclusion. Job
identities/times and simultaneous occupancy are independently reconstructed
from the scheduler archive. This is a metering experiment, not observed DR.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,io,zipfile,json,time,hashlib
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.metering_bounds import interval_energy_wh
O=P/'results/revision_20261209/metering';O.mkdir(parents=True,exist_ok=True)
D=P/'data/external/surf_lisa_sample'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def seconds(x):return pd.to_datetime(x,utc=True).astype('datetime64[ns, UTC]').astype('int64').to_numpy()/1e9

def main():
 started=time.perf_counter();archive=P/'data/external/identity_linked_scheduler.zip'
 if not archive.exists():
  with zipfile.ZipFile('/mnt/data/identity-linked-metering-source.zip') as z:archive.write_bytes(z.read('slurm_table_cleaned.zip'))
 census=P/'results/revision_20261208/measured_jobs/job_ledger.csv';old=pd.read_csv(census);nodes=set(old.node)
 protocol=dict(candidate_census_sha256=sha(census),scheduler_zip_sha256=sha(archive),minimum_duration_hours=2,maximum_sampling_gap_seconds=120,interpolation='piecewise linear, including exact scheduler endpoints',reconstruction='last completed hour mean extrapolated across the complete job',single_node=True,concurrent_job_policy='any overlapping different job disqualifies attribution',date_convention='UTC',facility_counterfactual_observed=False,source_sha256=sha(__file__))
 (O/'protocol_frozen.json').write_text(json.dumps(protocol,indent=2))
 with zipfile.ZipFile(archive) as z:
  parts=[]
  for n in z.namelist():
   if n.endswith('.parquet') and '/.' not in n:
    d=pd.read_parquet(io.BytesIO(z.read(n)));parts.append(d[d.node.isin(nodes)])
 sched=pd.concat(parts,ignore_index=True).drop_duplicates(['id','node','start_date','end_date']);sched['start_s']=seconds(sched.start_date);sched['end_s']=seconds(sched.end_date)
 sched=sched[np.isfinite(sched.start_s)&np.isfinite(sched.end_s)&(sched.end_s>sched.start_s)]
 lookup={};occupancy={}
 for node,g in sched.groupby('node'):
  occupancy[node]=(np.sort(g.start_s.to_numpy()),np.sort(g.end_s.to_numpy()))
  for r in g.to_dict('records'):lookup[int(r['id']),node]=(r['start_s'],r['end_s'],int(r['numnodes']),int(r['numcores']),r['state'])
 cols=['node','timestamp','node_power_usage','nvidia_gpu_power_usage_milliwatts_sum','gpu_node']
 power=pd.concat([pd.read_parquet(f,columns=cols) for f in sorted(D.glob('power_shard*.parquet'))],ignore_index=True)
 power['time_s']=seconds(power.timestamp);power=power.sort_values(['node','time_s']).drop_duplicates(['node','time_s'])
 histories={node:(g.time_s.to_numpy(),g.node_power_usage.to_numpy(),g.nvidia_gpu_power_usage_milliwatts_sum.to_numpy()/1000.) for node,g in power.groupby('node')}
 records=[];identity_errors=0
 for r in old.to_dict('records'):
  row={k:r[k] for k in ['job_id','node','start_utc','end_utc','duration_hours','nodes','cores','exclusive','gpu_node','state','boundary']};key=(int(r['job_id']),r['node']);identity=lookup.get(key)
  if identity is None:row.update(eligibility='unmatched_scheduler',reason='identity absent');records.append(row);continue
  left=pd.Timestamp(r['start_utc']).timestamp();right=pd.Timestamp(r['end_utc']).timestamp();identity_ok=abs(identity[0]-left)<1e-6 and abs(identity[1]-right)<1e-6 and identity[2]==r['nodes'] and identity[3]==r['cores']
  row['identity_verified']=identity_ok
  if not identity_ok:identity_errors+=1;row.update(eligibility='identity_mismatch');records.append(row);continue
  if right-left<7200:row.update(eligibility='shorter_than_two_hours');records.append(row);continue
  starts,ends=occupancy[r['node']];concurrent=int(np.searchsorted(starts,right,side='left')-np.searchsorted(ends,left,side='right')-1);row['concurrent_jobs']=concurrent
  if concurrent>0:row.update(eligibility='concurrent_job');records.append(row);continue
  t,pn,pg=histories[r['node']];p=pg if r['boundary']=='gpu' else pn
  if left<t[0] or right>t[-1]:row.update(eligibility='incomplete_coverage',reason='Incomplete endpoint coverage');records.append(row);continue
  a=max(0,int(np.searchsorted(t,left,side='right'))-1);b=min(len(t),int(np.searchsorted(t,right,side='left'))+1);tt=t[a:b];pp=p[a:b]
  if not np.isfinite(pp).all() or np.any(pp<0):row.update(eligibility='invalid_measurement');records.append(row);continue
  gap=float(np.diff(tt).max())
  if gap>120:row.update(eligibility='incomplete_coverage',reason='Sampling gap exceeds frozen coverage rule');records.append(row);continue
  measured=interval_energy_wh(tt,pp,left,right);last=interval_energy_wh(tt,pp,right-3600,right);rec=last*((right-left)/3600);err=rec-measured
  row.update(eligibility='complete',measured_wh=measured,reconstructed_wh=rec,signed_error_wh=err,absolute_error_wh=abs(err),absolute_relative_error=abs(err)/measured if measured>0 else np.nan,event_undermeasurement_wh=max(-err,0),event_overmeasurement_wh=max(err,0),maximum_gap_seconds=gap,samples=len(tt),start_bracket_seconds=left-tt[0],end_bracket_seconds=tt[-1]-right)
  records.append(row)
 frame=pd.DataFrame(records);frame.to_csv(O/'job_ledger.csv',index=False);good=frame[frame.eligibility.eq('complete')];summary=[]
 for (boundary,gpu),g in good.groupby(['boundary','gpu_node']):
  summary.append(dict(boundary=boundary,gpu_node=bool(gpu),jobs=len(g),nodes=int(g.node.nunique()),measured_kwh=float(g.measured_wh.sum()/1000),median_absolute_error_percent=float(100*g.absolute_relative_error.median()),p95_absolute_error_percent=float(100*g.absolute_relative_error.quantile(.95)),energy_weighted_absolute_error_percent=float(100*g.absolute_error_wh.sum()/g.measured_wh.sum()),mean_undermeasurement_wh=float(g.event_undermeasurement_wh.mean()),tail90_undermeasurement_wh=float(np.sort(g.event_undermeasurement_wh)[-int(np.ceil(len(g)*.1)):].mean())))
 pd.DataFrame(summary).to_csv(O/'summary.csv',index=False)
 comparison=good.merge(old[old.eligibility.eq('complete')][['job_id','node','boundary','measured_wh','reconstructed_wh']],on=['job_id','node','boundary'],suffixes=('_recomputed','_archived'))
 comparison.to_csv(O/'reconstruction_parity.csv',index=False)
 result=dict(candidate_records=len(frame),scheduler_rows_on_observed_nodes=len(sched),complete_node_jobs=int((good.boundary=='node').sum()),complete_gpu_jobs=int((good.boundary=='gpu').sum()),identity_mismatches=identity_errors,matched_archived_complete_rows=len(comparison),maximum_measured_parity_wh=float(abs(comparison.measured_wh_recomputed-comparison.measured_wh_archived).max()),maximum_reconstruction_parity_wh=float(abs(comparison.reconstructed_wh_recomputed-comparison.reconstructed_wh_archived).max()),elapsed_seconds=time.perf_counter()-started,source_hashes={str(p.relative_to(P)):sha(p) for p in [archive,census,*sorted(D.glob('power_shard*.parquet'))]})
 (O/'manifest.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
