#!/usr/bin/env python3
"""Bind current source/input/output bytes after a retrospective reconstruction."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,sys
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[2];EXP=Path(__file__).resolve().parent
SRC=ROOT/'experiments/exp34_independent_verification/results'

def entry(path,role):
 path=Path(path);return {'path':str(path.relative_to(ROOT)),'role':role,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

def actual(folder,name):
 p=SRC/folder/name
 return p if p.exists() else p.with_suffix(p.suffix+'.gz')

inputs=[actual('final','calibrated_job_manifest.csv'),actual('final','ridge_job_manifest.csv'),actual('online_v3','calibrated_job_manifest.csv'),actual('online_v3','scoring_labels.csv')]
inputs.extend(actual('online_v3',name+'_job_manifest.csv') for name in ('physical','declaration_ridge','extra_trees'))
inputs.extend(SRC/p for p in ['online_v3/calibration_profiles_jobs.csv','online_v3/frozen_selection.json','online_v3/unit_and_source_audit.json','state_v4/gate_observations.csv','state_v4/state_conditioned_profiles.npz','state_v4/frozen_risk_weights.json','paired_v3/paired_job_scoring.csv','paired_v3/paired_profiles_scoring.npz'])
code=list(EXP.glob('*.py'))+[ROOT/'code/src/aicdr'/p for p in ['nov29_conditional_queue.py','nov29_credit_calibration.py','verification_rebuild.py','calibration_contract.py','state_conditioned.py']]+[ROOT/'tests/test_nov29_conditional_queue.py']
outputs=[p for p in (EXP/'results').rglob('*') if p.is_file()]
outputs.extend(p for p in (EXP/'diagnostics').rglob('*') if p.is_file())
outputs.extend(p for p in (EXP/'logs').glob('*') if p.is_file())
protocols=[EXP/'protocol.json',EXP/'README.md',EXP/'RESULTS.md']
checks={}
old=np.load(SRC/'state_v4/state_conditioned_profiles.npz');new=np.load(EXP/'results/all_forecasts.npz')
checks['original_truth_bitwise_preserved']=bool(np.array_equal(old['no_event_truth'],new['no_event_truth']))
checks['original_meter_bitwise_preserved']=bool(np.array_equal(old['event_meter'],new['event_meter']))
for domain,path in [('gate',EXP/'results'),('settlement',EXP/'results/settlement_conditioned')]:
 daily=pd.read_csv(path/'daily_metrics.csv');main=daily[daily.split=='evaluation_retrospective']
 checks[domain+'_all_methods_have_exact65_days']=all(np.array_equal(np.sort(d.day.to_numpy()),np.arange(56,121)) for _,d in main.groupby('method'))
 checks[domain+'_method_count']=int(main.method.nunique())
for f in (EXP/'results').glob('*_fit_audit.csv'):
 audit=pd.read_csv(f);checks[f.stem+'_causal']=bool((audit.latest_training_completion_seconds<=audit.label_cutoff_seconds).all())
for window in (14,28):
 p=EXP/f'results/service_curves/window{window}';d=pd.read_csv(p/'pending_job_curves.csv');curves=d[[f'core_power_mw_{i}' for i in range(8)]].to_numpy()
 checks[f'window{window}_unique_task_ids']=not bool(d.id_job.duplicated().any())
 checks[f'window{window}_nonnegative_monotone_power_cap']=bool((curves>=-1e-12).all() and (np.diff(curves,axis=1)<=1e-12).all() and (curves<=d.requested_gpus.to_numpy()[:,None]*.0003+1e-12).all())
 checks[f'window{window}_task_count']=len(d)
checks['no_failed_milp_incumbents_promoted']=all(not fit['success'] for fit in json.loads((EXP/'diagnostics/gate_credit_optimization/fits.json').read_text()).values())
if any(v is False for v in checks.values()):raise RuntimeError('Finalization invariant failed: '+str(checks))
manifest={'finalized_at_utc':datetime.now(timezone.utc).isoformat(),'scope':'Retrospective finalization after execution; the main65-day outcome population was previously examined in earlier revisions. This manifest is not an independent preregistration.','protocol_history':'Current main and settlement protocols were written during this retrospective implementation. Early text edits and an interrupted development run were not archived byte-for-byte; no original pre-evaluation registration is claimed. Known FIFO development diagnostics and all globally uncertified gate optimization outcomes are retained. Subsequent verification must read these hashes without rewriting protocol timestamps.','information_domains':['gate forecast','common-meter post-event settlement'],'input_records':[entry(p,'input') for p in inputs],'code_records':[entry(p,'current source') for p in code],'protocol_records':[entry(p,'protocol or explanatory report') for p in protocols if p.exists()],'output_records':[entry(p,'result or retained diagnostic') for p in sorted(outputs)],'checks':checks}
(EXP/'retrospective_finalization.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps({'bound_inputs':len(inputs),'bound_source_files':len(code),'bound_outputs':len(outputs),'checks':checks},indent=2))
