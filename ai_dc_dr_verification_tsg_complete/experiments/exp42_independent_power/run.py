#!/usr/bin/env python3
"""Independent measured-node power forecasting with chronological labels."""
from __future__ import annotations
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import argparse,sys,json,hashlib,time
import numpy as np,pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.certified_calibration import fit_certified_weights
O=P/'results/exp42_independent_power';O.mkdir(exist_ok=True,parents=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def metrics(pred,y):
    err=pred-y;over=np.maximum(err,0).sum(axis=1)*.25;under=np.maximum(-err,0).sum(axis=1)*.25
    k=max(1,int(np.ceil(.1*len(over))))
    return dict(nrmse=float(np.sqrt(np.mean(err**2))/np.mean(y)),mae_w=float(np.mean(abs(err))),mean_over_wh=float(over.mean()),tail_over_wh=float(np.sort(over)[-k:].mean()),mean_under_wh=float(under.mean()))

def prepare(data):
    columns=['timestamp','node','node_power_usage','node_load1','gpu_node']
    df=pd.concat([pd.read_parquet(p,columns=columns) for p in sorted(data.glob('power_shard*.parquet'))],ignore_index=True)
    raw=len(df);dups=int(df.duplicated(['node','timestamp']).sum())
    off_grid=int((df.timestamp.astype('int64') % (30*10**9) != 0).sum())
    if off_grid:raise ValueError('Off-grid samples violate the declared 30-second cadence')
    if dups:raise ValueError('Duplicate node/timestamp readings require explicit adjudication')
    df['bin']=df.timestamp.dt.floor('15min');df['valid_power']=np.isfinite(df.node_power_usage)&df.node_power_usage.ge(0)
    bins=df.groupby(['node','bin'],sort=True).agg(power=('node_power_usage','mean'),load=('node_load1','mean'),gpu=('gpu_node','first'),count=('timestamp','size'),valid=('valid_power','all'),first=('timestamp','min'),last=('timestamp','max')).reset_index()
    valid=bins['count'].eq(30)&bins.valid&(bins['last']-bins['first']).eq(pd.Timedelta(seconds=870))&np.isfinite(bins.load)
    excluded=len(bins)-int(valid.sum());bins=bins[valid].copy();del df
    hardware=pd.read_parquet(data/'node_hardware_info.parquet').set_index('node')
    features=[];targets=[];identity=[];n_badblocks=0
    for node,g in bins.groupby('node',sort=True):
        g=g.set_index('bin').sort_index();h=hardware.loc[node]
        ix=g.index;utc=ix.tz_localize('Europe/Amsterdam',ambiguous='NaT',nonexistent='NaT').tz_convert('UTC')
        power=g.power.to_numpy();load=g.load.to_numpy();gpu=g.gpu.to_numpy()
        for j in range(8,len(g)-7):
            gate=ix[j]
            if gate.hour%2 or gate.minute:continue
            times=utc[j-8:j+8]
            if len(times)!=16 or times.isna().any() or not np.all(np.diff(times.asi8)==900*10**9):n_badblocks+=1;continue
            y=power[j:j+8]
            xx=np.r_[power[j-8:j],load[j-1],np.sin(2*np.pi*gate.hour/24),np.cos(2*np.pi*gate.hour/24),np.sin(2*np.pi*gate.dayofweek/7),np.cos(2*np.pi*gate.dayofweek/7),gpu[j-1],h.cpu_count,h.gpu_count]
            end=gate+pd.Timedelta(hours=2)
            split='training' if end<pd.Timestamp('2022-09-01') else 'validation' if gate>=pd.Timestamp('2022-09-01') and end<pd.Timestamp('2022-10-01') else 'evaluation' if gate>=pd.Timestamp('2022-10-01') and end<=pd.Timestamp('2022-11-23') else 'boundary_excluded'
            if split=='boundary_excluded':continue
            features.append(xx);targets.append(y);identity.append(dict(node=node,origin=gate.isoformat(),target_end=end.isoformat(),date=gate.strftime('%Y-%m-%d'),gpu_node=int(gpu[j-1]),split=split))
    ids=pd.DataFrame(identity);x=np.asarray(features);y=np.asarray(targets)
    audit=dict(raw_rows=raw,unique_nodes=int(bins.node.nunique()),duplicate_rows=dups,off_grid_samples=off_grid,time_zone='Europe/Amsterdam',dst_rule='Exclude ambiguous local times; require UTC-contiguous four-hour windows',complete_bins=len(bins),excluded_incomplete_bins=excluded,excluded_incomplete_windows=n_badblocks,eligible_windows=len(ids),splits={f'{a}/gpu={b}':int(v) for (a,b),v in ids.groupby(['split','gpu_node']).size().items()})
    for prefix,split,column,op in [('training_latest_target_end','training','target_end','max'),('validation_earliest_origin','validation','origin','min'),('validation_latest_target_end','validation','target_end','max'),('evaluation_earliest_origin','evaluation','origin','min')]:
        audit[prefix]=getattr(ids.loc[ids.split==split,column],op)()
    ids.to_csv(O/'window_index.csv',index=False);np.savez_compressed(O/'prepared_windows.npz',features=x,target_w=y);dump(O/'data_audit.json',audit)
    return x,y,ids

def main(data):
    start=time.perf_counter();x,y,ids=prepare(data)
    train=ids.split.eq('training').to_numpy();val=ids.split.eq('validation').to_numpy();test=ids.split.eq('evaluation').to_numpy()
    p={'last_observation':np.repeat(x[:,7,None],8,axis=1),'historical_2h_mean':np.repeat(x[:,:8].mean(axis=1)[:,None],8,axis=1)};tuning=[];chosen={}
    for family,grid in [('ridge',[.1,1,10,100]),('extra_trees',[5,20,50])]:
        best=None
        for param in grid:
            t=time.perf_counter();model=make_pipeline(StandardScaler(),Ridge(alpha=param)) if family=='ridge' else ExtraTreesRegressor(n_estimators=128,min_samples_leaf=param,max_features=1.,random_state=42030,n_jobs=1)
            model.fit(x[train],y[train]);out=np.maximum(model.predict(x),0.)
            mse=float(np.mean((out[val]-y[val])**2));tuning.append(dict(family=family,parameter=param,validation_mse_w2=mse,seconds=time.perf_counter()-t))
            if best is None or mse<best[0]:best=(mse,param,out)
        chosen[family]={'parameter':best[1],'validation_mse_w2':best[0]};p[family]=best[2]
    names=['last_observation','historical_2h_mean','ridge','extra_trees','zero']
    basis=np.stack([p[n] for n in names[:-1]]+[np.zeros_like(y)],axis=-1)/1e6;target=y/1e6;meter=np.zeros_like(target)
    fits={'projection':fit_certified_weights(basis[val],target[val],meter[val])}
    bm=.75*fits['projection']['calibration_mean_false_mwh'];bt=.75*fits['projection']['calibration_tail_false_mwh']
    fits['mean_calibrated']=fit_certified_weights(basis[val],target[val],meter[val],bm)
    fits['joint_calibrated']=fit_certified_weights(basis[val],target[val],meter[val],bm,bt)
    for n,f in fits.items():p[n]=np.tensordot(basis,np.asarray(f['weights']),axes=([-1],[0]))*1e6
    dump(O/'fits_and_selection.json',dict(selected=chosen,calibration_fits=fits,basis_names=names,protocol_sha256=sha(Path(__file__).parent/'protocol.json')))
    pd.DataFrame(tuning).to_csv(O/'tuning_trials.csv',index=False);np.savez_compressed(O/'frozen_predictions.npz',**p)
    dump(O/'prediction_freeze.json',dict(frozen_at_utc=pd.Timestamp.now(tz='UTC').isoformat(),forecast_sha256=sha(O/'frozen_predictions.npz'),fit_sha256=sha(O/'fits_and_selection.json'),index_sha256=sha(O/'window_index.csv'),source_code_sha256=sha(Path(__file__)),raw_sources={q.name:sha(q) for q in sorted(data.iterdir()) if q.is_file()},evaluation_metrics_read_before_freeze=False,prior_version_evaluation_results_known=True,time_quality_amendment_sha256=sha(Path(__file__).parent/'time_quality_amendment.json')))
    summary=[];daily=[]
    for split in ['validation','evaluation']:
        for group in ['all','CPU','GPU']:
            mask=ids.split.eq(split)&(True if group=='all' else ids.gpu_node.eq(int(group=='GPU')))
            if not mask.any():continue
            for name,pred in p.items():summary.append(dict(split=split,group=group,method=name,windows=int(mask.sum()),nodes=int(ids.loc[mask,'node'].nunique()),dates=int(ids.loc[mask,'date'].nunique()),**metrics(pred[mask],y[mask])))
        for date,ix in ids[ids.split.eq(split)].groupby('date').groups.items():
            ix=np.array(list(ix),int)
            for name,pred in p.items():
                error=pred[ix]-y[ix];daily.append(dict(split=split,date=date,method=name,n=len(ix),sq_sum=float((error**2).sum()),abs_sum=float(abs(error).sum()),truth_sum=float(y[ix].sum()),over_wh=float(np.maximum(error,0).sum()*.25),under_wh=float(np.maximum(-error,0).sum()*.25)))
    summary=pd.DataFrame(summary);summary.to_csv(O/'summary_metrics.csv',index=False);daily=pd.DataFrame(daily);daily.to_csv(O/'daily_metrics.csv',index=False)
    rng=np.random.default_rng(42030);N=ids.loc[test,'date'].nunique();ix=rng.integers(0,N,size=(2000,N));a=daily.query("split=='evaluation' and method=='joint_calibrated'").sort_values('date');cis=[]
    def score(d,idx,metric):
        n=d.n.to_numpy()[idx].sum(axis=1)
        if metric=='nrmse':return np.sqrt(d.sq_sum.to_numpy()[idx].sum(axis=1)/(n*8))/(d.truth_sum.to_numpy()[idx].sum(axis=1)/(n*8))
        return d[metric].to_numpy()[idx].sum(axis=1)/n
    for other in ['extra_trees','ridge','last_observation','mean_calibrated']:
        b=daily.query('split=="evaluation" and method==@other').sort_values('date')
        for metric in ['nrmse','over_wh','under_wh']:
            delta=score(a,ix,metric)-score(b,ix,metric);obs=float((score(a,np.arange(N)[None],metric)-score(b,np.arange(N)[None],metric))[0]);cis.append(dict(method='joint_calibrated',comparator=other,metric=metric,difference=obs,ci95_low=float(np.quantile(delta,.025)),ci95_high=float(np.quantile(delta,.975)),replicates=2000,unit='whole calendar date'))
    pd.DataFrame(cis).to_csv(O/'paired_date_intervals.csv',index=False)
    dump(O/'run_summary.json',dict(status='complete',elapsed_seconds=time.perf_counter()-start,training_windows=int(train.sum()),validation_windows=int(val.sum()),evaluation_windows=int(test.sum()),cpu_workers=1,heldout_dates=int(N),source_doi='10.5281/zenodo.13685426',scope='Measured node-power prediction; no task labels and no intervention'))
    print(summary.query("split=='evaluation'").to_string(index=False),flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,default=P/'data/external/surf_lisa_sample');a=ap.parse_args();main(a.data)
