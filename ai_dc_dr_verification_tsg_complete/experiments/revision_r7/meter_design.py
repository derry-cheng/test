#!/usr/bin/env python3
"""All chronological mixed GPU cohorts; sensor design never receives outcomes."""
from common import *
import numpy as np,pandas as pd,time
from scipy import sparse
from aicdr.contract_v2.meter_polytope import MeterPolytope,task_age_maps,block_meter_matrix
from aicdr.contract_v2.meter_design import design_meters
R=O/'meter_design';R.mkdir(exist_ok=True);(R/'certificates').mkdir(exist_ok=True)

def main():
    began=time.perf_counter()
    jobs=pd.read_csv(P/'results/revision_r5/meter_envelopes/complete_jobs.csv').query("boundary=='gpu'").sort_values(['start_seconds','node','job_id']).to_dict('records')
    hw=pd.read_parquet(P/'data/external/surf_lisa_sample/node_hardware_info.parquet').set_index('node')
    protocol={'cohorts':'seven chronological four-job cohorts, all 28 GPU jobs', 'noise_full_scale':[0.005,0.01], 'ambiguity_fractions':[0.025,0.05,0.1], 'candidate_channels':'individual migrated-group task-age observations in first eight slots', 'design_information':'equipment limits, assignments, durations, known meter errors; no observed power or energy', 'base_information':'15-minute site meters and complete-energy records', 'objective':'minimum observation count under worst-reading response diameter', 'source_sha256':sha(__file__)}
    dump(R/'protocol_frozen.json',protocol);rows=[];witnesses=[]
    for ci in range(7):
        cohort=jobs[4*ci:4*ci+4];loaded=[dict(np.load(P/j['profile_path'])) for j in cohort]
        lengths=np.array([len(z['measured_w']) for z in loaded]);nt=int(max(lengths.max(),lengths[0]+8));rs=np.zeros(4,int);zs=rs.copy();zs[0]=8;ds=np.arange(4);dd=ds.copy();dd[0]=1
        A0,Az=task_age_maps(lengths,ds,dd,rs,zs,4,nt);truth=np.concatenate([z['measured_w'] for z in loaded]);caps=[]
        for j,z,n in zip(cohort,loaded,lengths):
            cap=float(hw.loc[j['node'],'gpu_tdp_total']);occ=np.ones(n);occ[-1]=(z['end_seconds']-z['start_seconds']-(n-1)*900)/900;caps.extend(cap*occ)
        caps=np.asarray(caps);E=sparse.block_diag([np.full((1,n),.25) for n in lengths],format='csr');H=sparse.vstack([E,Az],format='csr');H=H[np.diff(H.indptr)>0]
        c=np.asarray((A0-Az)[:8].sum(axis=0)).ravel()*.25
        nobs=min(8,int(lengths[0]));channels=[sparse.csr_matrix(([1.],([0],[k])),shape=(1,len(caps))) for k in range(nobs)]
        emax=float(c@caps);true=float(c@truth)
        for noise in protocol['noise_full_scale']:
            errors=noise*np.asarray(abs(H)@caps).ravel();ce=[noise*np.asarray(a@caps).ravel() for a in channels]
            for fraction in protocol['ambiguity_fractions']:
                result=design_meters(np.zeros(len(caps)),caps,H,errors,channels,ce,c,[fraction*emax],time_limit=120.)
                tag=f'cohort{ci}_noise{noise:g}_fraction{fraction:g}'
                np.savez_compressed(R/'certificates'/f'{tag}.npz',**{key:val for key,val in result.proof.items() if key!='witnesses'})
                dump(R/'certificates'/f'{tag}_cuts.json',result.proof['witnesses'])
                record=dict(cohort=ci,noise_full_scale=noise,ambiguity_fraction=fraction,selected_count=len(result.selected),available_count=nobs,optimal=result.optimal,iterations=result.iterations,seconds=result.seconds,diameter_wh=result.widths[0],target_wh=fraction*emax,true_relief_wh=true,max_dual_gap=result.maximum_dual_gap)
                for method,indices in [('site_only',[]),('designed',result.selected),('all_group_samples',np.arange(nobs))]:
                    B=sparse.vstack([H]+[channels[k] for k in indices],format='csr');err=np.r_[errors,*[ce[k] for k in indices]];m=np.asarray(B@truth).ravel()
                    model=MeterPolytope(np.zeros(len(caps)),caps,B,m-err,m+err);cert=model.minimum(c)
                    record[method+'_certified_wh']=max(0.,cert.lower)
                    if cert.lower>true+1e-5:raise ArithmeticError('Overcredit in held-out measurement replay')
                rows.append(record);witnesses.append({'cohort':ci,'noise':noise,'fraction':fraction,'selected':result.selected,'cuts':result.cuts})
                print('METER DESIGN',len(rows),'/42',ci,noise,fraction,'selected',len(result.selected),'/',nobs,flush=True)
    df=pd.DataFrame(rows);df.to_csv(R/'results.csv',index=False);dump(R/'design_witnesses.json',witnesses)
    agg=[]
    for key,g in df.groupby(['noise_full_scale','ambiguity_fraction']):
        r=dict(noise_full_scale=key[0],ambiguity_fraction=key[1],cohorts=len(g),selected=int(g.selected_count.sum()),available=int(g.available_count.sum()),all_optimal=bool(g.optimal.all()),max_dual_gap=float(g.max_dual_gap.max()))
        for method in ['site_only','designed','all_group_samples']:r[method+'_fraction']=float(g[method+'_certified_wh'].sum()/g.true_relief_wh.sum())
        agg.append(r)
    pd.DataFrame(agg).to_csv(R/'summary.csv',index=False);dump(R/'manifest.json',dict(configurations=len(df),elapsed_seconds=time.perf_counter()-began,source_sha256=sha(__file__),design_code_sha256=sha(P/'code/src/aicdr/contract_v2/meter_design.py'),outcomes_used_for_design=False))
    print(pd.DataFrame(agg).to_string(index=False),flush=True)
if __name__=='__main__':main()
