#!/usr/bin/env python3
"""Recheck reused AC witnesses and scale-domain identities without changing sources."""
from pathlib import Path
import os,sys,importlib.util,json,hashlib,time
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];O=P/'results/exp43_multiday_native_value'
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 begin=time.perf_counter();old=load('frozen_ac40',P/'experiments/exp40_exact_value_contract/ac_native/run.py');ac=old.ac;checks=[]
 for layer in ('planned','realized'):
  d=P/'experiments/exp40_exact_value_contract/ac_native'/layer/'results';f=json.loads((d/'input_freeze.json').read_text());s=json.loads((d/'summary.json').read_text())
  assert sha(d/'input_freeze.json')==s['input_freeze_sha256']
  for p,h in f['source_sha256'].items():assert sha(P/p)==h,p
  for p,h in {**f['input_hashes'],**s['output_sha256']}.items():assert sha(d/p)==h,p
  arr=np.load(d/'frozen_electrical_inputs.npz');w=np.load(d/'ac_witnesses.npz');u=pd.read_csv(d/'unique_case_results.csv');l=pd.read_csv(d/'ac_cell_results.csv').fillna('');par=pd.read_csv(d/'parent_manifest.csv')
  keys=['parent_id','role','slot','outage'];assert not l.duplicated(keys).any()
  expected={(r.parent_id,role,t,outage) for r in par.itertuples() for role in f['protocol']['roles'] for t in range(r.horizon_slots) for outage in f['connected_outages']}
  assert set(map(tuple,l[keys].to_numpy()))==expected
  residual=[];loading=[]
  for row in u.itertuples():
   if not row.certificate_success:raise AssertionError('Unavailable AC certificate cannot be reused')
   h=row.ac_case_sha256;c={n:w[h+'_'+n].copy() for n in ('bus','gen','branch')};c.update(baseMVA=float(arr['base_mva']),version='2',gencost=arr[h+'_gencost'].copy())
   for n,cols in [('bus',[ac.BUS_I,ac.BUS_TYPE,ac.PD,ac.QD,ac.VMIN,ac.VMAX]),('gen',[ac.GEN_BUS,ac.QMAX,ac.QMIN,ac.PMAX,ac.PMIN,ac.GEN_STATUS])]:np.testing.assert_array_equal(c[n][:,cols],arr[h+'_'+n][:,cols])
   np.testing.assert_array_equal(c['branch'][:,:arr[h+'_branch'].shape[1]],arr[h+'_branch'])
   m=ac.metrics(c,arr[h+'_shared_pg'],f['physical_protocol']);assert m['certificate_success']==1
   residual.append(m['maximum_nodal_balance_residual_mva']);loading.append(m['maximum_apparent_line_loading'])
  checks.append(dict(layer=layer,declared_cells=len(l),distinct_witnesses=len(u),checked_witnesses=len(residual),maximum_balance_residual_mva=max(residual),maximum_apparent_loading=max(loading),source_and_output_hashes_match=True,domain_complete=True))
 (O/'ac_witness_recheck.json').write_text(json.dumps(dict(checks=checks,elapsed_seconds=time.perf_counter()-begin,scope='Recomputed existing native-cost AC witnesses; no new power-flow solves or independent physical trials'),indent=2)+'\n')
 # Reconstruct every original normalized scale cohort from stored tasks and scenarios.
 runner=load('capacity_audit_runner',P/'experiments/exp37_capacity_quotation/run.py');rows=[]
 for suite in ('normalized32_core','normalized64_core'):
  src,cfg,budget,jobs,curves,scenarios=runner.inputs(suite)
  for day,js in jobs.groupby('cohort_day'):
   js=js.reset_index(drop=True);nt=int((js.deadline_slot-js.gate_slot).max());rt,pw=runner.scenario_arrays(js,scenarios,cfg);origin=js.region.to_numpy(int)
   ref=np.stack([runner.replay_schedule(np.zeros(len(js),int),origin,r,p,n_sites=4,n_slots=nt) for r,p in zip(rt,pw)])
   estimate=runner.curve_baseline(js,curves,cfg['estimator'],nt,cfg['benchmark_replication_factor']);event=np.arange(nt)<8;cells=ref[:,:,event];mean=cells.mean(0)
   floor=float(((cells-mean)**2).mean());bias=float(((estimate[:,event]-mean)**2).mean());mse=float(((estimate[:,event]-cells)**2).mean());b=budget['accuracy_budget_benchmark_mw2']
   assert abs(mse-floor-bias)<1e-12
   rows.append(dict(suite=suite,day=int(day),jobs=len(js),variance_floor_mw2=floor,accuracy_budget_mw2=b,ratio=floor/b,decomposition_error=abs(mse-floor-bias),all_common_baselines_excluded=floor>b))
 pd.DataFrame(rows).to_csv(O/'independent_scale_floor.csv',index=False)
 print(json.dumps(dict(ac=checks,scale=rows),indent=2))
if __name__=='__main__':main()
