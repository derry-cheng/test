#!/usr/bin/env python3
"""Simultaneous date-block risk over the entire frozen quote/envelope family."""
from common import *
import numpy as np,pandas as pd
from aicdr.revision.grouped_risk import certify_grouped_paid_risk
R=O/'paid_risk';R.mkdir(exist_ok=True)
def main():
 d=pd.read_csv(O/'credit_frontier/scored_contracts.csv')
 key=['data_domain','service_scope','method','envelope','radius','quote_mwh']
 policies=d[key].drop_duplicates().sort_values(key).reset_index(drop=True);policies['policy']=np.arange(len(policies))
 d=d.merge(policies,on=key,validate='many_to_one')
 index=pd.MultiIndex.from_product([range(56,121),['congested','nominal']],names=['day','regime'])
 d['loss']=np.where(d.observed_complete,d.observed_paid_excess_mwh,np.nan)
 losses=d.pivot(index=['day','regime'],columns='policy',values='loss').reindex(index).to_numpy().reshape(65,2,-1)
 admits=d.pivot(index=['day','regime'],columns='policy',values='commit_pre').reindex(index).to_numpy(bool).reshape(65,2,-1)
 bounds=policies.quote_mwh.to_numpy();result=certify_grouped_paid_risk(losses,admits,contract_bound=bounds,delta_risk=.05,gamma=.9)
 np.savez_compressed(R/'prefix_certificates.npz',**{k:v for k,v in result.items() if isinstance(v,np.ndarray)},physical_bounds_mwh=bounds)
 policies['commitments']=result['admitted_count'][-1]
 policies['unknown_commitments']=result['missing_labels'][-1]
 policies['mean_upper_mwh']=result['mean_upper'][-1]
 policies['tail_upper_mwh']=result['cvar_upper'][-1]
 policies['worst_completion_empirical_mean_mwh']=np.divide(np.where(np.isnan(losses),bounds,losses).__mul__(admits).sum((0,1)),result['admitted_count'][-1],out=np.full(len(policies),np.nan),where=result['admitted_count'][-1]>0)
 policies['physical_scope']='declared task-power box, not validated facility meter'
 policies.to_csv(R/'summary.csv',index=False)
 dump(R/'manifest.json',dict(policies=len(policies),dates=65,opportunities_per_date=2,simultaneous_error_probability=.05,tail_confidence=.9,source_sha256=sha(__file__),scoring_sha256=sha(O/'credit_frontier/scored_contracts.csv'),future_single_date_guarantee=False,unknown_kept_at_quote=True))
 print(policies.query("data_domain=='prepositioned' and service_scope=='site0' and envelope=='coupled' and radius==.05 and quote_mwh==.01 and method=='ProposedSpatial'").to_string(index=False),flush=True)
if __name__=='__main__':main()
