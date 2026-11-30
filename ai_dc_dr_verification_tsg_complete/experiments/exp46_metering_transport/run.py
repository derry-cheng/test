#!/usr/bin/env python3
"""Validate retained-window reconstruction using independent high-frequency power."""
from pathlib import Path
import sys,os,json,gzip,io,hashlib,time
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(P/'code/src'))
from aicdr.metering_bounds import interval_energy_wh,credit_transport_bound,top_tail
D=P/'data/external/mit_gpu_timeseries_sample';O=P/'results/exp46_metering_transport';O.mkdir(parents=True,exist_ok=True)

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')

def main():
    start=time.monotonic();protocol=json.loads((HERE/'protocol.json').read_text())
    original=json.loads((D/'source_manifest.json').read_text());extension=json.loads((D/'extension_source_manifest.json').read_text())
    sources=[x for x in original['files'] if 'nvidia' in x['file']]+extension['files']
    sources=sorted(sources,key=lambda x:x['range_start'])
    header=gzip.open(D/'nvidia_smi_range0.csv.gz','rt').readline().strip().split(',')
    strata=[];segments=[];windows=[];profiles=[];ids=set();nodes=set();rawrows=0;duplicates=0
    for stratum,receipt in enumerate(sources):
        path=D/receipt['file'];assert sha(path)==receipt['compressed_sha256']
        content=gzip.open(path,'rb').read();assert hashlib.sha256(content).hexdigest()==receipt['raw_sha256']
        content=content[content.index(b'\n')+1:content.rindex(b'\n')]
        frame=pd.read_csv(io.BytesIO(content),names=header);rawrows+=len(frame)
        ids.update(frame.id_job.unique().tolist());nodes.update(frame.Node.unique().tolist())
        strata.append(dict(stratum=stratum,file=path.name,rows=len(frame),jobs=frame.id_job.nunique(),nodes=frame.Node.nunique(),range_start=receipt['range_start'],range_end=receipt['range_end']))
        for (job,node,gpu),group in frame.groupby(['id_job','Node','gpu_index'],dropna=False):
            group=group.sort_values('timestamp');repeated=group.timestamp.duplicated();duplicates+=int(repeated.sum())
            if repeated.any() and group.groupby('timestamp').power_draw_W.nunique().max()>1:raise ValueError('Conflicting sensor duplicates')
            group=group.drop_duplicates('timestamp');t=group.timestamp.to_numpy(float);power=group.power_draw_W.to_numpy(float)
            base=dict(stratum=stratum,job_id=int(job),node=str(node),gpu_index=float(gpu),samples=len(t),start=float(t[0]),end=float(t[-1]),observed_seconds=float(t[-1]-t[0]))
            if len(t)<2 or not np.isfinite(power).all() or np.any(power<0):
                base['status']='invalid_measurements';segments.append(base);continue
            base.update(status='observed_segment',max_gap_seconds=float(np.diff(t).max()),minimum_power_w=float(power.min()),maximum_power_w=float(power.max()))
            segments.append(base)
            left=np.ceil(t[0]/900)*900
            while left+7200<=t[-1]:
                right=left+7200;record=dict(stratum=stratum,job_id=int(job),node=str(node),gpu_index=float(gpu),start=float(left),end=float(right),status='scored')
                keep=(t>=left)&(t<=right);near=t[np.maximum(0,np.searchsorted(t,left)-1):min(len(t),np.searchsorted(t,right)+1)]
                if np.diff(near).max()>protocol['maximum_sensor_gap_seconds']:
                    record['status']='sensor_gap';windows.append(record);left=right;continue
                measured=interval_energy_wh(t,power,left,right)
                retained=interval_energy_wh(t,power,right-3600,right)
                reconstructed=retained*2
                q=np.asarray([interval_energy_wh(t,power,left+900*k,left+900*(k+1)) for k in range(8)])
                constant=np.full(8,measured/8);last_hour=np.full(8,retained/4)
                delta=reconstructed-measured
                record.update(measured_energy_wh=measured,retained_hour_energy_wh=retained,reconstructed_energy_wh=reconstructed,signed_error_wh=delta,absolute_error_wh=abs(delta),absolute_relative_error=abs(delta)/measured,retained_counter_fraction=retained/measured,constant_profile_overlap=float(2*np.minimum(q,constant).sum()/(q.sum()+constant.sum())),retained_profile_overlap=float(2*np.minimum(q,last_hour).sum()/(q.sum()+last_hour.sum())),minimum_power_w=float(power[keep].min()),maximum_power_w=float(power[keep].max()))
                profiles.append(dict(window_index=len(windows),measured_15min_wh=q.tolist(),whole_mean_15min_wh=constant.tolist(),retained_mean_15min_wh=last_hour.tolist()))
                windows.append(record);left=right
        print('Meter strata',stratum+1,'/',len(sources),'rows',rawrows,'windows',len(windows),flush=True)
    table=pd.DataFrame(windows);good=table[table.status.eq('scored')]
    inventory=pd.DataFrame(segments);pd.DataFrame(strata).to_csv(O/'stratum_inventory.csv',index=False);inventory.to_csv(O/'device_segment_inventory.csv',index=False);table.to_csv(O/'reconstruction_windows.csv',index=False);dump(O/'quarter_hour_profiles.json',profiles)
    scheduler=pd.read_csv(D/'scheduler_data.csv.gz',usecols=['id_job']);matches=len(set(scheduler.id_job)&ids)
    summary=dict(strata=len(sources),raw_records=rawrows,unique_jobs=len(ids),unique_nodes=len(nodes),duplicate_timestamp_rows=duplicates,device_segments=len(inventory),declared_two_hour_windows=len(table),scored_windows=len(good),excluded_sensor_gap_windows=int(table.status.eq('sensor_gap').sum()),independent_jobs_in_scored_windows=int(good.job_id.nunique()),scheduler_identity_matches=matches,mean_signed_error_wh=float(good.signed_error_wh.mean()),median_absolute_relative_error=float(good.absolute_relative_error.median()),p95_absolute_relative_error=float(good.absolute_relative_error.quantile(.95)),maximum_absolute_relative_error=float(good.absolute_relative_error.max()),mean_absolute_error_wh=float(good.absolute_error_wh.mean()),median_constant_profile_overlap=float(good.constant_profile_overlap.median()),median_retained_profile_overlap=float(good.retained_profile_overlap.median()),maximum_measured_power_w=float(inventory.maximum_power_w.max()),elapsed_seconds=time.monotonic()-start)
    # Seeded arithmetic test of pointwise and mean/top-k transport, with general
    # nonidentical carry trajectories and arbitrary intervention meters.
    rng=np.random.default_rng(46001);slack=[];loss=[];bound=[]
    for _ in range(1000):
        arrays=rng.uniform(0,3,size=(5,4,8));r=credit_transport_bound(*arrays)
        if r['numerical_slack_mwh']<-1e-10:raise ArithmeticError('Credit transport inequality violated')
        slack.append(r['numerical_slack_mwh']);loss.append(r['false_credit_mwh']);bound.append(r['total_bound_mwh'])
    summary.update(transport_test_cases=1000,minimum_transport_slack_mwh=float(min(slack)),tail_transport_gap_mwh=top_tail(bound)-top_tail(loss))
    dump(O/'summary.json',summary);dump(O/'source_freeze.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_sha256=sha(Path(__file__)),metering_module_sha256=sha(P/'code/src/aicdr/metering_bounds.py'),source_manifests={'source_manifest.json':sha(D/'source_manifest.json'),'extension_source_manifest.json':sha(D/'extension_source_manifest.json')},result_hashes={p.name:sha(p) for p in O.iterdir() if p.is_file() and p.name!='source_freeze.json'}))
    print(json.dumps(summary,indent=2),flush=True)

if __name__=='__main__':main()
