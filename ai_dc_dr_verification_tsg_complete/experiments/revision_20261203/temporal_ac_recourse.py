#!/usr/bin/env python3
"""Verify unchanged tasks using jointly ramp-constrained AC loss recourse.

All planning and realized profiles from the external-quantity and calendar
panels enter. No quantity, task assignment, risk budget, or physical ramp
limit is changed. Native upward generation headroom supplies positive losses.
"""
from pathlib import Path
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import argparse,hashlib,json,sys,time,signal,multiprocessing as mp
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
O=P/'results/revision_20261203/temporal_ac_recourse';D=P/'results/revision_20261203/external_ac'
sys.path[:0]=[str(P/'code/src'),str(P/'vendor')]
from aicdr.revision.temporal_ac import state_model,solve_temporal_ac

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(path,x):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def freeze():
    O.mkdir(parents=True,exist_ok=True)
    protocol=dict(version='2026-12-03-temporal-ac-loss-recourse',parent_domain='All 738 previously frozen offers',ramp_fraction=.12,
      active_recourse='For every generator: preventive Pg <= actual AC Pg <= native Pmax. Positive corrections sum to losses. Native Q, voltage and branch constraints apply.',
      commitment='Planning task/risk/accuracy requirements, complete planning AC recourse and positive same-topology full-cycle value; realized labels do not select commitments.',
      objective='Native quadratic generation cost across all event and recovery intervals; local numerical optimum is not labeled globally optimal.',
      state_compression='Identical loads and numerical Pg-state indices (1e-5 MW) share controls. Physical loads and componentwise maximum Pg floors remain unrounded, and every original interval and ramp is checked. Conservative witness restriction; expand on numerical failure.',
      maximum_seconds_per_program=30,maximum_iterations=100,workers=6,threads=1,previous_test_exposure=True,
      selection='Every returned role, scenario, fixed topology and complete time horizon, regardless of admission or realized outcome',
      original_pointwise_check='Retained separately; fixed-reference loss recourse passes pointwise AC checks but exceeds original ramp limits.',
      physical_tolerances=dict(balance_mva=1e-5,generator_mw_mvar=1e-5,ramp_mw=1e-5,voltage_pu=1e-6,apparent_loading_fraction=1e-6),
      published_basis='MATPOWER extended AC OPF with native user linear generator-ramp inequalities')
    dump(O/'protocol.json',protocol)
    ledger=pd.read_parquet(D/'exposure_ledger.parquet');z=np.load(D/'electrical_inputs.npz');x=z['descriptors'];lookup={str(v):i for i,v in enumerate(z['digests'])}
    models={};links=[];arrays=[];offsets=[0]
    for j,(key,g) in enumerate(ledger[ledger.status.eq('available')].groupby(['parent','layer','scenario','role','topology'],sort=False)):
        pairs=sorted([(int(t),lookup[str(r.digest)]) for r in g.itertuples() for t in json.loads(r.slots)])
        if not np.array_equal(np.asarray([a[0] for a in pairs]),np.arange(len(pairs))):raise ValueError('Incomplete time horizon')
        rows=x[np.asarray([a[1] for a in pairs])];loads,floor,counts,edges,inverse=state_model(rows)
        h=hashlib.sha256()
        for a in (loads,floor,counts,edges,rows[0,-2:]):
            h.update(str((a.shape,a.dtype.str)).encode());h.update(a.tobytes())
        digest=h.hexdigest()
        if digest not in models:
            model=len(models);models[digest]=model;arrays.append(rows);offsets.append(offsets[-1]+len(rows))
        links.append(dict(parent=key[0],layer=key[1],scenario=int(key[2]),role=key[3],topology=int(key[4]),model=models[digest],digest=digest,intervals=len(rows),states=len(loads)))
        if (j+1)%2000==0:print('Frozen temporal paths',j+1,'; independent programs',len(models),flush=True)
    np.savez_compressed(O/'inputs.npz',rows=np.vstack(arrays),offsets=np.asarray(offsets),digests=np.asarray(list(models),dtype='U64'))
    pd.DataFrame(links).to_csv(O/'path_ledger.csv',index=False)
    dump(O/'input_freeze.json',dict(paths=len(links),independent_programs=len(models),offers=738,source_sha256=sha(Path(__file__)),model_source_sha256=sha(P/'code/src/aicdr/revision/temporal_ac.py'),protocol_sha256=sha(O/'protocol.json'),inputs_sha256=sha(O/'inputs.npz'),path_ledger_sha256=sha(O/'path_ledger.csv'),parent_inputs_sha256=sha(D/'input_freeze.json'),parent_score_sha256=sha(D/'parent_offers.csv'),quantities_and_tasks_unchanged=True))
    print('Frozen',len(links),'paths,',len(models),'independent temporal programs',flush=True)

