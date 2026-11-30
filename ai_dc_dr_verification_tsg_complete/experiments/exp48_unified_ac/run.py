#!/usr/bin/env python3
"""Fresh full-horizon electrical witnesses for every unified contract offer."""
from __future__ import annotations
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,importlib.util,copy,time,signal,io,warnings,argparse
from contextlib import redirect_stdout,redirect_stderr
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import pandas as pd
from scipy import sparse
P=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;O=P/'results/exp48_unified_ac';O.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(P/'code/src'),str(P/'vendor'),str(P/'experiments/exp33_spatial_contract')]
spec=importlib.util.spec_from_file_location('ac_physical_checks',P/'experiments/exp36_current_ac/run.py');legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
from aicdr.ac_common_domain import connected_outages
from pypower.case9 import case9
from pypower.idx_bus import BUS_I,BUS_TYPE,REF,PD,QD,VM,VA
from pypower.idx_gen import GEN_BUS,GEN_STATUS,PG
from pypower.idx_brch import BR_STATUS,RATE_A

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def protocol():return json.loads((HERE/'protocol.json').read_text())

def freeze():
    cfg=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text());pr=protocol();parent=P/'results/exp45_unified_contract'
    score=json.loads((parent/'scoring_manifest.json').read_text());assert sha(parent/'scored_offers.csv')==score['scored_sha256']
    plans=pd.read_csv(parent/'scored_offers.csv');base=legacy.benchmark_case();outages=[-1]+list(map(int,connected_outages(base)));cases={};ledger=[];parentrows=[]
    for i,r in enumerate(plans.to_dict('records')):
        pid=f"n{r['target_jobs']}_day{r['day']}_{r['regime']}_{r['method']}";parentrows.append(dict(parent=pid,**r))
        planned=P/r['trajectory_path'] if isinstance(r.get('trajectory_path'),str) else None
        realized=P/r['realized_path'] if isinstance(r.get('realized_path'),str) else None
        nt=0
        for layer,path in [('planning',planned),('realized',realized)]:
            ns=pr['planning_scenarios'] if layer=='planning' else 1
            if path is None:
                input_path=parent/'inputs'/f"n{r['target_jobs']}_day{r['day']}.npz"
                if input_path.exists():nt=len(np.load(input_path)['event'])
                ledger.append(dict(parent=pid,layer=layer,scenario=-1,role='unavailable',topology=-2,digest='',multiplicity=int(ns*2*len(outages)*nt),slots='[]',status='trajectory_unavailable'));continue
            expected=r['trajectory_sha256'] if layer=='planning' else r['realized_sha256'];assert sha(path)==expected
            z=dict(np.load(path));event=z['event'];nt=len(event)
            if layer=='planning':roles=[('no_event',z['reference_profiles'],z['reference_generation_mw']),('event',z['returned_profiles_mw'],z['event_generation_mw'])]
            else:roles=[('no_event',z['reference_profile'][None],z['reference_generation'][None]),('event',z['event_profile'][None],z['event_generation'][None])]
            bg=np.where(event,cfg['network_background_load_event_factor'],cfg['network_background_load_recovery_factor']);factor=next(x['branch_rating_factor'] for x in cfg['regimes'] if x['name']==r['regime'])
            for role,profiles,generation in roles:
                for s,(profile,pgs) in enumerate(zip(profiles,generation)):
                    for k in outages:
                        groups={}
                        for t in range(nt):
                            c=copy.deepcopy(base);c['bus'][:,PD]*=bg[t];c['bus'][:,QD]*=bg[t]
                            sites=np.asarray(cfg['network_site_bus_internal_indices'],int);np.add.at(c['bus'][:,PD],sites,profile[:,t]);np.add.at(c['bus'][:,QD],sites,profile[:,t]*np.tan(np.arccos(pr['power_factor'])))
                            c['branch'][:,RATE_A]*=factor;c['gen'][:,PG]=pgs[:,t]
                            if k>=0:c['branch'][k,BR_STATUS]=0.
                            digest=legacy.case_hash(c,pgs[:,t])
                            if digest not in cases:cases[digest]=(c,pgs[:,t].copy())
                            groups.setdefault(digest,[]).append(t)
                        for digest,slots in groups.items():ledger.append(dict(parent=pid,layer=layer,scenario=s,role=role,topology=k,digest=digest,multiplicity=len(slots),slots=json.dumps(slots),status='available'))
        if (i+1)%30==0:print('AC freeze',i+1,'/',len(plans),'unique',len(cases),flush=True)
    arrays={}
    for digest,(c,pg) in cases.items():
        for name in ('bus','gen','branch','gencost'):arrays[digest+'_'+name]=c[name]
        arrays[digest+'_shared_pg']=pg
    np.savez_compressed(O/'electrical_inputs.npz',**arrays)
    pd.DataFrame(ledger).to_parquet(O/'exposure_ledger.parquet',index=False);pd.DataFrame(parentrows).to_csv(O/'parent_offers.csv',index=False)
    dump(O/'input_freeze.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_sha256=sha(Path(__file__)),parent_score_sha256=sha(parent/'scoring_manifest.json'),inputs_sha256=sha(O/'electrical_inputs.npz'),ledger_sha256=sha(O/'exposure_ledger.parquet'),parent_sha256=sha(O/'parent_offers.csv'),parents=len(parentrows),unique_electrical_inputs=len(cases),declared_exposure_cells=int(sum(x['multiplicity'] for x in ledger)),topologies=outages,quantities_changed=False))
    print('AC input freeze',len(cases),'unique',flush=True)


def solve_one(payload):
    from pypower.runpf import runpf
    from pypower.runopf import runopf
    from pypower.ppoption import ppoption
    pr=payload['protocol'];case=payload['case'];pg=payload['shared_pg'];attempts=[];witness=None
    outcome=dict(certificate_success=0,outcome='numerical_unknown',limit_violation=0,numerical_unknown=1,solver_success=0)
    start=time.monotonic()
    def timeout(_a,_b):raise TimeoutError('Frozen electrical attempt limit')
    handler=signal.signal(signal.SIGALRM,timeout)
    for mode in ['native_voltage_pf','bounded_reactive_opf']:
        t=time.monotonic();record=dict(mode=mode);capture=io.StringIO()
        try:
            signal.setitimer(signal.ITIMER_REAL,pr['maximum_seconds_per_attempt'])
            c=copy.deepcopy(case)
            with redirect_stdout(capture),redirect_stderr(capture),warnings.catch_warnings(record=True):
                if mode=='native_voltage_pf':
                    result,success=runpf(c,ppoption(VERBOSE=0,OUT_ALL=0,PF_TOL=1e-9,PF_MAX_IT=50,ENFORCE_Q_LIMS=False))
                else:
                    nb=len(c['bus']);ng=len(c['gen']);ref=c['bus'][c['bus'][:,BUS_TYPE]==REF,BUS_I].astype(int);nonref=np.flatnonzero(~np.isin(c['gen'][:,GEN_BUS].astype(int),ref)&(c['gen'][:,GEN_STATUS]>0))
                    c['A']=sparse.csr_matrix((np.ones(len(nonref)),(np.arange(len(nonref)),2*nb+nonref)),shape=(len(nonref),2*nb+2*ng));c['l']=pg[nonref]/c['baseMVA'];c['u']=c['l'].copy()
                    result=runopf(c,ppoption(VERBOSE=0,OUT_ALL=0,OPF_ALG=560,OPF_VIOLATION=1e-8,PDIPM_FEASTOL=1e-8,PDIPM_MAX_IT=pr['maximum_iterations']));success=result.get('success',False)
            record['solver_success']=bool(success)
            if success:
                outcome=legacy.metrics(result,pg,pr);record['independent_outcome']=outcome['outcome']
                if outcome['certificate_success']:
                    witness={n:result[n] for n in ('bus','gen','branch')};coeff=case['gencost'][:,4:7];actual=result['gen'][:,PG];outcome['generation_cost_usd_per_hour']=float(np.sum(coeff[:,0]*actual**2+coeff[:,1]*actual+coeff[:,2]))
        except Exception as error:record['error']=type(error).__name__+': '+str(error)
        finally:signal.setitimer(signal.ITIMER_REAL,0)
        record['seconds']=time.monotonic()-t;attempts.append(record)
        if witness is not None:break
    signal.signal(signal.SIGALRM,handler)
    return dict(digest=payload['digest'],**outcome,seconds=time.monotonic()-start,attempts=attempts,witness=witness)


def solve(workers=2):
    pr=protocol();fr=json.loads((O/'input_freeze.json').read_text());assert sha(O/'electrical_inputs.npz')==fr['inputs_sha256'];assert sha(HERE/'protocol.json')==fr['protocol_sha256']
    z=np.load(O/'electrical_inputs.npz');digests=sorted({k.split('_')[0] for k in z.files});(O/'witnesses').mkdir(exist_ok=True)
    rows=pd.read_csv(O/'unique_results.csv').to_dict('records') if (O/'unique_results.csv').exists() else [];done={r['digest'] for r in rows};attempts=pd.read_json(O/'attempts.json').to_dict('records') if (O/'attempts.json').exists() else []
    started=time.monotonic()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures=[]
        for digest in digests:
            if digest in done:continue
            c={n:z[digest+'_'+n] for n in ('bus','gen','branch','gencost')};c.update(baseMVA=100.,version='2')
            futures.append(pool.submit(solve_one,dict(digest=digest,case=c,shared_pg=z[digest+'_shared_pg'],protocol=pr)))
        for i,f in enumerate(as_completed(futures),1):
            r=f.result();w=r.pop('witness');attempts.extend([dict(digest=r['digest'],**a) for a in r.pop('attempts')])
            if w is not None:np.savez_compressed(O/'witnesses'/(r['digest']+'.npz'),**w)
            rows.append(r)
            if i%50==0 or i==len(futures):
                pd.DataFrame(rows).to_csv(O/'unique_results.csv',index=False);dump(O/'attempts.json',attempts);print('AC solved',len(rows),'/',len(digests),round(len(rows)/len(digests)*100,1),'%',round(time.monotonic()-started,1),'seconds',flush=True)
    u=pd.DataFrame(rows);ledger=pd.read_parquet(O/'exposure_ledger.parquet');joined=ledger.merge(u,on='digest',how='left',validate='many_to_one');joined['certificate_success']=joined.certificate_success.fillna(0).astype(int)
    parents=pd.read_csv(O/'parent_offers.csv');out=[]
    for parent,g in joined.groupby('parent',sort=False):
        r=parents[parents.parent.eq(parent)].iloc[0].to_dict();r['strict_native_ac_admitted']=False
        for layer in ['planning','realized']:
            q=g[g.layer.eq(layer)];complete=bool(q.status.eq('available').all() and q.certificate_success.eq(1).all());r[layer+'_ac_complete']=complete;r[layer+'_ac_exposure_cells']=int(q.multiplicity.sum());r[layer+'_ac_certified_cells']=int((q.multiplicity*q.certificate_success).sum())
            if complete:
                q=q.copy();q['weighted_cost']=q.generation_cost_usd_per_hour*q.multiplicity*.25;cost=q.groupby(['scenario','topology','role']).weighted_cost.sum().unstack();saving=cost['no_event']-cost['event'];r[layer+'_minimum_ac_saving_usd']=float(saving.min());payment=10*(r['realized_paid_mwh'] if layer=='realized' else r['offered_quantity_mwh']);r[layer+'_minimum_ac_margin_usd']=float(saving.min()-r['resource_cost_usd']-payment)
        r['strict_native_ac_admitted']=bool(r.get('strict_native_dc_admitted',False) and r['planning_ac_complete'] and r['realized_ac_complete'] and r.get('planning_minimum_ac_margin_usd',-1)>0 and r.get('realized_minimum_ac_margin_usd',-1)>0);out.append(r)
    table=pd.DataFrame(out);table.to_csv(O/'admitted_offers.csv',index=False);table.groupby(['target_jobs','method','regime']).agg(offers=('day','size'),dc_admitted=('strict_native_dc_admitted','sum'),ac_admitted=('strict_native_ac_admitted','sum')).reset_index().to_csv(O/'admission_summary.csv',index=False)
    dump(O/'summary.json',dict(parents=len(table),unique_electrical_inputs=len(u),certified_inputs=int(u.certificate_success.sum()),declared_exposure_cells=int(joined.multiplicity.sum()),certified_exposure_cells=int((joined.multiplicity*joined.certificate_success).sum()),strict_native_ac_admissions=int(table.strict_native_ac_admitted.sum()),independent_admitted_conditions=table[table.strict_native_ac_admitted][['day','regime','target_jobs']].drop_duplicates().to_dict('records'),maximum_apparent_loading=float(u.maximum_apparent_line_loading.max()),maximum_nodal_residual_mva=float(u.maximum_nodal_balance_residual_mva.max()),maximum_nonreference_pg_deviation_mw=float(u.maximum_nonreference_active_plan_deviation_mw.max()),elapsed_seconds=time.monotonic()-started,workers=workers,threads=1,all_offers_retained=True,input_freeze_sha256=sha(O/'input_freeze.json'),results_sha256=sha(O/'unique_results.csv')))
    print(table.groupby(['target_jobs','method','regime']).strict_native_ac_admitted.agg(['size','sum']).to_string(),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--stage',choices=['freeze','solve','all'],required=True);ap.add_argument('--workers',type=int,default=2);a=ap.parse_args()
    if not 1<=a.workers<=2:raise ValueError('At most two single-thread AC workers')
    if a.stage in ('freeze','all'):freeze()
    if a.stage in ('solve','all'):solve(a.workers)
