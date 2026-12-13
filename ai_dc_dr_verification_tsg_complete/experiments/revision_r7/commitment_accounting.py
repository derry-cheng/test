#!/usr/bin/env python3
"""Partial identification and prepositioning costs on every retained commitment."""
from common import *
import numpy as np,pandas as pd
from pypower.case9 import case9
R=O/'accounting';R.mkdir(exist_ok=True)

def main():
    path=P/'results/revision_r4/credit_frontier/scored_contracts.csv';df=pd.read_csv(path)
    d=df.query("envelope=='coupled' and radius==.05").copy();rows=[];detail=[];cases=case9();gen=cases['gen'];co=cases['gencost'][:,4:7]
    lowpg=np.clip(-co[:,1]/(2*co[:,0]),gen[:,9],gen[:,8]);cmin=np.sum(co[:,0]*lowpg**2+co[:,1]*lowpg+co[:,2]);cmax=np.sum(np.maximum(co[:,0]*gen[:,9]**2+co[:,1]*gen[:,9]+co[:,2],co[:,0]*gen[:,8]**2+co[:,1]*gen[:,8]+co[:,2]))
    for key,g in d.groupby(['data_domain','service_scope','quote_mwh','method']):
        comm=g[g.commit_pre];obs=comm[comm.observed_complete];missing=comm[~comm.observed_complete];net=float(obs.portfolio_net_usd.sum());lb=net;ub=net;copy_all=copy_obs=0.;absent=0
        for _,r in comm.iterrows():
            p=P/r.plan_path
            if not p.exists():absent+=1;continue
            z=np.load(p);move=z['destinations']!=z['origin'];scale=80000/8
            gib=float(4*scale*np.sum(z['requested_gpus'][move]));copy_all+=gib
            if r.observed_complete:copy_obs+=gib
            else:
                spread=float((cmax-cmin)*.25*len(z['event']));resource=float(z['resource_cost_usd']);lo=-spread-resource-10*r.quote_mwh;hi=spread-resource;lb+=lo;ub+=hi
                detail.append(dict(data_domain=key[0],service_scope=key[1],quote=key[2],method=key[3],day=int(r.day),regime=r.regime,net_lower_usd=lo,net_upper_usd=hi,reason='missing source telemetry; physical finite-cost enclosure',plan_path=r.plan_path))
        rows.append(dict(data_domain=key[0],service_scope=key[1],quote=key[2],method=key[3],offers=len(g),commitments=len(comm),observed=len(obs),unknown=len(missing),settlements=int(g.full_settlement.sum()),settlement_lower=int(g.full_settlement.sum()),settlement_upper=int(g.full_settlement.sum()+len(missing)),observed_net_usd=net,all_commitment_net_lower_usd=lb if not absent else None,all_commitment_net_upper_usd=ub if not absent else None,copy_gib_committed=copy_all,copy_gib_observed=copy_obs,absent_plan_count=absent))
    summary=pd.DataFrame(rows);summary.to_csv(R/'summary.csv',index=False);pd.DataFrame(detail).to_csv(R/'unresolved_bounds.csv',index=False)
    pair=[]
    for key,g in summary.groupby(['data_domain','service_scope','quote']):
        a=g[g.method=='ProposedSpatial'].iloc[0]
        for control in ['ProposedFixed','DCMarketSpatial','PooledSpatial']:
            b=g[g.method==control].iloc[0];dobs=a.observed_net_usd-b.observed_net_usd;bytesdiff=a.copy_gib_observed-b.copy_gib_observed
            pair.append(dict(data_domain=key[0],service_scope=key[1],quote=key[2],control=control,settlement_gain_lower=int(a.settlement_lower-b.settlement_upper),settlement_gain_upper=int(a.settlement_upper-b.settlement_lower),observed_net_gain_usd=dobs,full_net_gain_lower_usd=a.all_commitment_net_lower_usd-b.all_commitment_net_upper_usd,full_net_gain_upper_usd=a.all_commitment_net_upper_usd-b.all_commitment_net_lower_usd,incremental_observed_copy_gib=bytesdiff,observed_copy_break_even_usd_per_gib=dobs/bytesdiff if bytesdiff>0 else None))
    pd.DataFrame(pair).to_csv(R/'pairwise.csv',index=False)
    dump(R/'manifest.json',dict(source_sha256=sha(path),source_unchanged=True,policies=len(summary),unresolved_policy_exposures=len(detail),cmin_usd_hour=float(cmin),cmax_usd_hour=float(cmax),missing_economics_imputed=False,copy_cost_scope='each benchmark offer, copied GPU input 4 GiB/native GPU times 80000/8 replicas; observed-only threshold distinct from full-ledger identification'))
    print(pd.DataFrame(pair).query("data_domain=='prepositioned' and service_scope=='site0' and quote==.01").to_string(index=False))
if __name__=='__main__':main()
