#!/usr/bin/env python3
"""Fit on the frozen calibration dates; freeze forecasts before scoring."""
from __future__ import annotations
import os
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[name]='1'
from pathlib import Path
import sys,json,hashlib,time
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.certified_calibration import fit_certified_weights,coherent_rank_basis,fit_overlap_with_mse
from aicdr.verification_rebuild import credit_metrics,tail_mean,paired_bootstrap_intervals
S=P/'experiments/exp38_conditional_queue/results'; O=P/'results/exp41_certified_recalibration'; O.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

def main():
    began=time.perf_counter()
    old=np.load(S/'settlement_conditioned/forecasts.npz');days=old['days'];y=old['no_event_truth'];m=old['event_meter'];nval=int(np.sum(days<56))
    sel=json.loads((S/'settlement_conditioned/selection_and_fits.json').read_text())
    b0=np.stack([old[n] for n in sel['basis_names'][:-1]]+[m],axis=-1)
    q14=np.load(S/'ConditionalQueue14_profiles.npz');q28=np.load(S/'ConditionalQueue28_profiles.npz')
    parts=coherent_rank_basis(q14['pending_scenarios'])
    bnew=np.concatenate((np.stack([old['EmpiricalQueue14'],old['ResidualQueue14'],m+q28['pending_mean']],axis=-1),m[...,None]+parts,m[...,None]),axis=-1)
    oldfit=sel['fits']['SettlementJoint']; bm=oldfit['total_budget'];bt=oldfit['tail_budget']
    fits={};pred={};domains={}
    for prefix,basis in [('ExactOriginal',b0),('Coherent',bnew)]:
        for suffix,mean,tail in [('Projection',None,None),('Mean',bm,None),('JointMSE',bm,bt)]:
            name=prefix+suffix
            fits[name]=fit_certified_weights(basis[:nval],y[:nval],m[:nval],mean,tail)
            pred[name]=np.tensordot(basis,np.asarray(fits[name]['weights']),axes=([-1],[0]));domains[name]='common_meter'
    cap=float(np.mean((old['SettlementJoint'][:nval]-y[:nval])**2))
    name='CoherentJointF1';fits[name]=fit_overlap_with_mse(bnew[:nval],y[:nval],m[:nval],bm,bt,cap)
    pred[name]=np.tensordot(bnew,np.asarray(fits[name]['weights']),axes=([-1],[0]));domains[name]='common_meter'
    # Retain all original same-information methods, including the previous primary.
    for name in ['EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','ConditionalQueue28','SettlementProjection','SettlementMean','SettlementJoint']:
        pred[name]=old[name];domains[name]='common_meter'
    # Same-source gate-domain numerical audit, not a claim of richer information.
    base=np.load(P/'experiments/exp34_independent_verification/results/state_v4/state_conditioned_profiles.npz')
    gatebasis=np.concatenate([base['basis_profiles'][...,:-1],q28['mean'][...,None],np.zeros_like(m[...,None])],axis=-1)
    gatefit=json.loads((P/'experiments/exp34_independent_verification/results/state_v4/frozen_risk_weights.json').read_text())['fits']['Joint_0.75']
    for suffix,mean,tail in [('Mean',gatefit['total_budget'],None),('Joint',gatefit['total_budget'],gatefit['tail_budget'])]:
        name='GateExact'+suffix;fits[name]=fit_certified_weights(gatebasis[:nval],y[:nval],m[:nval],mean,tail)
        pred[name]=np.tensordot(gatebasis,np.asarray(fits[name]['weights']),axes=([-1],[0]));domains[name]='gate'
    dump(O/'fits.json',{'fits':fits,'domains':domains,'settlement_basis_original':sel['basis_names'],
      'coherent_basis':['EmpiricalQueue14','ResidualQueue14','ConditionalQueue28','Rank0_25','Rank25_50','Rank50_75','Rank75_100','ZeroPending'],
      'rank_mean_recovery_max_mw':float(abs(parts.mean(axis=-1)-q14['pending_mean']).max()),'calibration_mse_cap':cap})
    np.savez_compressed(O/'frozen_predictions.npz',days=days,**pred)
    dump(O/'prediction_freeze.json',{'frozen_at_utc':pd.Timestamp.now(tz='UTC').isoformat(),
      'protocol_sha256':sha(Path(__file__).parent/'protocol.json'),'prediction_sha256':sha(O/'frozen_predictions.npz'),
      'fits_sha256':sha(O/'fits.json'),'source_code_sha256':sha(Path(__file__)),'module_sha256':sha(P/'code/src/aicdr/certified_calibration.py'),
      'labels_used_to_fit':'days40-55 only','previous_test_exposure':True,'selection_after_scoring':False})
    rows=[];summary=[]
    for name,f in pred.items():
        for i,day in enumerate(days):
            split='validation' if day<56 else 'evaluation_retrospective' if day<121 else 'extension_retrospective'
            rows.append(dict(method=name,day=int(day),split=split,information_domain=domains[name],**credit_metrics(f[i],y[i],m[i])))
        for split,lo,hi in [('validation',40,56),('evaluation_retrospective',56,121),('extension_retrospective',121,125)]:
            idx=(days>=lo)&(days<hi);mm=credit_metrics(f[idx],y[idx],m[idx]);ll=np.maximum(np.maximum(f[idx]-m[idx],0)-np.maximum(y[idx]-m[idx],0),0).sum(axis=(1,2))*.25
            summary.append(dict(method=name,split=split,information_domain=domains[name],days=int(idx.sum()),
              nrmse=mm['nrmse'],f1=mm['f1'],precision=mm['precision'],recall=mm['recall'],
              mean_false_credit_kwh=mm['false_credit_mwh']/sum(idx)*1000,
              tail_false_credit_kwh=tail_mean(ll)*1000,mean_under_credit_kwh=mm['under_credit_mwh']/sum(idx)*1000))
    daily=pd.DataFrame(rows);daily.to_csv(O/'daily_metrics.csv',index=False)
    table=pd.DataFrame(summary);table.to_csv(O/'summary_metrics.csv',index=False)
    paired_bootstrap_intervals(daily,'CoherentJointF1',['SettlementJoint','SettlementMean','ConditionalQueue14','EmpiricalQueue14','CoherentJointMSE']).to_csv(O/'paired_intervals.csv',index=False)
    dump(O/'run_summary.json',{'status':'complete','fits':len(fits),'methods':len(pred),'days':len(days),'evaluation_days':65,
      'elapsed_seconds':time.perf_counter()-began,'n_jobs':1,'maximum_QP_dual_residual':max(f['certificate']['dual_residual_inf'] for f in fits.values() if 'certificate'in f),
      'maximum_QP_primal_dual_gap':max(f['certificate']['primal_dual_gap'] for f in fits.values() if 'certificate'in f),
      'maximum_risk_violation_mwh':max(f['maximum_violation_mwh'] for f in fits.values()),
      'f1_target_met':bool(table.query("method=='CoherentJointF1' and split=='evaluation_retrospective'").f1.iloc[0]>.9)})
    print(table.query("split=='evaluation_retrospective'").to_string(index=False),flush=True)
if __name__=='__main__':main()
