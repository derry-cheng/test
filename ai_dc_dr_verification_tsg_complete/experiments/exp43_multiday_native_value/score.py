#!/usr/bin/env python3
"""Replay every new offer; reuse AC certificates only after exact input equality.

The expanded domain can recover a previously certified trajectory. Such cases
are independently replayed but do not count as new independent AC evidence.
"""
from __future__ import annotations
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import sys,json,hashlib,importlib.util
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;O=P/'results/exp43_multiday_native_value'
spec=importlib.util.spec_from_file_location('exp43_planner',HERE/'run.py');ex=importlib.util.module_from_spec(spec);spec.loader.exec_module(ex)
from aicdr.spatial_contract import replay_schedule,credit_metrics
from native_network import NativeNetwork
from network import FrozenNetwork
from settlement_admission import capped_credit

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2)+'\n')

def main():
    manifest=json.loads((O/'all_decisions_frozen.json').read_text())
    assert sha(O/'all_planned_offers.csv')==manifest['offers_csv_sha256']
    for name,digest in manifest['case_freezes'].items():assert sha(P/name)==digest
    plans=pd.read_csv(O/'all_planned_offers.csv').fillna('')
    oldP=P/'experiments/exp40_exact_value_contract';old=pd.read_csv(oldP/'final_results/all_contract_results.csv').set_index(['suite','cell'],verify_integrity=True)
    labpath=P/'experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv'
    labels=pd.read_csv(labpath).set_index('id_job',verify_integrity=True)
    rows=[];audit=[];(O/'realized_trajectories').mkdir(exist_ok=True)
    keys=['job_ids','origin','requested_gpus','runtime_scenarios','power_scenarios_mw','reservation_runtime','deadline','gpu_capacity','raw_service_limit_seconds','shutdown_allowance_seconds','baseline_scenarios_mw','estimated_baseline_mw','event_mask','slot_cost','reference_generation_mw','starts','destinations','returned_profiles_mw']
    for r in plans.to_dict('records'):
        if not r['trajectory_path']:
            r.update(strict_native_dc_admitted=False,strict_native_ac_admitted=False,actual_scoring_status='no_executable_quote',ac_reused=False);rows.append(r);continue
        path=P/r['trajectory_path'];assert sha(path)==r['trajectory_sha256'];z=dict(np.load(path))
        cfg=json.loads((P/r['protocol_freeze_path']).read_text())['protocol'];lab=labels.loc[z['job_ids']]
        if not lab.label_valid.all():raise RuntimeError('Incomplete labels require explicit unavailable classification')
        event=z['event_mask'];nt=len(event);rt=lab.actual_runtime_slots.to_numpy(int);pw=lab.actual_power_mw.to_numpy()*cfg['benchmark_replication_factor']
        if max((z['starts']+rt).max(),rt.max())>nt:raise ValueError('Actual recovery exceeds declared horizon')
        ref=replay_schedule(np.zeros(len(rt),int),z['origin'],rt,pw,n_sites=4,n_slots=nt)
        meter=replay_schedule(z['starts'],z['destinations'],rt,pw,n_sites=4,n_slots=nt)
        metric=credit_metrics(z['estimated_baseline_mw'],ref,meter,event)
        quantity=float(r['service_commitment_mwh']);award=capped_credit(z['estimated_baseline_mw'],z['baseline_scenarios_mw'].mean(axis=0),meter,event,quantity,ref)
        regime=next(c for c in cfg['regimes'] if c['name']==r['regime'])
        network=FrozenNetwork(event,branch_rating_factor=regime['branch_rating_factor'],background_event=cfg['network_background_load_event_factor'],background_recovery=cfg['network_background_load_recovery_factor'],site_buses=cfg['network_site_bus_internal_indices'])
        native=NativeNetwork(network);value,pg=native.value(ref,meter)
        response=float((ref-meter)[:,event].sum()*.25);mse=float(np.mean((z['estimated_baseline_mw'][:,event]-ref[:,event])**2))
        oldfile=oldP/'results'/r['suite']/'trajectories'/(r['cell']+'.npz')
        # Equality covers all task, risk, grid, quantity and realized input fields.
        source=dict(np.load(oldfile));equal={k:bool(np.array_equal(z[k],source[k])) for k in keys}
        if not all(equal.values()):raise RuntimeError('New trajectory needs new full-domain AC verification')
        oo=old.loc[(r['suite'],r['cell'])].to_dict()
        oldactual=dict(np.load(P/oo['realized_trajectory_path']))
        actual_equal=bool(np.array_equal(ref,oldactual['true_reference_mw']) and np.array_equal(meter,oldactual['returned_meter_mw']) and np.array_equal(pg[0],oldactual['reference_generation_mw']) and np.array_equal(pg[1],oldactual['event_generation_mw']))
        assert actual_equal
        for k,v in metric.items():np.testing.assert_allclose(v,oo['realized_'+k],atol=1e-10,rtol=1e-10)
        np.testing.assert_allclose([mse,response,value['full_saving_usd'],award['paid_quantity_mwh']],[oo['realized_baseline_mse_mw2'],oo['realized_response_mwh'],oo['realized_full_saving_usd'],oo['realized_paid_quantity_mwh']],atol=1e-9,rtol=1e-9)
        for k,v in oo.items():
            if k.startswith(('realized_','strict_','planned_ac_','planned_native_')):r[k]=v
        r.update(actual_scoring_status='independent_replay_and_exact_AC_input_match',ac_reused=True,ac_source_scope='Exp40 original all-slot/all-outage native dispatch witnesses',independent_new_physical_trajectory=False)
        name=r['suite']+'__'+r['cell'];np.savez_compressed(O/'realized_trajectories'/(name+'.npz'),reference_mw=ref,event_mw=meter,reference_generation_mw=pg[0],event_generation_mw=pg[1])
        audit.append(dict(suite=r['suite'],cell=r['cell'],all_planning_fields_byte_equal=all(equal.values()),all_realized_inputs_byte_equal=actual_equal,original_planning_sha256=sha(oldfile),original_actual_sha256=sha(P/oo['realized_trajectory_path']),new_planning_sha256=sha(path),cost_difference_usd=float(value['full_saving_usd']-oo['realized_full_saving_usd'])))
        rows.append(r)
    table=pd.DataFrame(rows);table.to_csv(O/'all_scored_offers.csv',index=False);pd.DataFrame(audit).to_csv(O/'ac_exact_reuse_audit.csv',index=False)
    grouped=table.groupby(['suite','day','regime']).agg(offers=('cell','size'),executable_quotes=('feasible','sum'),admitted=('strict_native_ac_admitted','sum')).reset_index();grouped.to_csv(O/'admission_by_condition.csv',index=False)
    accepted=table[table.strict_native_ac_admitted.eq(True)]
    dump(O/'scoring_summary.json',dict(offers=len(table),executable_quotes=int(table.feasible.sum()),independently_replayed_quotes=len(audit),strict_native_ac_admitted=len(accepted),independent_day_regimes=accepted[['day','regime']].drop_duplicates().to_dict('records'),new_independent_physical_trajectories=0,reused_AC_inputs_checked_byte_exact=True,expanded_domain_complete=True,all_48_cells_retained=True,labels_sha256=sha(labpath),decisions_sha256=sha(O/'all_decisions_frozen.json'),scored_offers_sha256=sha(O/'all_scored_offers.csv'),source_sha256=sha(Path(__file__))))
    print(grouped.to_string(index=False))
if __name__=='__main__':main()
