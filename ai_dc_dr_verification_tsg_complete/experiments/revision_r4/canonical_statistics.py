#!/usr/bin/env python3
"""One frozen paired resampling array drives every manuscript interval."""
from common import *
import numpy as np,pandas as pd
R=O/'statistics';R.mkdir(exist_ok=True)

def main():
 cfg=frozen_protocol();rng=np.random.default_rng(20261209)
 days=np.arange(56,121);n=len(days);rep=2000;length=7
 starts=rng.integers(0,n,size=(rep,int(np.ceil(n/length))))
 idx=((starts[:,:,None]+np.arange(length))%n).reshape(rep,-1)[:,:n]
 index_file=R/'bootstrap_indices.npz'
 if index_file.exists():
  assert np.array_equal(np.load(index_file)['indices'],idx)
 else:np.savez_compressed(index_file,indices=idx,source_days=days)
 d=pd.read_csv(O/'credit_frontier/scored_contracts.csv')
 d=d[d.radius.eq(.05)&d.envelope.eq('coupled')]
 d['settled_energy_mwh']=d.full_settlement.astype(float)*d.quote_mwh
 d['commitment_count']=d.commit_pre.astype(float)
 d['unknown_count']=(d.commit_pre & ~d.observed_complete).astype(float)
 d['net_observed_usd']=d.portfolio_net_usd.fillna(0.)
 rows=[]
 for (domain,scope,quote),g in d.groupby(['data_domain','service_scope','quote_mwh']):
  for control in ['ProposedFixed','JointSpatial','PooledSpatial','DCMarketSpatial']:
   for metric in ['settled_energy_mwh','commitment_count','unknown_count','net_observed_usd']:
    pivot=g[g.method.isin(['ProposedSpatial',control])].groupby(['day','method'])[metric].sum().unstack(fill_value=0).reindex(days,fill_value=0)
    delta=(pivot['ProposedSpatial']-pivot[control]).to_numpy();draws=delta[idx].sum(axis=1)
    lo,hi=np.quantile(draws,[.025,.975])
    rows.append(dict(data_domain=domain,service_scope=scope,quote_mwh=quote,method='ProposedSpatial',control=control,metric=metric,difference=float(delta.sum()),lower95=float(lo),upper95=float(hi),dates=n,paired_conditions=130,seed=20261209,block_days=length,bootstrap_samples=rep,unknown_economics_imputed=False))
 pd.DataFrame(rows).to_csv(R/'paired_intervals.csv',index=False)
 # Contrast physical dependency on the same planning population.
 c=pd.read_csv(O/'credit_frontier/candidate_capacity.csv');v=c[c.eligible]
 out=[]
 for radius,g in v.groupby('radius'):
  diff=g.coupled_capacity_mwh-g.independent_capacity_mwh
  out.append(dict(radius=radius,eligible_records=len(g),strict_improvements=int((diff>1e-9).sum()),minimum_difference_mwh=float(diff.min()),mean_difference_mwh=float(diff.mean()),maximum_difference_mwh=float(diff.max())))
 pd.DataFrame(out).to_csv(R/'support_dominance.csv',index=False)
 # Original versus revised CI is recomputed from one seed, not copied.
 old=pd.read_csv(P/'results/revision_20261209/evidence/scored_offers.csv')
 old=old[old.target_jobs.eq(8)&old.data_domain.eq('prepositioned')&old.service_scope.eq('site0')&old.method.isin(['ProposedSpatial','ProposedFixed'])]
 old['energy']=old.settled.astype(float)*old.offered_quantity_mwh
 pp=old.groupby(['day','method']).energy.sum().unstack(fill_value=0).reindex(days,fill_value=0)
 dd=(pp.ProposedSpatial-pp.ProposedFixed).to_numpy()
 dump(R/'legacy_interval_reconciled.json',dict(point=float(dd.sum()),lower95=float(np.quantile(dd[idx].sum(1),.025)),upper95=float(np.quantile(dd[idx].sum(1),.975)),seed=20261209,same_resampling_as_revised=True))
 dump(R/'manifest.json',dict(indices_sha256=sha(R/'bootstrap_indices.npz'),scored_sha256=sha(O/'credit_frontier/scored_contracts.csv'),paired_sha256=sha(R/'paired_intervals.csv'),source_sha256=sha(__file__),seed=20261209,interval_scope='source-date paired retrospective panel; previously exposed dates'))
 print('Canonical paired intervals',len(rows),flush=True)
if __name__=='__main__':main()
