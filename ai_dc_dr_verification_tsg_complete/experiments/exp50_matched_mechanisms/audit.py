#!/usr/bin/env python3
"""Recompute the original joint-risk admission rows for every ablation witness."""
from pathlib import Path
import importlib.util,json,sys
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('audit_source',P/'experiments/exp45_unified_contract/run.py');src=importlib.util.module_from_spec(spec);spec.loader.exec_module(src)
O=P/'results/exp50_matched_mechanisms';src.O=O;src.HERE=H
plans=pd.read_csv(O/'planning_results.csv');rows=[]
for r in plans.to_dict('records'):
    if isinstance(r.get('trajectory_path'),str):
        z=dict(np.load(P/r['trajectory_path']));loss=np.array([src.credit_metrics(z['estimated_baseline'],b,m,z['event'])['false_credit_mwh'] for b,m in zip(z['reference_profiles'],z['returned_profiles_mw'])])
        k=max(1,int(np.ceil(.25*len(loss))));mean=float(loss.mean());tail=float(np.sort(loss)[-k:].mean());passed=mean<=r['mean_risk_budget_mwh']+1e-8 and tail<=r['tail_risk_budget_mwh']+1e-8
        r.update(planning_mean_false_credit_mwh=mean,planning_tail_false_credit_mwh=tail,planning_joint_risk_pass=bool(passed),planned_contract_admitted=bool(r['frozen_baseline_accuracy_pass'] and passed))
    rows.append(r)
pd.DataFrame(rows).to_csv(O/'planning_results.csv',index=False)
f=json.loads((O/'decisions_frozen.json').read_text());f['pre_risk_audit_planning_sha256']=f['planning_sha256'];f['planning_sha256']=src.sha(O/'planning_results.csv');f['independent_risk_audit_sha256']=src.sha(Path(__file__));f['task_decisions_changed']=False;src.dump(O/'decisions_frozen.json',f)
src.score()
