#!/usr/bin/env python3
"""Recompute complete-population risks, paired uncertainty and sample attrition."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];sys.path.insert(0,str(P/'code/src'))
from aicdr.verification_rebuild import credit_metrics,tail_mean,paired_bootstrap_intervals
O=P/'results/exp47_risk_and_sample_audit';O.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')

def main():
    source=P/'experiments/exp38_conditional_queue/results/settlement_conditioned'
    raw=np.load(source/'forecasts.npz');days=raw['days'];truth=raw['no_event_truth'];meter=raw['event_meter']
    current=np.load(P/'results/exp44_causal_trajectory/frozen_predictions.npz');old=np.load(P/'results/exp41_certified_recalibration/frozen_predictions.npz')
    names=['RequestCoherentJointCredit','RequestCoherentJointMSE','RequestPooledJoint','RequestCoherentMean','RequestCoherentProjection','EmpiricalQueue14','ResidualQueue14','ConditionalQueue14','SettlementJoint','SettlementMean']
    preds={n:current[n] for n in names};preds['PreviousCoherentJointCredit']=old['CoherentJointF1'];preds['PreviousCoherentJointMSE']=old['CoherentJointMSE']
    selection=json.loads((source/'selection_and_fits.json').read_text());budgets=selection['fits']['SettlementJoint'];bm=budgets['total_budget'];bt=budgets['tail_budget']
    rows=[];summary=[];zero=[]
    for name,p in preds.items():
        for i,day in enumerate(days):
            sp='validation' if day<56 else 'evaluation_retrospective' if day<121 else 'extension_retrospective'
            m=credit_metrics(p[i],truth[i],meter[i]);rows.append(dict(method=name,day=int(day),split=sp,**m))
            submitted=float(np.maximum(p[i]-meter[i],0).sum()*.25);reference=float(np.maximum(truth[i]-meter[i],0).sum()*.25)
            zero.append(dict(method=name,day=int(day),split=sp,submitted_credit_mwh=submitted,reference_credit_mwh=reference,both_zero=bool(submitted<=1e-12 and reference<=1e-12),reference_zero=bool(reference<=1e-12),submitted_zero=bool(submitted<=1e-12)))
        for sp,lo,hi in [('validation',40,56),('evaluation_retrospective',56,121),('extension_retrospective',121,125)]:
            mask=(days>=lo)&(days<hi);n=int(mask.sum());m=credit_metrics(p[mask],truth[mask],meter[mask]);loss=np.maximum(np.maximum(p[mask]-meter[mask],0)-np.maximum(truth[mask]-meter[mask],0),0).sum(axis=(1,2))*.25
            summary.append(dict(method=name,split=sp,days=n,nrmse=m['nrmse'],f1=m['f1'],mean_false_credit_kwh=m['false_credit_mwh']*1000/n,tail_false_credit_kwh=tail_mean(loss)*1000,mean_under_credit_kwh=m['under_credit_mwh']*1000/n,mean_budget_kwh=bm*1000,tail_budget_kwh=bt*1000,mean_budget_ratio=float(loss.mean()/bm),tail_budget_ratio=float(tail_mean(loss)/bt)))
    daily=pd.DataFrame(rows);daily.to_csv(O/'daily_metrics.csv',index=False);table=pd.DataFrame(summary);table.to_csv(O/'summary_metrics.csv',index=False);zero=pd.DataFrame(zero);zero.to_csv(O/'zero_credit_ledger.csv',index=False)
    ci=paired_bootstrap_intervals(daily,'RequestCoherentJointCredit',[n for n in names+['PreviousCoherentJointCredit','PreviousCoherentJointMSE'] if n!='RequestCoherentJointCredit']);ci.to_csv(O/'paired_intervals.csv',index=False)
    tst=table[table.split.eq('evaluation_retrospective')].set_index('method');metrics=['nrmse','mean_false_credit_kwh','tail_false_credit_kwh','mean_under_credit_kwh','f1'];primary=tst.loc['RequestCoherentJointCredit'];comparison=[]
    for n,b in tst.iterrows():
        if n==primary.name:continue
        flags={m:bool(primary[m]>=b[m]-1e-12) if m=='f1' else bool(primary[m]<=b[m]+1e-12) for m in metrics}
        comparison.append(dict(comparator=n,**flags,weakly_dominates_all=all(flags.values())))
    pd.DataFrame(comparison).to_csv(O/'all_metric_comparison.csv',index=False)
    # Raw measured-node coverage, before complete-window filtering.
    data=P/'data/external/surf_lisa_sample';rawnodes=[]
    for file in sorted(data.glob('power_shard*.parquet')):
        x=pd.read_parquet(file,columns=['timestamp','node','gpu_node']);x['test_date']=x.timestamp.ge(pd.Timestamp('2022-10-01'))&x.timestamp.lt(pd.Timestamp('2022-11-23'))
        for node,g in x.groupby('node'):rawnodes.append(dict(node=node,raw_rows=len(g),first_time=str(g.timestamp.min()),last_time=str(g.timestamp.max()),raw_evaluation_rows=int(g.test_date.sum()),gpu_node=int(g.gpu_node.iloc[0])))
    rawtable=pd.DataFrame(rawnodes).groupby('node',as_index=False).agg(raw_rows=('raw_rows','sum'),first_time=('first_time','min'),last_time=('last_time','max'),raw_evaluation_rows=('raw_evaluation_rows','sum'),gpu_node=('gpu_node','max'))
    index=pd.read_csv(P/'results/exp42_independent_power/window_index.csv');counts=index.groupby(['node','split']).size().unstack(fill_value=0).reset_index();flow=rawtable.merge(counts,on='node',how='left').fillna(0)
    flow['evaluation_status']=np.where(flow.evaluation>0,'complete_evaluation_windows',np.where(flow.raw_evaluation_rows==0,'outside_evaluation_date_coverage','no_complete_evaluation_windows'));flow.to_csv(O/'node_attrition.csv',index=False)
    overlaps=0;minimum_separation=None
    for node,g in index.groupby('node'):
        g=g.sort_values('origin');start=pd.to_datetime(g.origin).to_numpy();end=pd.to_datetime(g.target_end).to_numpy();overlaps+=int(np.sum(start[1:]<end[:-1]));step=(start[1:]-start[:-1])/np.timedelta64(1,'m')
        if len(step):minimum_separation=min(float(step.min()),minimum_separation or np.inf)
    summary_audit=dict(population='All predeclared dates; no metric-based sample removal',test_days=65,credit_zero_tolerance_mwh=1e-12,both_zero_counts=zero[zero.split.eq('evaluation_retrospective')].groupby('method').both_zero.sum().astype(int).to_dict(),measured_nodes_raw=int(len(flow)),measured_nodes_test=int((flow.evaluation>0).sum()),node_exclusions=flow.loc[flow.evaluation.eq(0),['node','evaluation_status','first_time','last_time']].to_dict('records'),target_window_overlap_pairs=overlaps,minimum_target_start_spacing_minutes=minimum_separation,primary_f1=float(primary.f1),f1_target_met=bool(.9<primary.f1<1),all_baseline_all_metric_dominance=bool(all(x['weakly_dominates_all'] for x in comparison)),sources_sha256={str(p.relative_to(P)):sha(p) for p in [P/'results/exp44_causal_trajectory/frozen_predictions.npz',P/'results/exp41_certified_recalibration/frozen_predictions.npz',source/'forecasts.npz',P/'results/exp42_independent_power/window_index.csv',Path(__file__)]})
    dump(O/'audit_summary.json',summary_audit);print(json.dumps(summary_audit,indent=2),flush=True)
if __name__=='__main__':main()
