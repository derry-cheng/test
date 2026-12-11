#!/usr/bin/env python3
"""Rebuild all complete jobs and freeze a chronological meter-envelope audit."""
from common import *
import numpy as np,pandas as pd,time
from aicdr.contract_v2.metering import interval_profile_w
from aicdr.metering_bounds import interval_energy_wh
from aicdr.contract_v2.meter_envelope import split_rank_radius,normalized_profile_score,profile_envelope
R=O/'meter_envelopes';R.mkdir(exist_ok=True);(R/'profiles').mkdir(exist_ok=True)

def main():
 begin=time.perf_counter();source=P/'results/revision_20261209/metering/job_ledger.csv'
 good=pd.read_csv(source).query("eligibility == 'complete'").copy()
 shards=sorted((P/'data/external/surf_lisa_sample').glob('power_shard*.parquet'))
 protocol=dict(ledger_sha256=sha(source),source_files={str(f.relative_to(P)):sha(f) for f in shards},
  complete_boundary_records=len(good),split_rule='first floor(0.65 * distinct source start dates) are calibration; only jobs completed before first test midnight are eligible calibration outcomes',
  grouping='one maximum complete-profile score per source start date',alphas=[.10,.05],
  center='last complete hour extrapolation at measurement closure, not a commitment-time forecast',
  scale='maximum center full-slot mean, floored at 1 W',fixed_radius=.05,slot_seconds=900,
  retrospective=True,exchangeability_claimed_for_trace=False,facility_components_available=False,
  code_sha256=sha(__file__),module_sha256=sha(P/'code/src/aicdr/contract_v2/meter_envelope.py'))
 dump(R/'protocol_frozen.json',protocol);rows=[];maxparity=0.
 cols=['node','timestamp','node_power_usage','nvidia_gpu_power_usage_milliwatts_sum']
 for ni,(node,g) in enumerate(good.groupby('node')):
  parts=[pd.read_parquet(f,columns=cols,filters=[('node','==',node)]) for f in shards]
  power=pd.concat(parts,ignore_index=True);del parts
  power['time_s']=pd.to_datetime(power.timestamp,utc=True).astype('int64').to_numpy()/1e9
  power=power.sort_values('time_s').drop_duplicates('time_s');t=power.time_s.to_numpy()
  for rec in g.to_dict('records'):
   p=power.nvidia_gpu_power_usage_milliwatts_sum.to_numpy()/1000 if rec['boundary']=='gpu' else power.node_power_usage.to_numpy()
   start=pd.Timestamp(rec['start_utc']).timestamp();end=pd.Timestamp(rec['end_utc']).timestamp()
   measured,energy=interval_profile_w(t,p,start,end)
   whole=interval_energy_wh(t,p,start,end);last=interval_energy_wh(t,p,end-3600,end)*(end-start)/3600
   center=np.full(len(measured),last/(len(measured)*.25));flat=np.full(len(measured),whole/(len(measured)*.25))
   maxparity=max(maxparity,abs(energy.sum()-whole));tag=f"{int(rec['job_id'])}_{node}_{rec['boundary']}"
   path=R/'profiles'/rec['boundary']/str(node)/f'{tag}.npz';path.parent.mkdir(parents=True,exist_ok=True);np.savez_compressed(path,measured_w=measured,last_hour_flat_w=center,full_job_flat_w=flat,start_seconds=start,end_seconds=end,measured_wh=whole)
   score=normalized_profile_score(measured,center)
   rows.append(dict(tag=tag,job_id=int(rec['job_id']),node=node,boundary=rec['boundary'],gpu_node=bool(rec['gpu_node']),
    date=str(pd.Timestamp(rec['start_utc']).date()),start_seconds=start,end_seconds=end,slots=len(measured),measured_wh=whole,
    whole_energy_relative_error=abs(last-whole)/whole,profile_relative_l1=float(abs(center-measured).sum()*.25/whole),
    equal_energy_profile_l1=float(abs(flat-measured).sum()*.25/whole),**score,profile_path=str(path.relative_to(P)),profile_sha256=sha(path)))
  print('METER NODE',ni+1,'/',good.node.nunique(),node,len(g),flush=True)
 frame=pd.DataFrame(rows);frame.to_csv(R/'complete_jobs.csv',index=False)
 results=[];blockrows=[];evalrows=[]
 for domain,mask in [('node',frame.boundary.eq('node')),('gpu',frame.boundary.eq('gpu')),('gpu_node',frame.boundary.eq('node')&frame.gpu_node)]:
  data=frame[mask].copy();dates=sorted(data.date.unique());ncal=max(1,int(np.floor(.65*len(dates))));first_test=dates[ncal];gate=pd.Timestamp(first_test,tz='UTC').timestamp()
  data['split']=np.where(data.date>=first_test,'test',np.where(data.end_seconds<=gate,'calibration','pending_at_gate'))
  groups=data.groupby(['split','date']).agg(score=('two_sided_score','max'),jobs=('job_id','size')).reset_index()
  for row in groups.to_dict('records'):blockrows.append(dict(domain=domain,first_test_date=first_test,**row))
  cal=groups[groups.split.eq('calibration')];test=data[data.split.eq('test')];testblock=groups[groups.split.eq('test')]
  specs=[('fixed_5pct',dict(radius=.05,rank=None,alpha=None,finite=True))]
  specs.extend((f'split_{int(100*(1-alpha))}pct',split_rank_radius(cal.score,alpha)) for alpha in protocol['alphas'])
  for method,fit in specs:
   rad=fit['radius'];blockcovered=int((testblock.score<=rad+1e-12).sum());jobcovered=int((test.two_sided_score<=rad+1e-12).sum())
   covered_slots=total_slots=0;lowerenergy=upperenergy=0.
   for row in test.to_dict('records'):
    x=np.load(P/row['profile_path']);lo,hi=profile_envelope(x['last_hour_flat_w'],rad,row['scale_w']);y=x['measured_w'];hit=(lo<=y+1e-8)&(y<=hi+1e-8)
    covered_slots+=int(hit.sum());total_slots+=len(y);lowerenergy+=float(lo.sum()*.25);upperenergy+=float(hi.sum()*.25)
    evalrows.append(dict(domain=domain,method=method,tag=row['tag'],date=row['date'],radius=rad,complete_profile_covered=bool(hit.all()),slots=len(y),covered_slots=int(hit.sum()),lower_energy_wh=float(lo.sum()*.25),upper_energy_wh=float(hi.sum()*.25)))
   results.append(dict(domain=domain,method=method,alpha=fit['alpha'],radius=rad,finite=fit['finite'],rank=fit['rank'],
    calibration_dates=len(cal),calibration_jobs=int(cal.jobs.sum()),test_dates=len(testblock),test_jobs=len(test),
    pending_calibration_jobs=int((data.split=='pending_at_gate').sum()),first_test_date=first_test,
    covered_dates=blockcovered,date_coverage=blockcovered/len(testblock),covered_jobs=jobcovered,job_coverage=jobcovered/len(test),
    slot_coverage=covered_slots/total_slots,lower_energy_wh=lowerenergy,upper_energy_wh=upperenergy,measured_energy_wh=float(test.measured_wh.sum())))
 pd.DataFrame(results).to_csv(R/'coverage_summary.csv',index=False);pd.DataFrame(blockrows).to_csv(R/'date_scores.csv',index=False);pd.DataFrame(evalrows).to_csv(R/'heldout_profiles.csv',index=False)
 dump(R/'reconstruction_manifest.json',dict(records=len(frame),unique_jobs=int(frame.job_id.nunique()),gpu_jobs=int(frame.boundary.eq('gpu').sum()),maximum_integral_discrepancy_wh=maxparity,elapsed_seconds=time.perf_counter()-begin,protocol_sha256=sha(R/'protocol_frozen.json')))
 print(pd.DataFrame(results).to_string(index=False),flush=True)
if __name__=='__main__':main()