def task(payload):
    index,digest,rows=payload;start=time.monotonic();attempts=[];w=None;best=dict(certificate_success=False,outcome='no_feasible_witness')
    def timeout(*_):raise TimeoutError('Frozen temporal AC solve budget')
    old=signal.signal(signal.SIGALRM,timeout)
    try:
      for aggregate in (True,False):
        remaining=30-(time.monotonic()-start)
        if remaining<=.1:break
        signal.setitimer(signal.ITIMER_REAL,remaining)
        try:
          m,candidate=solve_temporal_ac(rows,aggregate=aggregate,ramp_fraction=.12,max_iterations=100)
          attempts.append(dict(m));best=m
          if m['certificate_success']:w=candidate;best['outcome']='certified';break
        except Exception as e:attempts.append(dict(aggregate=aggregate,error=type(e).__name__,detail=str(e)))
        finally:signal.setitimer(signal.ITIMER_REAL,0)
    finally:signal.signal(signal.SIGALRM,old)
    best.update(model=int(index),digest=digest,elapsed_seconds_total=time.monotonic()-start)
    return best,attempts,w

def solve(workers=6):
    if not 1<=workers<=6:raise ValueError('At most six single-thread numerical workers')
    fr=json.loads((O/'input_freeze.json').read_text())
    assert sha(O/'inputs.npz')==fr['inputs_sha256']
    assert sha(P/'code/src/aicdr/revision/temporal_ac.py')==fr['model_source_sha256']
    z=np.load(O/'inputs.npz');rows=z['rows'];offsets=z['offsets'];digests=z['digests'];n=len(digests)
    cache={int(r['model']):r for r in json.loads((O/'results.json').read_text())} if (O/'results.json').exists() else {}
    attempts=json.loads((O/'attempts.json').read_text()) if (O/'attempts.json').exists() else []
    todo=[i for i in range(n) if i not in cache]
    def payload():
        for i in todo:yield i,str(digests[i]),rows[offsets[i]:offsets[i+1]]
    with mp.get_context('spawn').Pool(workers,maxtasksperchild=50) as pool:
      for j,(m,a,w) in enumerate(pool.imap_unordered(task,payload(),chunksize=1),1):
        i=m['model'];digest=m['digest'];cache[i]=m
        attempts.extend([dict(model=i,**v) for v in a])
        if w is not None:
            path=O/'witnesses'/digest[:2]/(digest+'.npz');path.parent.mkdir(parents=True,exist_ok=True)
            np.savez_compressed(path,**w,input_digest=np.asarray(digest))
            m['witness_path']=str(path.relative_to(P));m['witness_sha256']=sha(path)
        if j%50==0 or j==len(todo):
            dump(O/'results.json',list(cache.values()));dump(O/'attempts.json',attempts)
            print('Temporal AC',len(cache),'/',n,'certified',sum(bool(r['certificate_success']) for r in cache.values()),flush=True)
    results=pd.DataFrame([cache[i] for i in range(n)]);results.to_csv(O/'results.csv',index=False)
    ledger=pd.read_csv(O/'path_ledger.csv').merge(results,on=['model','digest'],how='left',validate='many_to_one')
    parents=pd.read_csv(D/'parent_offers.csv').set_index('parent');out=[]
    for parent,base in parents.iterrows():
        r=base.to_dict();r['parent']=parent;g=ledger[ledger.parent.eq(parent)]
        for layer in ('planning','realized'):
            q=g[g.layer.eq(layer)];ns=8 if layer=='planning' else 1
            complete=bool(len(q)==ns*2*7 and q.certificate_success.eq(True).all())
            r[layer+'_temporal_ac_complete']=complete
            if complete:
                costs=q.pivot(index=['scenario','topology'],columns='role',values='generation_cost_usd')
                saving=costs['no_event']-costs['event']
                r[layer+'_minimum_ac_saving_usd']=float(saving.min())
                payment=10*(r['realized_paid_mwh'] if layer=='realized' else r['offered_quantity_mwh'])
                r[layer+'_minimum_ac_margin_usd']=float(saving.min()-r['resource_cost_usd']-payment)
        r['commit_pre']=bool(r.get('planned_contract_admitted',False) and r['planning_temporal_ac_complete'] and r.get('planning_minimum_ac_margin_usd',-1)>0)
        r['strict_native_ac_admitted']=bool(r['commit_pre'] and r.get('strict_native_dc_admitted',False) and r['realized_temporal_ac_complete'] and r.get('realized_minimum_ac_margin_usd',-1)>0)
        out.append(r)
    table=pd.DataFrame(out);table.to_csv(O/'admitted_offers.csv',index=False);records=[]
    for (target,method),g in table.groupby(['target_jobs','method']):
        c=g[g.commit_pre];obs=c[c.score_status.eq('complete')];n=len(c);m=len(obs)
        v=int((obs.full_service.eq(True)&obs.realized_temporal_ac_complete.eq(True)).sum())
        records.append(dict(target_jobs=int(target),method=method,offers=len(g),returned=int(g.returned.eq(True).sum()),commitments=n,complete_outcomes=m,unknown_outcomes=n-m,verified_deliveries=v,delivery_rate_lower=v/n if n else None,delivery_rate_upper=(v+n-m)/n if n else None,settled=int(g.strict_native_ac_admitted.sum()),settled_energy_mwh=float(g.loc[g.strict_native_ac_admitted,'offered_quantity_mwh'].sum()),committed_energy_mwh=float(c.offered_quantity_mwh.sum()),ac_valued_outcomes=int(obs.realized_minimum_ac_margin_usd.notna().sum()),observed_ac_margin_subtotal_usd=float(obs.realized_minimum_ac_margin_usd.sum())))
    pd.DataFrame(records).to_csv(O/'decision_time_summary.csv',index=False)
    summary=dict(offers=len(table),distinct_programs=len(results),certified_programs=int(results.certificate_success.sum()),temporal_paths=len(ledger),certified_paths=int(ledger.certificate_success.sum()),maximum_ramp_violation_mw=float(results.loc[results.certificate_success,'maximum_ramp_violation_mw'].max()),maximum_nodal_residual_mva=float(results.loc[results.certificate_success,'maximum_nodal_residual_mva'].max()),maximum_apparent_loading=float(results.loc[results.certificate_success,'maximum_apparent_loading'].max()),maximum_downward_recourse_violation_mw=float(results.loc[results.certificate_success,'maximum_downward_recourse_violation_mw'].max()),strict_admissions=int(table.strict_native_ac_admitted.sum()),workers=workers,threads=1,global_ac_optimality_claimed=False,inputs_sha256=fr['inputs_sha256'],results_sha256=sha(O/'results.csv'),fixed_task_assignments_preserved=True)
    dump(O/'summary.json',summary);print(pd.DataFrame(records).to_string(index=False),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['freeze','solve','all'],default='all');a.add_argument('--workers',type=int,default=6);p=a.parse_args()
    if p.stage in ('freeze','all'):freeze()
    if p.stage in ('solve','all'):solve(p.workers)
