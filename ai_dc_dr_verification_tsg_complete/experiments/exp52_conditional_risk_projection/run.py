#!/usr/bin/env python3
"""Scenario-conditional convex credit calibration, with zero outcome access in fitting."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','HIGHS_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import json,sys,hashlib,time
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent;O=P/'results/exp52_conditional_risk_projection';O.mkdir(exist_ok=True)
sys.path.insert(0,str(P/'code/src'))
from aicdr.certified_calibration import fit_certified_weights,coherent_rank_basis
from aicdr.verification_rebuild import credit_metrics,tail_mean

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

def main():
    t=time.monotonic();D=P/'results/exp44_causal_trajectory';old=np.load(P/'experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz');days=old['days'];meter=old['event_meter'];y=old['no_event_truth'];budgets=json.loads((D/'fits.json').read_text())['budgets_mwh'];bm,bt=budgets
    records=pd.read_csv(P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv',usecols=['day','time_end','label_valid']);available=records[records.label_valid].groupby('day').time_end.max();validation=np.asarray([(40<=d<56 and available.loc[d]<=21193772+56*86400) for d in days])
    names=[c['name'] for c in json.loads((P/'experiments/exp44_causal_trajectory/protocol.json').read_text())['candidate_specs']];errors={n:float(np.mean((np.load(D/(n+'.npz'))['pending_mean'][validation]+meter[validation]-y[validation])**2)) for n in names};selected=min(errors,key=errors.get)
    z=np.load(D/(selected+'.npz'));scenarios=z['pending_scenarios'];basis=coherent_rank_basis(scenarios);prediction={};audit=[]
    for method in ('ConditionalMean','ConditionalMeanRisk','ConditionalJointRisk'):
      out=np.empty_like(meter)
      for i,day in enumerate(days):
        q=scenarios[i];b=np.concatenate((basis[i],np.zeros_like(basis[i,...,:1])),axis=-1)
        if method=='ConditionalMean':pred=q.mean(axis=0)
        else:
          fit=fit_certified_weights(np.broadcast_to(b,(len(q),*b.shape)),q,np.zeros_like(q),bm,bt if method=='ConditionalJointRisk' else None)
          pred=np.tensordot(b,np.asarray(fit['weights']),axes=([-1],[0]));audit.append(dict(method=method,day=int(day),**fit))
        out[i]=meter[i]+pred
      prediction[method]=out;print(method,round(time.monotonic()-t,1),'s',flush=True)
    np.savez_compressed(O/'frozen_predictions.npz',days=days,**prediction);dump(O/'calibration_certificates.json',audit);dump(O/'prediction_freeze.json',dict(selected_law=selected,validation_days=days[validation].astype(int).tolist(),validation_mse=errors,protocol_sha256=sha(H/'protocol.json'),source_sha256=sha(Path(__file__)),source_predictions_sha256=sha(D/(selected+'.npz')),predictions_sha256=sha(O/'frozen_predictions.npz'),certificates_sha256=sha(O/'calibration_certificates.json'),all_days_retained=True))
    rows=[]
    for method,p in prediction.items():
      ix=(days>=56)&(days<=120);mm=credit_metrics(p[ix],y[ix],meter[ix]);loss=np.maximum(p[ix]-np.maximum(y[ix],meter[ix]),0).sum(axis=(1,2))*.25
      rows.append(dict(method=method,days=65,nrmse=mm['nrmse'],f1=mm['f1'],mean_false_kwh=mm['false_credit_mwh']/65*1000,tail_false_kwh=tail_mean(loss)*1000,mean_under_kwh=mm['under_credit_mwh']/65*1000,mean_budget_kwh=bm*1000,tail_budget_kwh=bt*1000))
    table=pd.DataFrame(rows);table.to_csv(O/'summary.csv',index=False);print(table.to_string(index=False),flush=True)
if __name__=='__main__':main()
