#!/usr/bin/env python3
"""Optimizer-free checks of the new research evidence and complete populations."""
from pathlib import Path
import json,hashlib,sys,time
import numpy as np,pandas as pd
from scipy import sparse
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'code/src'))
from aicdr.contract_v2.robust_ac import verify_self_map

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    began=time.perf_counter();R=ROOT/'results/revision_r7';out=ROOT/'reports/revision_r7';out.mkdir(exist_ok=True)
    design=pd.read_csv(R/'meter_design/results.csv');assert len(design)==42 and design.optimal.all()
    dcount=0;dgap=0.
    for p in sorted((R/'meter_design/certificates').glob('*.npz')):
        z=dict(np.load(p));G=sparse.csr_matrix((z['G_data'],z['G_indices'],z['G_indptr']),shape=tuple(z['G_shape']));r=z['upper']-z['lower']
        for c,lam,w,limit in zip(z['responses'],z['duals'],z['widths'],z['tolerances']):
            assert np.all(lam>=0);res=c-G.T@lam
            val=float(lam.astype(np.longdouble)@z['h'].astype(np.longdouble)+abs(res.astype(np.longdouble))@r.astype(np.longdouble))
            assert val<=w+1e-7 and w<=limit+1e-7;dgap=max(dgap,float(w-val));dcount+=1
    assert dcount==42
    slot_count=0;maxcon=0.
    for p in sorted((R/'robust_reserve/certificates').glob('*.npz')):
        z=dict(np.load(p));nt=len(z['x0'])
        for t in range(nt):
            v=verify_self_map({k:a[t] for k,a in z.items()});assert v['verified'],str(p);maxcon=max(maxcon,v['contraction']);slot_count+=1
    assert slot_count==38640
    n_duals=0;dual_delta=0.
    for p in sorted((R/'joint_verification').glob('conic_*.npz')):
        z=dict(np.load(p));A=sparse.csr_matrix((z['matrix_data'],z['matrix_indices'],z['matrix_indptr']),shape=tuple(z['matrix_shape']));cones=json.loads((p.parent/p.name.replace('conic_','cones_').replace('.npz','.json')).read_text())
        for load,dual,recorded in zip(z['loads'],z['duals'],z['lower_costs']):
            for kind,start,size in cones:
                v=dual[start:start+size]
                if kind=='nonnegative':assert v.min(initial=0)>=0
                elif kind=='soc':assert v[0]>=np.linalg.norm(v[1:])-1e-12
            b=z['rhs'].copy();b[:int(z['load_rows'])]=load.ravel()/float(z['base']);res=z['objective']+A.T@dual
            raw=-b.astype(np.longdouble)@dual.astype(np.longdouble)+np.minimum(res*z['lower'],res*z['upper']).sum(dtype=np.longdouble)
            reserve=1e-10*(1+abs(b*dual).sum()+abs(res*np.maximum(abs(z['lower']),abs(z['upper']))).sum())
            val=float((raw-reserve)*z['cost_scale']+z['constant']);dual_delta=max(dual_delta,abs(val-recorded));assert abs(val-recorded)<1e-7;n_duals+=1
    assert n_duals==385
    scale=pd.concat([pd.read_csv(R/'scaling/summary.csv'),pd.read_csv(R/'scaling_slice/summary.csv')]);assert len(scale)==12
    assert (scale.objective_lower<=scale.objective_upper+1e-6).all()
    for _,row in scale.iterrows():assert sha(ROOT/row.plan_path)==row.plan_sha256
    forecasts=np.load(R/'fractional_forecast/predictions.npz');assert len(forecasts['days'])==69
    measured=pd.read_csv(R/'measured_replay/electrical_metrics.csv');assert len(measured)==84 and measured.job_id.nunique()==28 and measured.complete_electrical_pass.all()
    account=pd.read_csv(R/'accounting/pairwise.csv');assert (account.settlement_gain_lower<=account.settlement_gain_upper).all()
    audit={'revision':'R7','optimizer_invoked':False,'meter_designs_verified':dcount,'maximum_meter_dual_reserve_wh':dgap,'ac_slot_inclusions_verified':slot_count,'maximum_weighted_contraction':maxcon,'reference_duals_verified':n_duals,'maximum_reference_dual_replay_difference_usd':dual_delta,'integer_results':len(scale),'forecast_fits':138,'fresh_measured_comparisons':len(measured),'elapsed_seconds':time.perf_counter()-began,'source_sha256':sha(Path(__file__))}
    (out/'verification.json').write_text(json.dumps(audit,indent=2)+'\n');print(json.dumps(audit,indent=2))
if __name__=='__main__':main()
