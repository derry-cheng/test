"""Bind paper tables to complete evaluated populations, never partial successes."""
from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[1];D=P/'paper';R=P/'results/revision_20261209'
s=pd.read_csv(R/'evidence/contract_summary.csv')
extra=R/'market_closure/scored_offers.csv'
complete=extra.exists() and len(pd.read_csv(extra))==520
if complete:
 s=s[~s.method.eq('DCMarketSpatial')].copy()
 x=pd.read_csv(extra);rows=[]
 for key,g in x.groupby(['data_domain','service_scope','method']):
  a=g[g.commit_pre];z=g[g.settled];rows.append(dict(zip(['data_domain','service_scope','method'],key),offers=len(g),committed=len(a),settled=len(z),settled_energy_mwh=z.offered_quantity_mwh.sum(),settled_net_margin_usd=z.realized_net_margin_usd.sum(),settled_migrated_jobs=z.realized_migrated_jobs.sum()))
 s=pd.concat([s,pd.DataFrame(rows)],ignore_index=True)
methods=['JointFixed','JointSpatial','PooledFixed','PooledSpatial','DCMarketSpatial','ProposedFixed','ProposedSpatial']
names=['Joint fixed','Joint spatial','Pooled fixed','Pooled spatial','DC-market spatial',r'\textbf{Proposed fixed}',r'\textbf{Proposed spatial}']
domains=[('input_transfer','aggregate'),('input_transfer','site0'),('prepositioned','aggregate'),('prepositioned','site0')]
t=r'''\begin{table*}[!t]
\centering\caption{Matched contract outcomes. Each cell gives commitments/settlements and settled benchmark MWh in parentheses, out of 130 offers. Every method receives an external 0.01 MWh quote and identical scoring conditions.}\label{tab:execution}
\small\setlength{\tabcolsep}{10pt}
\begin{tabular}{@{}lcccc@{}}\toprule
&\multicolumn{2}{c}{Input transfer}&\multicolumn{2}{c}{Prepositioned data}\\
\cmidrule(lr){2-3}\cmidrule(l){4-5}
Method&Aggregate&Locational&Aggregate&Locational\\\midrule
'''
for method,name in zip(methods,names):
 vals=[]
 for domain,scope in domains:
  row=s[s.method.eq(method)&s.data_domain.eq(domain)&s.service_scope.eq(scope)]
  if len(row)==0:vals.append('--');continue
  if len(row)!=1:raise ArithmeticError('Duplicate result binding')
  r=row.iloc[0];v=f"{int(r.committed)}/{int(r.settled)} ({r.settled_energy_mwh:.2f})"
  if method.startswith('Proposed'):v=r'\textbf{'+v+'}'
  vals.append(v)
 t+=name+' & '+' & '.join(vals)+r'\\'+'\n'
t+=r'\bottomrule\end{tabular}\end{table*}'+'\n';(D/'tables/execution.tex').write_text(t)
if complete:
 s.to_csv(R/'evidence/complete_contract_summary.csv',index=False)
 pieces=[]
 for domain,scope in domains:
  g=s[s.data_domain.eq(domain)&s.service_scope.eq(scope)];a=g[g.method.eq('ProposedSpatial')].iloc[0];b=g[g.method.eq('DCMarketSpatial')].iloc[0]
  pieces.append(f"{int(b.settled)} and {int(a.settled)}")
 txt='The adapted DC-market control and the proposed spatial contract settle '+', '.join(pieces[:3])+', and '+pieces[3]+' offers, respectively, in the input-transfer aggregate, input-transfer locational, prepositioned aggregate, and prepositioned locational domains. Both receive the same task and measurement constraints and retain the common verified fixed-site candidate pool. Their distinction is the operating-value certificate used during planning; all returned decisions pass through the same chronological AC policy and realized settlement checks.\n'
 intervals=pd.read_csv(R/'paired_statistics/contract_intervals.csv')
 local=intervals[intervals.baseline.eq('DCMarketSpatial') & intervals.data_domain.eq('prepositioned') & intervals.service_scope.eq('site0')]
 energy=local[local.metric.eq('settled_energy_mwh')].iloc[0];margin=local[local.metric.eq('settled_margin_usd')].iloc[0]
 txt+=f"For prepositioned locational service, the date-paired gain is {energy.difference:.2f} MWh with interval $[{energy.lower95:.2f},{energy.upper95:.2f}]$ MWh. The conservative net-value gain is {margin.difference:.2f} USD with interval $[{margin.lower95:.2f},{margin.upper95:.2f}]$ USD under the same date-block resampling.\n"
 (D/'tables/market_summary_text.tex').write_text(txt)
