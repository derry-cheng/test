#!/usr/bin/env python3
"""Synthesize a robust causal AC trajectory before accepting the common task box."""
from common import *
import numpy as np,pandas as pd,time
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from aicdr.contract_v2.robust_ac import TaskBoxAC,synthesize_robust_path,verify_self_map
from aicdr.contract_v2.physical import task_maps,certify_box
from network import FrozenNetwork
R=O/'robust_reserve';R.mkdir(exist_ok=True);(R/'certificates').mkdir(exist_ok=True)

def main():
    began=time.perf_counter();path=P/'results/revision_r5/definitive_scaling/plans/n8_day77_network_separated.npz';z=dict(np.load(path))
    topologies=[-1,1,2,4,5,7,8];radii=[.01,.05,.1]
    dump(R/'protocol_frozen.json',dict(plan_sha256=sha(path),radii=radii,topologies=topologies,scenarios=8,source_sha256=sha(__file__),reserve_rule='a posteriori quadratic state/output bounds, causal chronological tightening',no_realized_labels=True))
    net=FrozenNetwork(z['event']);oracle=CertifiedACContractOracle(net,z['reference_profiles'],topologies=topologies,energy_cost_floor=True)
    n=len(z['origin']);nt=len(z['event']);rows=[]
    for s in range(8):
        values=oracle.scenario_trajectory(z['returned_profiles_mw'][s],s)
        A0,Az=task_maps(np.zeros(n,int),z['origin'],z['starts'],z['destinations'],z['runtime'][s],n_sites=4,n_slots=nt)
        A0=A0.toarray().reshape(4,nt,n);Az=Az.toarray().reshape(4,nt,n)
        af=np.zeros((nt,18,n));a0=np.zeros_like(af)
        for d,bus in enumerate(net.site_buses):
            af[:,bus]=Az[d];af[:,9+bus]=oracle.reactive_ratio*Az[d];a0[:,bus]=A0[d];a0[:,9+bus]=oracle.reactive_ratio*A0[d]
        for k in topologies:
            box=TaskBoxAC(oracle.cases[k]);path={**values['ac_paths'][k],'case':oracle.cases[k]};ref=oracle.reference_paths[s][k]
            for radius in radii:
                rho=radius*z['power'][s];record=synthesize_robust_path(box,path,af,rho)
                ref_record=synthesize_robust_path(box,{**ref,'case':oracle.cases[k]},a0,rho)
                record['reference_accepted']=ref_record['accepted']
                row=dict(scenario=s,topology=k,radius=radius,continuous_ac=record['accepted'] and ref_record['accepted'],reference_ac=ref_record['accepted'],response_ac=record['accepted'],iterations=record['iterations'],reason=record.get('reason'),slot=record.get('slot'))
                if record['accepted']:
                    certs=record['certificates'];grad=np.zeros(n);cost=0.;rem=0.
                    for t,c in enumerate(certs):
                        grad+=ref['gradient'][t]@a0[t]-.25*c['cost_affine'];cost+=.25*c['cost_nominal'];rem+=.25*c['cost_remainder']
                    margin=ref['lower']-cost-float(z['resource_cost_usd'])-10*float(z['quantity_mwh'])-abs(grad)@rho-rem
                    row.update(reference_iterations=ref_record['iterations'],reference_reason=ref_record.get('reason'),reference_minimum_ramp_margin_mw=ref_record.get('minimum_ramp_margin'),certified_margin_usd=margin,minimum_ramp_margin_mw=record['minimum_ramp_margin'],maximum_contraction=max(c['contraction'] for c in certs),minimum_inclusion_slack=min(verify_self_map(c)['minimum_slack'] for c in certs))
                    fields=['x0','state_radius','inverse_jacobian','quadratic','task_equation','target','rho','contraction_weights','load','task_load','scheduled_pg','state_linear','state_remainder','pg_nominal','pg_affine','pg_remainder','cost_nominal','cost_affine','cost_remainder']
                    np.savez_compressed(R/'certificates'/f's{s}_k{k}_r{radius:g}.npz',**{key:np.asarray([c[key] for c in certs]) for key in fields},voltage=np.asarray([w['voltage'] for w in record['witnesses']]))
                mask=np.tile(z['event'],4);credit=certify_box(A0.reshape(4*nt,n)[mask],Az.reshape(4*nt,n)[mask],z['power'][s],rho,slot_hours=.25)
                row['signed_credit_mwh']=credit.signed_lower_mwh
                ceiling=np.minimum(z['estimated_baseline'],z['reference_profiles'].mean(axis=0)).ravel()[mask]
                b=Az.reshape(4*nt,n)[mask];invoice=np.maximum(ceiling-b@z['power'][s]-abs(b)@rho,0.)
                row['safe_payable_mwh']=float(np.minimum(invoice,credit.cell_safe_mw).sum()*.25)
                if ref_record['accepted']:
                    fields=['x0','state_radius','inverse_jacobian','quadratic','task_equation','target','rho','contraction_weights','load','task_load','scheduled_pg','state_linear','state_remainder','pg_nominal','pg_affine','pg_remainder','cost_nominal','cost_affine','cost_remainder']
                    np.savez_compressed(R/'certificates'/f'ref_s{s}_k{k}_r{radius:g}.npz',**{key:np.asarray([c[key] for c in ref_record['certificates']]) for key in fields},voltage=np.asarray([w['voltage'] for w in ref_record['witnesses']]))
                rows.append(row)
                pd.DataFrame(rows).to_csv(R/'results.csv',index=False)
                print('ROBUST RESERVE',len(rows),'/168',s,k,radius,record['accepted'],row.get('certified_margin_usd',record.get('reason')),flush=True)
    df=pd.DataFrame(rows);agg=df.groupby('radius').agg(conditions=('scenario','size'),continuous_ac=('continuous_ac','sum'),minimum_margin_usd=('certified_margin_usd','min'),minimum_credit_mwh=('signed_credit_mwh','min'),minimum_payable_mwh=('safe_payable_mwh','min'),minimum_ramp_margin_mw=('minimum_ramp_margin_mw','min'),maximum_contraction=('maximum_contraction','max')).reset_index()
    agg['joint_quote_certified']=(agg.continuous_ac==agg.conditions)&(agg.minimum_margin_usd>=0)&(agg.minimum_credit_mwh>=float(z['quantity_mwh'])-1e-8)&(agg.minimum_payable_mwh>=float(z['quantity_mwh'])-1e-8)
    agg.to_csv(R/'summary.csv',index=False);dump(R/'manifest.json',dict(conditions=len(df),elapsed_seconds=time.perf_counter()-began,module_sha256=sha(P/'code/src/aicdr/contract_v2/robust_ac.py')));print(agg.to_string(index=False))
if __name__=='__main__':main()
