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


def base_fingerprint(base):
    h=hashlib.sha256()
    for k in ('bus','gen','branch','gencost'):
        h.update(np.asarray(base[k],dtype=np.float64).tobytes())
    h.update(np.asarray([base['baseMVA']],dtype=np.float64).tobytes())
    return h.digest()


def freeze():
    cfg=json.loads((P/'experiments/exp33_spatial_contract/protocol.json').read_text())
    pr=protocol();parent=P/pr.get('parent_result_directory','results/exp45_unified_contract')
    score=json.loads((parent/'scoring_manifest.json').read_text())
    assert sha(parent/'scored_offers.csv')==score['scored_sha256']
    plans=pd.read_csv(parent/'scored_offers.csv');base=legacy.benchmark_case()
    outages=[-1]+list(map(int,connected_outages(base)))
    fingerprint=base_fingerprint(base);cases={};ledger=[];parentrows=[]
    for i,r in enumerate(plans.to_dict('records')):
        pid=f"n{r['target_jobs']}_day{r['day']}_{r['regime']}_{r['method']}"
        parentrows.append(dict(parent=pid,**r))
        planned=P/r['trajectory_path'] if isinstance(r.get('trajectory_path'),str) else None
        realized=P/r['realized_path'] if isinstance(r.get('realized_path'),str) else None
        for layer,path in [('planning',planned),('realized',realized)]:
            ns=pr['planning_scenarios'] if layer=='planning' else 1
            if path is None:
                ip=parent/'inputs'/f"n{r['target_jobs']}_day{r['day']}.npz"
                nt=len(np.load(ip)['event']) if ip.exists() else 0
                ledger.append(dict(parent=pid,layer=layer,scenario=-1,role='unavailable',topology=-2,
                    digest='',multiplicity=int(ns*2*len(outages)*nt),slots='[]',status='trajectory_unavailable'))
                continue
            expected=r['trajectory_sha256'] if layer=='planning' else r['realized_sha256']
            assert sha(path)==expected
            z=dict(np.load(path));event=z['event'];nt=len(event)
            if layer=='planning':
                roles=[('no_event',z['reference_profiles'],z['reference_generation_mw']),
                       ('event',z['returned_profiles_mw'],z['event_generation_mw'])]
            else:
                roles=[('no_event',z['reference_profile'][None],z['reference_generation'][None]),
                       ('event',z['event_profile'][None],z['event_generation'][None])]
            bg=np.where(event,cfg['network_background_load_event_factor'],cfg['network_background_load_recovery_factor'])
            factor=next(x['branch_rating_factor'] for x in cfg['regimes'] if x['name']==r['regime'])
            sites=np.asarray(cfg['network_site_bus_internal_indices'],int)
            for role,profiles,generation in roles:
                for s,(profile,pgs) in enumerate(zip(profiles,generation)):
                    pp=bg[:,None]*base['bus'][:,PD];qq=bg[:,None]*base['bus'][:,QD]
                    for d,bus in enumerate(sites):
                        pp[:,bus]+=profile[d];qq[:,bus]+=profile[d]*np.tan(np.arccos(pr['power_factor']))
                    electrical=np.c_[pp,qq,pgs.T,np.full(nt,factor)]
                    unique,inverse=np.unique(electrical,axis=0,return_inverse=True)
                    groups=[np.flatnonzero(inverse==j).tolist() for j in range(len(unique))]
                    for k in outages:
                        for row,slots in zip(unique,groups):
                            descriptor=np.r_[row,float(k)].astype(np.float64)
                            digest=hashlib.sha256(fingerprint+descriptor.tobytes()).hexdigest()
                            cases.setdefault(digest,descriptor)
                            ledger.append(dict(parent=pid,layer=layer,scenario=s,role=role,topology=k,
                                digest=digest,multiplicity=len(slots),slots=json.dumps(slots),status='available'))
        if (i+1)%30==0:print('AC input inventory',i+1,'/',len(plans),'unique',len(cases),flush=True)
    digests=sorted(cases)
    np.savez_compressed(O/'electrical_inputs.npz',digests=np.asarray(digests,dtype='U64'),
                        descriptors=np.stack([cases[k] for k in digests]),base_fingerprint=np.asarray(fingerprint.hex()))
    pd.DataFrame(ledger).to_parquet(O/'exposure_ledger.parquet',index=False)
    pd.DataFrame(parentrows).to_csv(O/'parent_offers.csv',index=False)
    dump(O/'input_freeze.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_sha256=sha(Path(__file__)),
        batch_source_sha256=sha(P/'code/src/aicdr/batched_ac.py'),parent_score_sha256=sha(parent/'scoring_manifest.json'),
        inputs_sha256=sha(O/'electrical_inputs.npz'),ledger_sha256=sha(O/'exposure_ledger.parquet'),
        parent_sha256=sha(O/'parent_offers.csv'),parents=len(parentrows),unique_electrical_inputs=len(cases),
        declared_exposure_cells=int(sum(x['multiplicity'] for x in ledger)),topologies=outages,quantities_changed=False,
        representation='Exact float64 nodal P,Q, generator P, rating factor and topology; immutable case9 arrays are bound by base_fingerprint',
        approximation_or_input_rounding=False))
    print('AC input freeze complete:',len(cases),'unique inputs',flush=True)


