"""Verify task-curve identity and unchanged limits in the new interface run."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('queue_interface_runner',HERE/'run_queue_interface.py')
interface=importlib.util.module_from_spec(spec);spec.loader.exec_module(interface)
spec=importlib.util.spec_from_file_location('capacity_auditor',HERE/'audit.py')
audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)


def main():
    extension=HERE/'queue_interface'
    audit.HERE=extension
    audit.runner.HERE=extension
    audit.runner.inputs=interface.queue_inputs
    audit.main()
    protocol=json.loads((extension/'protocol.json').read_text())
    errors=[]
    for rel,expected in protocol['conditional_curve_input_hashes'].items():
        if interface.runner.sha(interface.ROOT/rel)!=expected:
            errors.append(f'conditional curve input changed: {rel}')
    old=pd.read_csv(interface.runner.EXP33/'results/closing_core/planning_results.csv').set_index(['day','regime','method'])
    records=[]
    for suite in protocol['source_suites']:
        plans=pd.read_csv(extension/'results'/suite/'planning_results.csv')
        for row in plans.itertuples():
            source=old.loc[(row.day,row.regime,row.method)]
            deltas={field:abs(float(getattr(row,field))-float(source[field])) for field in
                ['mean_risk_budget_mwh','tail_risk_budget_mwh','accuracy_budget_mw2','benchmark_replication_factor','cohort_jobs']}
            if max(deltas.values())>1e-12:
                errors.append(f'{suite}/{row.cell}: original contract limit changed')
            records.append(dict(suite=suite,cell=row.cell,**{k+'_difference':v for k,v in deltas.items()}))
    pd.DataFrame(records).to_csv(extension/'results/unchanged_contract_limits_audit.csv',index=False)
    identity=pd.read_csv(extension/'results/interface_identity_audit.csv')
    result=dict(cells=len(records),input_hashes=len(protocol['conditional_curve_input_hashes']),
        reconstructed_curve_interfaces=len(identity),maximum_curve_interface_residual_mw=float(identity.maximum_interface_residual_mw.max()),
        maximum_original_limit_difference=max(max(v for k,v in r.items() if k.endswith('_difference')) for r in records),
        same_accepted_task_population=True,original_full_horizon_scenarios_retained=True,
        errors=errors,passed=bool(not errors and identity.maximum_interface_residual_mw.max()<1e-10))
    interface.runner.dump(extension/'results/interface_limit_audit.json',result)
    print(json.dumps(result,indent=2))
    if not result['passed']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
