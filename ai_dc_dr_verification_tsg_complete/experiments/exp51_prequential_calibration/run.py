#!/usr/bin/env python3
"""Daily exact calibration using only already completed cohort labels."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','HIGHS_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import json,sys,hashlib,time
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent;O=P/'results/exp51_prequential_calibration';O.mkdir(exist_ok=True)
sys.path.insert(0,str(P/'code/src'))
from aicdr.certified_calibration import fit_certified_weights,coherent_rank_basis
from aicdr.verification_rebuild import credit_metrics,tail_mean

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

def main():
    start=time.monotonic();D=P/'results/exp44_causal_trajectory';old=np.load(P/'experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz');y=old['no_event_truth'];meter=old['event_meter'];days=old['days'];fits=json.loads((D/'fits.json').read_text());bm,bt=fits['budgets_mwh']
    candidates=['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28'];pending=[old[n]-meter for n in candidates]
    names=json.loads((P/'experiments/exp44_causal_trajectory/protocol.json').read_text())['candidate_specs']
    pending += [np.load(D/(c['name']+'.npz'))['pending_mean'] for c in names]
    plain=np.stack(pending+[np.zeros_like(meter)],axis=-1)
    labels=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv');availability=labels[labels.label_valid].groupby('day').time_end.max()
    initial=np.asarray([(40<=d<56 and availability.loc[d]<=21193772+56*86400) for d in days])
    selection_mse={c['name']:float(np.mean((np.load(D/(c['name']+'.npz'))['pending_mean'][initial]+meter[initial]-y[initial])**2)) for c in names}
    chosen=min(selection_mse,key=selection_mse.get);rank=coherent_rank_basis(np.load(D/(chosen+'.npz'))['pending_scenarios'])
    family={'Pooled':meter[...,None]+plain,'Coherent':meter[...,None]+np.concatenate((plain[...,:-1],rank,plain[...,-1:]),axis=-1)}
    labels=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv');availability=labels[labels.label_valid].groupby('day').time_end.max()
    # Labels are not made available by file order or the evaluation split.
    prediction={};records=[];source_audit=[]
    for mode in ('Static','Expanding','Rolling28'):
      for kind,basis in family.items():
        out=np.empty_like(y);out[:16]=meter[:16]
        for i,day in enumerate(days):
          if day<56:continue
          cutoff=21193772+int(day)*86400+16*3600
          hist=np.asarray([(d<day and d in availability.index and availability[d]<=cutoff) for d in days])
          if mode=='Static':hist &= days<56
          if mode=='Rolling28':hist &= days>=max(40,int(day)-28)
          if not hist.any():raise ValueError('No causal calibration labels')
          fit=fit_certified_weights(basis[hist],y[hist],meter[hist],bm,bt)
          w=np.asarray(fit['weights']);out[i]=np.tensordot(basis[i],w,axes=([-1],[0]))
          source_audit.append(dict(method=mode+kind,day=int(day),history_days=days[hist].astype(int).tolist(),cutoff_seconds=cutoff,latest_completion=float(availability.loc[days[hist]].max()),weights=fit['weights'],calibration_mse=fit['calibration_mse_mw2']))
        prediction[mode+kind]=out
        print(mode+kind,'finished',round(time.monotonic()-start,1),'seconds',flush=True)
    np.savez_compressed(O/'frozen_predictions.npz',days=days,**prediction);dump(O/'causal_fits.json',source_audit)
    dump(O/'prediction_freeze.json',dict(protocol_sha256=sha(H/'protocol.json'),source_sha256=sha(Path(__file__)),prediction_sha256=sha(O/'frozen_predictions.npz'),fits_sha256=sha(O/'causal_fits.json'),baseline_source_sha256=sha(D/'prediction_freeze.json'),retrospective=True,all_65_days_retained=True,selected_law=chosen,selection_validation_mse=selection_mse,initial_selection_days=days[initial].astype(int).tolist()))
    for method,p in prediction.items():
      ix=(days>=56)&(days<=120);mm=credit_metrics(p[ix],y[ix],meter[ix]);loss=np.maximum(p[ix]-np.maximum(y[ix],meter[ix]),0).sum(axis=(1,2))*.25
      records.append(dict(method=method,days=int(ix.sum()),nrmse=mm['nrmse'],f1=mm['f1'],mean_false_kwh=mm['false_credit_mwh']/65*1000,tail_false_kwh=tail_mean(loss)*1000,mean_under_kwh=mm['under_credit_mwh']/65*1000,mean_budget_kwh=bm*1000,tail_budget_kwh=bt*1000))
    table=pd.DataFrame(records);table.to_csv(O/'summary.csv',index=False);print(table.to_string(index=False))
if __name__=='__main__':main()