def electrical_case(row):
    case=legacy.benchmark_case();case['bus'][:,PD]=row[:9];case['bus'][:,QD]=row[9:18]
    pg=row[18:21].copy();case['gen'][:,PG]=pg;case['branch'][:,RATE_A]*=row[-2]
    if int(row[-1])>=0:case['branch'][int(row[-1]),BR_STATUS]=0.
    return case,pg


def finalize(rows, started, workers):
    u=pd.DataFrame(rows);u.to_csv(O/'unique_results.csv',index=False)
    ledger=pd.read_parquet(O/'exposure_ledger.parquet')
    joined=ledger.merge(u,on='digest',how='left',validate='many_to_one')
    joined['certificate_success']=joined.certificate_success.fillna(0).astype(int)
    parents=pd.read_csv(O/'parent_offers.csv').set_index('parent');out=[]
    for parent,g in joined.groupby('parent',sort=False):
        r=parents.loc[parent].to_dict();r['parent']=parent;r['strict_native_ac_admitted']=False
        for layer in ['planning','realized']:
            q=g[g.layer.eq(layer)]
            complete=bool(len(q)>0 and q.status.eq('available').all() and q.certificate_success.eq(1).all())
            r[layer+'_ac_complete']=complete
            r[layer+'_ac_exposure_cells']=int(q.multiplicity.sum())
            r[layer+'_ac_certified_cells']=int((q.multiplicity*q.certificate_success).sum())
            if complete:
                q=q.copy();q['weighted_cost']=q.generation_cost_usd_per_hour*q.multiplicity*.25
                cost=q.groupby(['scenario','topology','role']).weighted_cost.sum().unstack()
                saving=cost['no_event']-cost['event'];r[layer+'_minimum_ac_saving_usd']=float(saving.min())
                payment=10*(r['realized_paid_mwh'] if layer=='realized' else r['offered_quantity_mwh'])
                r[layer+'_minimum_ac_margin_usd']=float(saving.min()-r['resource_cost_usd']-payment)
        r['strict_native_ac_admitted']=bool(r.get('strict_native_dc_admitted',False) and
            r['planning_ac_complete'] and r['realized_ac_complete'] and
            r.get('planning_minimum_ac_margin_usd',-1)>0 and r.get('realized_minimum_ac_margin_usd',-1)>0)
        out.append(r)
    table=pd.DataFrame(out);table.to_csv(O/'admitted_offers.csv',index=False)
    table.groupby(['target_jobs','method','regime']).agg(offers=('day','size'),
        dc_admitted=('strict_native_dc_admitted','sum'),ac_admitted=('strict_native_ac_admitted','sum')).reset_index().to_csv(O/'admission_summary.csv',index=False)
    dump(O/'summary.json',dict(parents=len(table),unique_electrical_inputs=len(u),
        certified_inputs=int(u.certificate_success.sum()),declared_exposure_cells=int(joined.multiplicity.sum()),
        certified_exposure_cells=int((joined.multiplicity*joined.certificate_success).sum()),
        strict_native_ac_admissions=int(table.strict_native_ac_admitted.sum()),
        independent_admitted_conditions=table[table.strict_native_ac_admitted][['day','regime','target_jobs']].drop_duplicates().to_dict('records'),
        maximum_apparent_loading=float(u.maximum_apparent_line_loading.max()),
        maximum_nodal_residual_mva=float(u.maximum_nodal_balance_residual_mva.max()),
        maximum_nonreference_pg_deviation_mw=float(u.maximum_nonreference_active_plan_deviation_mw.max()),
        elapsed_seconds=time.monotonic()-started,workers=workers,threads=1,all_offers_retained=True,
        input_freeze_sha256=sha(O/'input_freeze.json'),results_sha256=sha(O/'unique_results.csv')))
    print(table.groupby(['target_jobs','method','regime']).strict_native_ac_admitted.agg(['size','sum']).to_string(),flush=True)


