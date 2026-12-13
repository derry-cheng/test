#!/usr/bin/env python3
"""One shared task box for credit, continuous AC operation, ramps and value."""
from common import *
import numpy as np,pandas as pd,time
from aicdr.revision.certified_ac_contract import CertifiedACContractOracle
from aicdr.contract_v2.robust_ac import TaskBoxAC,verify_self_map
from aicdr.contract_v2.physical import task_maps,certify_box
from network import FrozenNetwork
R=O/'robust_ac';R.mkdir(exist_ok=True);(R/'certificates').mkdir(exist_ok=True)

def main():
    start=time.perf_counter();z=dict(np.load(P/'results/revision_r5/definitive_scaling/plans/n8_day77_network_separated.npz'))
    topologies=[-1,1,2,4,5,7,8];radii=[0.,.01,.05,.1]
    dump(R/'protocol_frozen.json',dict(tasks=8,date=77,scenarios=8,topologies=topologies,radii=radii,source_sha256=sha(__file__),plan_sha256=sha(P/'results/revision_r5/definitive_scaling/plans/n8_day77_network_separated.npz'),power_boundary='same scalar task-power perturbation in reference, response, credit, cost and all transitions',operating_policy='fixed non-slack P and generator voltage; causal AC slack and reactive recourse',no_realized_labels=True))
    net=FrozenNetwork(z['event']);oracle=CertifiedACContractOracle(net,z['reference_profiles'],topologies=topologies,energy_cost_floor=True)
    boxes={k:TaskBoxAC(oracle.cases[k]) for k in topologies};n=len(z['origin']);nt=len(z['event']);rows=[];saved=0
    for s in range(8):
        values=oracle.scenario_trajectory(z['returned_profiles_mw'][s],s)
        A0,Az=task_maps(np.zeros(n,int),z['origin'],z['starts'],z['destinations'],z['runtime'][s],n_sites=4,n_slots=nt)
        A0=A0.toarray().reshape(4,nt,n);Az=Az.toarray().reshape(4,nt,n)
        for k in topologies:
            case=boxes[k];path=values['ac_paths'][k];pg=path['witness']['pg'];voltage=path['witness']['voltage'];loads=path['loads']
            af=np.zeros((nt,18,n));a0=np.zeros_like(af)
            for d,bus in enumerate(net.site_buses):
                af[:,bus]=Az[d];af[:,9+bus]=oracle.reactive_ratio*Az[d]
                a0[:,bus]=A0[d];a0[:,9+bus]=oracle.reactive_ratio*A0[d]
            refpath=oracle.reference_paths[s][k];refgrad=refpath['gradient']
            for radius in radii:
                rho=radius*z['power'][s];certs=[];fail=None;mind={'active_mw':np.inf,'reactive_mvar':np.inf,'voltage_sq':np.inf,'branch_mva':np.inf}
                shared_grad=np.zeros(n);nomcost=0.;remainder=0.;maxcon=0.;minslack=np.inf
                for t in range(nt):
                    cert=case.enclose(voltage[t],pg[t],loads[t],af[t],rho)
                    if not cert['solvable']:fail=cert['reason'];break
                    replay=verify_self_map(cert)
                    if not replay['verified']:raise ArithmeticError('Independent self-map replay failed')
                    minslack=min(minslack,replay['minimum_slack']);maxcon=max(maxcon,cert['contraction'])
                    for key in mind:mind[key]=min(mind[key],cert['margins'][key])
                    certs.append(cert);nomcost+=cert['cost_nominal']*.25;remainder+=cert['cost_remainder']*.25
                    shared_grad+=refgrad[t]@a0[t]-cert['cost_affine']*.25
                if fail is None:
                    rampmargin=np.inf
                    prev=(path['initial'],np.zeros((3,n)),np.zeros(3))
                    for cert in certs+[{ 'pg_nominal':path['terminal'],'pg_affine':np.zeros((3,n)),'pg_remainder':np.zeros(3)}]:
                        cur=(cert['pg_nominal'],cert['pg_affine'],cert['pg_remainder'])
                        maxchange=abs(cur[0]-prev[0])+abs(cur[1]-prev[1])@rho+cur[2]+prev[2]
                        rampmargin=min(rampmargin,float(np.min(path['ramp_rates']*.25-maxchange)));prev=cur
                    margin=refpath['lower']-nomcost-float(z['resource_cost_usd'])-10*float(z['quantity_mwh'])-abs(shared_grad)@rho-remainder
                    accepted=all(v>=-1e-7 for v in mind.values()) and rampmargin>=-1e-7
                    # Save one vectorized complete-horizon proof for every condition.
                    fields=['x0','state_radius','inverse_jacobian','quadratic','task_equation','target','rho','pg_nominal','pg_affine','pg_remainder','cost_nominal','cost_affine','cost_remainder']
                    arrays={key:np.asarray([c[key] for c in certs]) for key in fields}
                    dest=R/'certificates'/f's{s}_k{k}_r{radius:g}.npz';np.savez_compressed(dest,**arrays);saved+=1
                else:accepted=False;rampmargin=margin=np.nan
                mask=np.tile(z['event'],4);aa=A0.reshape(4*nt,n)[mask];bb=Az.reshape(4*nt,n)[mask]
                credit=certify_box(aa,bb,z['power'][s],rho,slot_hours=.25)
                rows.append(dict(scenario=s,topology=k,radius=radius,continuous_ac=accepted,solvability=fail is None,reason=fail,certified_margin_usd=margin,signed_credit_mwh=credit.signed_lower_mwh,quote_mwh=float(z['quantity_mwh']),maximum_contraction=maxcon,minimum_inclusion_slack=minslack,minimum_ramp_margin_mw=rampmargin,**mind))
                print('CONTINUOUS AC',len(rows),'/224',s,k,radius,accepted,round(float(margin),5),flush=True)
    df=pd.DataFrame(rows);df.to_csv(R/'results.csv',index=False)
    summary=df.groupby('radius').agg(conditions=('scenario','size'),continuous_ac=('continuous_ac','sum'),solvability=('solvability','sum'),minimum_margin_usd=('certified_margin_usd','min'),minimum_credit_mwh=('signed_credit_mwh','min'),minimum_ramp_margin_mw=('minimum_ramp_margin_mw','min'),maximum_contraction=('maximum_contraction','max')).reset_index()
    summary['joint_quote_certified']=(summary.continuous_ac==summary.conditions)&(summary.minimum_margin_usd>=0)&(summary.minimum_credit_mwh>=float(z['quantity_mwh'])-1e-8)
    summary.to_csv(R/'summary.csv',index=False);dump(R/'manifest.json',dict(conditions=len(df),saved_certificates=saved,elapsed_seconds=time.perf_counter()-start,threads=1,no_realized_labels=True,module_sha256=sha(P/'code/src/aicdr/contract_v2/robust_ac.py')));print(summary.to_string(index=False),flush=True)
if __name__=='__main__':main()
