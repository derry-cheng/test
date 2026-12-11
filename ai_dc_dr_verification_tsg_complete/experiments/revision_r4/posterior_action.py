#!/usr/bin/env python3
from common import *
import numpy as np,pandas as pd,time
from aicdr.contract_v2.bayes_credit import posterior_overlap_action
from aicdr.verification_rebuild import credit_metrics,tail_mean
R=O/'posterior_action';R.mkdir(exist_ok=True)

def main():
 cfg=json.loads((O/'forecast/protocol_frozen.json').read_text());chosen=cfg['selected_law'];law=np.load(P/f'results/exp44_causal_trajectory/{chosen}.npz');base=np.load(P/'experiments/exp38_conditional_queue/results/settlement_conditioned/forecasts.npz');days=base['days'];meter=base['event_meter'];truth=base['no_event_truth'];pred=np.full_like(truth,np.nan);records=[];start=time.perf_counter()
 dump(R/'protocol_frozen.json',dict(law=chosen,mean_budget_mwh=cfg['mean_budget_mwh'],tail_budget_mwh=cfg['tail_budget_mwh'],primary_days=[56,120],source_sha256=sha(__file__),algorithm_sha256=sha(P/'code/src/aicdr/contract_v2/bayes_credit.py'),posterior_frozen_before_action=True,uses_evaluation_labels_in_action=False,unseen_holdout=False))
 for i,day in enumerate(days):
  if not 56<=day<=120:continue
  samples=law['pending_scenarios'][i];q,record=posterior_overlap_action(samples.reshape(len(samples),-1),cfg['mean_budget_mwh'],cfg['tail_budget_mwh']);pred[i]=meter[i]+q.reshape(meter[i].shape)
  record['day']=int(day);records.append(record);print('Bayes action',int(day)-55,'/65',round((int(day)-55)/65*100,1),'%',round(time.perf_counter()-start,1),'s',flush=True)
 mask=(days>=56)&(days<=120);mm=credit_metrics(pred[mask],truth[mask],meter[mask]);loss=np.maximum(pred[mask]-np.maximum(truth[mask],meter[mask]),0).sum(axis=(1,2))*.25
 summary=dict(method='PosteriorBayesF1',dates=65,nrmse=mm['nrmse'],pooled_f1=mm['f1'],mean_excess_kwh=mm['false_credit_mwh']/65*1000,tail_excess_kwh=tail_mean(loss)*1000,mean_under_kwh=mm['under_credit_mwh']/65*1000,elapsed_seconds=time.perf_counter()-start)
 pd.DataFrame([summary]).to_csv(R/'summary.csv',index=False);np.savez_compressed(R/'predictions.npz',days=days[mask],truth=truth[mask],meter=meter[mask],prediction=pred[mask]);dump(R/'fit_records.json',records);print(summary,flush=True)
if __name__=='__main__':main()