def solve(workers=4):
    from aicdr.batched_ac import native_voltage_batch
    pr=protocol();fr=json.loads((O/'input_freeze.json').read_text())
    assert sha(O/'electrical_inputs.npz')==fr['inputs_sha256']
    assert sha(HERE/'protocol.json')==fr['protocol_sha256']
    assert sha(P/'code/src/aicdr/batched_ac.py')==fr['batch_source_sha256']
    z=np.load(O/'electrical_inputs.npz');x=z['descriptors'];digests=z['digests'];started=time.monotonic()
    n=len(x);metrics={};v=np.empty((n,9),complex);pg=np.empty((n,3));qg=np.empty((n,3))
    audits=[]
    if not (O/'native_results.csv').exists():
        for topology in sorted(set(x[:,-1].astype(int))):
            indices=np.flatnonzero(x[:,-1]==topology);base=legacy.benchmark_case()
            if topology>=0:base['branch'][topology,BR_STATUS]=0.
            for offset in range(0,len(indices),512):
                ix=indices[offset:offset+512];batch=native_voltage_batch(base,x[ix,:9],x[ix,9:18],x[ix,18:21],x[ix,-2])
                v[ix]=batch['voltage'];pg[ix]=batch['pg'];qg[ix]=batch['qg']
                for name,value in batch.items():
                    if np.ndim(value)==1:
                        if name not in metrics:metrics[name]=np.empty(n,dtype=np.asarray(value).dtype)
                        metrics[name][ix]=value
            print('Native AC topology',topology,'complete:',len(indices),'inputs',flush=True)
        rows=pd.DataFrame(metrics);rows.insert(0,'digest',digests)
        rows['solver_success']=rows.converged.astype(int)
        rows['numerical_unknown']=(~rows.converged).astype(int)
        rows['limit_violation']=(rows.converged & ~rows.certificate_success).astype(int)
        rows['outcome']=np.where(rows.certificate_success,'certified',np.where(rows.converged,'converged_limit_violation','numerical_unknown'))
        rows['certificate_success']=rows.certificate_success.astype(int)
        rows['method']='batched_native_voltage_newton'
        rows.to_csv(O/'native_results.csv',index=False)
        np.savez_compressed(O/'native_witnesses.npz',digests=digests,voltage=v,pg=pg,qg=qg,
                            input_sha256=np.asarray(fr['inputs_sha256']))
        from pypower.runpf import runpf
        from pypower.ppoption import ppoption
        for i in np.unique(np.linspace(0,n-1,min(210,n),dtype=int)):
            case,shared=electrical_case(x[i]);r,success=runpf(case,ppoption(VERBOSE=0,OUT_ALL=0,PF_TOL=1e-10))
            dv=float(np.max(abs(v[i]-r['bus'][:,VM]*np.exp(1j*np.deg2rad(r['bus'][:,VA])))))
            dp=float(np.max(abs(pg[i]-r['gen'][:,PG])))
            if bool(success) and bool(rows.iloc[i].converged) and (dv>1e-7 or dp>1e-5):
                raise ArithmeticError('Batched and independent Newton solvers disagree')
            audits.append(dict(digest=str(digests[i]),individual_success=bool(success),
                               voltage_difference_pu=dv,generation_difference_mw=dp))
        pd.DataFrame(audits).to_csv(O/'independent_solver_parity.csv',index=False)
    rows=pd.read_csv(O/'native_results.csv').to_dict('records')
    prior={r['digest']:r for r in json.loads((O/'fallback_results.json').read_text())} if (O/'fallback_results.json').exists() else {}
    if pr.get('reuse_certificate_directory'):
        cache=P/pr['reuse_certificate_directory'];cf=json.loads((cache/'input_freeze.json').read_text());cz=np.load(cache/'electrical_inputs.npz')
        assert sha(cache/'electrical_inputs.npz')==cf['inputs_sha256']
        assert str(cz['base_fingerprint'])==str(z['base_fingerprint'])
        cp=json.loads((P/pr['reuse_protocol_path']).read_text())
        assert cp.get('physical_tolerance')==pr.get('physical_tolerance')
        for key in ('power_factor','voltage_tolerance_pu','generator_tolerance_mw','branch_tolerance_mva','balance_tolerance_mva','active_policy_tolerance_mw'):
            if key in cp or key in pr:assert cp.get(key)==pr.get(key)
        oldrows=pd.read_csv(cache/'unique_results.csv').set_index('digest');positions={str(d):i for i,d in enumerate(cz['digests'])};aud=[]
        (O/'witnesses').mkdir(exist_ok=True)
        cache_freeze_hash=sha(cache/'input_freeze.json');cache_result_hash=sha(cache/'unique_results.csv')
        for i,r in enumerate(rows):
            d=r['digest']
            if r['certificate_success'] or d in prior or d not in positions:continue
            j=positions[d];assert np.array_equal(x[i],cz['descriptors'][j])
            source=oldrows.loc[d].to_dict()
            if not source['certificate_success']:continue
            source.update(digest=d,certificate_reuse_source=str(cache.relative_to(P)),source_input_freeze_sha256=cache_freeze_hash)
            prior[d]=source;aud.append(dict(digest=d,exact_descriptor_match=True,source_result_sha256=cache_result_hash))
            witness=cache/'witnesses'/(d+'.npz');dest=O/'witnesses'/(d+'.npz')
            if witness.exists() and not dest.exists():dest.symlink_to(os.path.relpath(witness,dest.parent))
        pd.DataFrame(aud).to_csv(O/'exact_certificate_reuse.csv',index=False)
        dump(O/'fallback_results.json',list(prior.values()))
        print('Byte-exact reused reactive certificates:',len(aud),flush=True)

    todo=[i for i,r in enumerate(rows) if not r['certificate_success'] and r['digest'] not in prior]
    print('Native certificates:',sum(r['certificate_success'] for r in rows),'/',n,'; reactive-recourse inputs:',len(todo),flush=True)
    attempts=json.loads((O/'attempts.json').read_text()) if (O/'attempts.json').exists() else []
    (O/'witnesses').mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={}
        for i in todo:
            case,shared=electrical_case(x[i]);f=pool.submit(solve_one,dict(digest=str(digests[i]),case=case,shared_pg=shared,protocol=pr));futures[f]=i
        for j,f in enumerate(as_completed(futures),1):
            r=f.result();w=r.pop('witness');attempts.extend([dict(digest=r['digest'],**a) for a in r.pop('attempts')]);r['method']='bounded_reactive_recourse'
            if w is not None:np.savez_compressed(O/'witnesses'/(r['digest']+'.npz'),**w)
            prior[r['digest']]=r
            if j%50==0 or j==len(todo):
                dump(O/'fallback_results.json',list(prior.values()));dump(O/'attempts.json',attempts)
                print('Reactive verification',j,'/',len(todo),'; overall',round(100*(n-len(todo)+j)/n,2),'%',flush=True)
    for i,r in enumerate(rows):
        if r['digest'] in prior:rows[i].update(prior[r['digest']])
    finalize(rows,started,workers)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--stage',choices=['freeze','solve','all'],required=True)
    ap.add_argument('--workers',type=int,default=4);a=ap.parse_args()
    if not 1<=a.workers<=4:raise ValueError('At most four single-thread AC workers')
    if a.stage in ('freeze','all'):freeze()
    if a.stage in ('solve','all'):solve(a.workers)
