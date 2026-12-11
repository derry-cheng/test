#!/usr/bin/env python3
"""Regenerate all R5 supplementary tables from frozen numerical outputs."""
from pathlib import Path
import hashlib
import json
import pandas as pd
import numpy as np

P = Path(__file__).resolve().parents[2]
r = P / "results/revision_r5"
out = Path(__file__).resolve().parent
d=pd.read_csv(r/'meter_envelopes/coverage_summary.csv');rows=[]
for dom in ['node','gpu']:
 for meth,label in [('fixed_5pct',r'Fixed 5\%'),('split_90pct',r'90\% rank'),('split_95pct',r'95\% rank')]:
  x=d[(d.domain==dom)&(d.method==meth)].iloc[0];radius=f'{x.radius:.3f}' if np.isfinite(x.radius) else '$\\infty$'
  rows.append(f'{dom.upper()} & {label} & {int(x.calibration_dates)} & {radius} & {int(x.covered_dates)}/{int(x.test_dates)} & {int(x.covered_jobs)}/{int(x.test_jobs)}'+r'\\')
(out/'envelope_table.tex').write_text(r'''\begin{table}[ht]\centering\caption{Chronological whole-profile envelope audit. Radius multiplies the job's reference peak; coverage counts complete dates/jobs.}\label{tab:envelopes}
\begin{tabular}{llrrrr}\toprule Boundary & Rule & Calibration dates & Radius & Dates & Jobs\\\midrule
'''+ '\n'.join(rows)+r'''\bottomrule\end{tabular}\end{table}''')
d=pd.read_csv(r/'functional_forecast/summary.csv');rows=[]
for x in d.itertuples():
 rows.append(f"{'Primary' if x.domain=='primary' else 'Extension'} & {x.model} & {int(x.dates)} & {x.nrmse:.4f} & {x.f1:.4f} & {x.mean_excess_kwh:.4f} & {x.tail_excess_kwh:.4f}"+r'\\')
(out/'forecast_table.tex').write_text(r'''\begin{table}[ht]\centering\caption{Additional convex calibration candidates. Mean/tail excess are kWh/day. The retained primary pooled-MSE reference has $F_1=0.624124$.}\label{tab:functional}
\begin{tabular}{llrrrrr}\toprule Period & Candidate & Dates & nRMSE & $F_1$ & Mean & Tail\\\midrule
'''+ '\n'.join(rows)+r'''\bottomrule\end{tabular}\end{table}''')
d=pd.read_csv(r/'native_qos_control/native_capacity_results.csv');rows=[]
for (error,method),g in d.groupby(['error_scale','method']):
 assert len(g)==12
 rows.append(f'{error:.2f} & {method} & {g.signed_event_reduction_mwh.mean():.3f} & {100*g.evaluation_qos_violation_fraction.mean():.3f}'+r'\\')
(out/'qos_table.tex').write_text(r'''\begin{table}[ht]\centering\caption{Native-domain controls, averaged across all twelve event windows. Violation is the evaluation request-scenario QoS fraction. These inputs differ from the main task benchmark.}\label{tab:qos}
\begin{tabular}{rlrr}\toprule Error scale & Control & Relief (MWh) & QoS violation (\%)\\\midrule
'''+ '\n'.join(rows)+r'''\bottomrule\end{tabular}\end{table}''')
d=pd.read_csv(r/'definitive_scaling/summary.csv');rows=[]
for x in d.itertuples():
 label={'aggregate_full':'Explicit','network_separated':'Separated','hull_separated':'Separated + hull','chordal_separated':'Separated + chordal'}[x.variant]
 rows.append(f'{int(x.actual_jobs)} & {label} & {x.objective_lower:.4f} & {x.objective_upper:.4f} & {100*x.relative_gap_upper:.2f} & {x.master_seconds:.2f} & {x.oracle_seconds:.2f} & {x.end_to_end_seconds:.2f}'+r'\\')
(out/'scale_table.tex').write_text(r'''\begin{table}[ht]\centering\small\caption{All equal-budget computational results. Objective bounds are USD; times are seconds.}\label{tab:scalecomplete}
\setlength{\tabcolsep}{4pt}\begin{tabular}{rlrrrrrr}\toprule Tasks & Formulation & Lower & Upper & Gap (\%) & Master & Oracle & Total\\\midrule
'''+ '\n'.join(rows)+r'''\bottomrule\end{tabular}\end{table}''')

sources = [r / "meter_envelopes/coverage_summary.csv",
           r / "functional_forecast/summary.csv",
           r / "native_qos_control/native_capacity_results.csv",
           r / "definitive_scaling/summary.csv"]
outputs = [out / name for name in ("envelope_table.tex", "forecast_table.tex", "qos_table.tex", "scale_table.tex")]
def record(path):
    return {"path": str(path.relative_to(P)),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
(out / "results_manifest.json").write_text(json.dumps({
    "inputs": [record(x) for x in sources],
    "outputs": [record(x) for x in outputs],
    "generator": record(Path(__file__).resolve()),
}, indent=2) + "\n")
print("Rebuilt four supplementary tables from frozen R5 results.")
