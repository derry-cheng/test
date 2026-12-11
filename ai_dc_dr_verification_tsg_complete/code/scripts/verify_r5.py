#!/usr/bin/env python3
"""Optimizer-free verification of every new R5 meter support and release scope."""
from __future__ import annotations
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,time
import numpy as np,pandas as pd
from scipy import sparse
P=Path(__file__).resolve().parents[2];sys.path[:0]=[str(P/'code/src'),str(P/'vendor')]
from aicdr.contract_v2.meter_polytope import MeterPolytope
R=P/'results/revision_r5'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def require(ok,message):
    if not bool(ok):raise AssertionError(message)
def main():
    start=time.perf_counter();rows=pd.read_csv(R/'meter_conditioned_credit/cohort_results.csv')
    require(len(rows)==525,'Incomplete meter-cohort population')
    require(rows.groupby(['domain','cohort']).size().eq(15).all(),'A cohort lost an evaluation setting')
    checks=0;difference=0.;excess=0.;containment=0.
    for row in rows.itertuples(index=False):
        p=P/row.certificate_path;require(sha(p)==row.certificate_sha256,'A stored certificate changed')
        with np.load(p,allow_pickle=False) as z:
            G=sparse.csr_matrix((z['G_data'],z['G_indices'],z['G_indptr']),shape=tuple(z['G_shape']))
            m=MeterPolytope(z['lower'],z['upper'],G,np.full(len(z['h']),-np.inf),z['h'])
            vals=np.array([max(0.,m.verify(c,d)) for c,d in zip(z['objectives'],z['duals'])])
            signed=max(0.,m.verify(z['signed_objective'],z['signed_dual']))
            difference=max(difference,float(abs(vals-z['safe_w']).max()),abs(signed-row.signed_lower_wh))
            energy=min(float(vals.sum()*.25),signed)
            require(abs(energy-row.certified_event_wh)<1e-7,'Summary support energy mismatch')
            truth=z['true_task_age_w'];res=max(float(np.maximum(G@truth-z['h'],0).max(initial=0.)),float(np.maximum(z['lower']-truth,0).max(initial=0.)),float(np.maximum(truth-z['upper'],0).max(initial=0.)))
            containment=max(containment,res);excess=max(excess,float(np.maximum(vals-z['true_w'],0).sum()*.25));checks+=len(vals)+1
    require(checks==4725 and difference<1e-7 and containment<1e-7 and excess<1e-7,'Meter evidence check failed')
    summary=pd.read_csv(R/'meter_conditioned_credit/summary.csv')
    for key,g in rows.groupby(['domain','method','meter_width_slots','tolerance']):
        q=summary[(summary.domain==key[0])&(summary.method==key[1])&(summary.meter_width_slots==key[2])&(summary.tolerance==key[3])]
        require(len(q)==1 and abs(g.certified_event_wh.sum()-q.iloc[0].certified_event_wh)<1e-7,'Aggregate cohort summary mismatch')
    native=pd.read_csv(R/'native_qos_control/native_capacity_results.csv')
    require(len(native)==108 and native.groupby(['error_scale','event_start_hour','method']).size().eq(1).all(),'Native control census incomplete')
    require(set(native.event_start_hour)==set(range(0,24,2)),'Native event census changed')
    native_checks=pd.read_csv(R/'native_qos_control/source_equation_checks.csv')
    require(len(native_checks)==120 and native_checks[['epigraph_error','affine_error']].to_numpy().max()<1e-8,'Native source-equation parity failed')
    scale=pd.read_csv(R/'definitive_scaling/summary.csv')
    require(len(scale)==12 and scale.feasible.all() and scale.seed_accepted.all(),'Incomplete matched scale panel')
    for row in scale.itertuples(index=False):require(sha(P/row.plan_path)==row.plan_sha256,'Scale plan changed')
    require(not scale.loc[scale.actual_jobs==64,'commit_pre'].any(),'Accuracy-inadmissible scale case became a commitment')
    require(scale.concurrent_workers.eq(2).all() and scale.solver_threads.eq(1).all(),'Computational comparison changed threading')
    for domain in ['meter_envelopes','meter_conditioned_credit','native_qos_control','functional_forecast']:
        j=json.loads((R/domain/'protocol_frozen.json').read_text())
        field='source_code_sha256' if domain=='meter_conditioned_credit' else 'code_sha256'
        require(sha(P/'experiments/revision_r5'/f'{domain}.py')==j[field],f'{domain} driver changed after its final execution')
    bound=json.loads((P/'paper/results_manifest.json').read_text())
    for item in bound['source_files']:require(sha(P/item['path'])==item['sha256'],'Bound paper result changed: '+item['path'])
    for name,h in bound['tables'].items():require(sha(P/'paper/tables'/name)==h,'Bound table changed')
    fig=json.loads((R/'asset_manifest.json').read_text())
    require(sha(P/fig['source'])==fig['source_sha256'],'Measurement figure source changed')
    require(sha(P/'paper/figures/fig_meter_resolution.pdf')==fig['chart_sha256'],'Measurement figure changed')
    # Inherited R4 evidence availability is explicitly inventoried, not inferred.
    inherited=[];r4=P/'results/revision_r4'
    for source in ['credit_frontier/scored_contracts.csv','market_recovery/scored_offers.csv']:
        df=pd.read_csv(r4/source)
        for path,h in df.loc[df.commit_pre,['plan_path','plan_sha256']].drop_duplicates().itertuples(index=False,name=None):
            f=P/path;inherited.append(dict(kind='task_plan',path=path,available=f.is_file(),expected_sha256=h))
    old=pd.read_csv(r4/'reverified_core/conic_certificates/network_summary.csv')
    for x in old.itertuples(index=False):inherited.append(dict(kind='conic_array',path=x.certificate_file,available=(P/x.certificate_file).is_file(),expected_sha256=x.certificate_sha256))
    meter_protocol=json.loads((r4/'meter_trajectory/protocol_frozen.json').read_text())
    for item in meter_protocol['gpu_jobs']:
        path='results/revision_r4/meter_trajectory/electrical/'+item['tag']+'.npz'
        inherited.append(dict(kind='measured_electrical_array',path=path,available=(P/path).is_file(),expected_sha256=None))
    inherited=pd.DataFrame(inherited).drop_duplicates('path');inherited.to_csv(P/'reports/revision_r5/inherited_evidence_availability.csv',index=False)
    result=dict(meter_cohort_configurations=len(rows),verified_supports=checks,maximum_dual_difference=difference,maximum_containment_violation=containment,maximum_observed_paid_excess_wh=excess,
        native_capacity_controls=len(native),source_equation_checks=len(native_checks),matched_integer_solves=len(scale),optimization_called=False,
        inherited_dependencies=len(inherited),inherited_available=int(inherited.available.sum()),inherited_missing=int((~inherited.available).sum()),
        inherited_missing_by_kind=inherited.loc[~inherited.available].groupby('kind').size().to_dict(),r5_new_result_chain_complete=True,
        full_r4_heavy_evidence_restored=bool(inherited.available.all()),elapsed_seconds=time.perf_counter()-start)
    out=P/'reports/revision_r5/verification.json';out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