else:(D/'tables/market_summary_text.tex').write_text('% Matched market panel remains incomplete; final release requires all 390 supplementary controls.\n')
# Complete-node identities include the GPU-node subset; these are not independent populations.
l=pd.read_csv(R/'metering/job_ledger.csv');eligible=l[l.measured_wh.notna()];rows=[]
for name,g in [('All nodes',eligible[eligible.boundary.eq('node')]),('GPU nodes',eligible[eligible.boundary.eq('node')&eligible.gpu_node]),('GPU devices',eligible[eligible.boundary.eq('gpu')])]:
 n=len(g);k=int(np.ceil(.1*n));rows.append(dict(name=name,jobs=n,median=100*g.absolute_relative_error.median(),p95=100*g.absolute_relative_error.quantile(.95),weighted=100*g.absolute_error_wh.sum()/g.measured_wh.sum(),under=g.event_undermeasurement_wh.mean(),tail=g.event_undermeasurement_wh.nlargest(k).mean()))
t=r'''\begin{table}[!t]
\centering\caption{Identity-linked complete-job metering. Relative errors are percentages; the one-sided undermeasurement tail is Wh/job. GPU nodes and devices refer to the same 28 jobs.}\label{tab:meter}
\footnotesize\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}lrrrrr@{}}\toprule
Boundary&Jobs&Median&95th&Weighted&Tail$_{90}$\\\midrule
'''
for r in rows:t+=f"{r['name']} & {r['jobs']} & {r['median']:.2f} & {r['p95']:.2f} & {r['weighted']:.2f} & {r['tail']:.2f}"+r'\\'+'\n'
t+=r'\bottomrule\end{tabular}\end{table}'+'\n';(D/'tables/independent_meter.tex').write_text(t)
sources=[R/'evidence/audit_summary.json',R/'evidence/contract_summary.csv',R/'evidence/spatial_paired_intervals.csv',R/'evidence/grouped_paid_risk.csv',R/'conic_certificates/summary.json',R/'calibration/summary.csv',R/'calibration/fit_records.json',R/'metering/job_ledger.csv',R/'metering/manifest.json',R/'risk_certificate/summary.csv']
sources += [R/'evidence/fresh_dual_margin_manifest.json', R/'task_binding/summary.json', R/'paired_statistics/forecast_intervals.csv', R/'paired_statistics/contract_intervals.csv', R/'paired_statistics/manifest.json', R/'calibration/run_manifest.json']
if complete:sources += [extra,R/'market_closure/selection_frozen.json',R/'market_closure/summary.json',R/'market_audit/summary.json']
audit=json.loads((R/'evidence/audit_summary.json').read_text());conic=json.loads((R/'conic_certificates/summary.json').read_text())
(D/'results_macros.tex').write_text('\\newcommand{\\AuditSeconds}{'+f"{audit['elapsed_seconds']:.2f}"+'}\n'+'\\newcommand{\\ConicSeconds}{'+f"{conic['elapsed_seconds']:.2f}"+'}\n')
manifest=dict(revision='20261209',market_panel_complete=complete,main_panel='Saved R2 commitments freshly audited with independent path and dual reconstruction',sources={str(f.relative_to(P)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sources},measured_boundary_rows=rows,author_information_confirmed=False,submission_ready=False)
(D/'results_manifest.json').write_text(json.dumps(manifest,indent=2))
print('Bound paper tables; supplementary market complete:',complete)
