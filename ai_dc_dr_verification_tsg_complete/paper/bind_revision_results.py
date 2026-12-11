#!/usr/bin/env python3
"""Generate every main-paper numerical table from the current frozen outputs."""
from pathlib import Path
import hashlib,json
import pandas as pd,numpy as np
P=Path(__file__).resolve().parents[1];R=P/'results/revision_r4';T=P/'paper/tables'
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(n,s):(T/n).write_text(s+'\n')
def bold(s):return r'\textbf{'+s+'}'
def main():
 sources=[]
 def read(p):
  p=R/p;sources.append(p);return pd.read_csv(p)
 f=read(Path('forecast/summary.csv'));f=f[f.domain.eq('primary')]
 rows=[]
 names={'PooledMSE':'Pooled / MSE','CoherentMSE':'Coherent / MSE','PooledAbsolute':'Pooled / absolute','CoherentAbsolute':'Coherent / absolute','PooledFractional':'Pooled / overlap','CoherentFractional':'Coherent / overlap'}
 for method in ['PooledMSE','CoherentMSE','PooledAbsolute','CoherentAbsolute','PooledFractional','CoherentFractional']:
  r=f[f.method.eq(method)].iloc[0]
  values=[names[method],f'{r.nrmse:.4f}',f'{r.pooled_f1:.4f}',f'{r.mean_excess_kwh:.4f}',f'{r.tail_excess_kwh:.4f}']
  rows.append(' & '.join(values)+r'\\')
 post=read(Path('posterior_action/summary.csv')).iloc[0]
 rows.append('Posterior / overlap & '+f"{post.nrmse:.4f} & {post.pooled_f1:.4f} & {post.mean_excess_kwh:.4f} & {post.tail_excess_kwh:.4f}"+r'\\')
 put('verification.tex',r'''\begin{table}[!t]
\centering\caption{Chronological forecast objectives on all 65 primary dates. Mean and tail excess are kWh/day; budgets constrain the fits.}\label{tab:verification}
\footnotesize\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}lrrrr@{}}\toprule
Reference / objective & nRMSE & $F_1$ & Mean & Tail\\\midrule
'''+ '\n'.join(rows)+r'''
\midrule Calibration budget & -- & -- & 0.1227 & 0.3842\\
\bottomrule\end{tabular}\end{table}''')
 s=read(Path('credit_frontier/summary.csv'));s=s[s.radius.eq(.05)&s.quote_mwh.eq(.01)&s.envelope.eq('coupled')]
 methods=['JointFixed','JointSpatial','PooledFixed','PooledSpatial','DCMarketSpatial','ProposedFixed','ProposedSpatial'];names2=['Joint fixed','Joint spatial','Pooled fixed','Pooled spatial','DC-market spatial','Proposed fixed','Proposed spatial']
 rows=[]
 for method,name in zip(methods,names2):
  vals=[name]
  for domain,scope in [('input_transfer','aggregate'),('input_transfer','site0'),('prepositioned','aggregate'),('prepositioned','site0')]:
   r=s[s.method.eq(method)&s.data_domain.eq(domain)&s.service_scope.eq(scope)].iloc[0]
   vals.append(f'{r.commitments:.0f}/{r.settlements:.0f} [{r.unknown_commitments:.0f}]')
  if method.startswith('Proposed'):vals=list(map(bold,vals))
  rows.append(' & '.join(vals)+r'\\')
 put('execution.tex',r'''\begin{table*}[!t]
\centering\caption{Qualified task-envelope contracts at the 5\% radius and 0.01 benchmark MWh quote. Each cell gives commitments/settlements [unresolved commitments], out of 130 offers. Profitability is evaluated on all observed commitments and does not gate payment.}\label{tab:execution}
\small\setlength{\tabcolsep}{12pt}
\begin{tabular}{@{}lcccc@{}}\toprule
&\multicolumn{2}{c}{Input transfer}&\multicolumn{2}{c}{Prepositioned data}\\
\cmidrule(lr){2-3}\cmidrule(l){4-5}
Method&Aggregate&Locational&Aggregate&Locational\\\midrule
'''+ '\n'.join(rows)+r'''
\bottomrule\end{tabular}\end{table*}''')
 # Exactly the same authoritative resampling output is used in prose and plots.
 ci=R/'statistics/paired_intervals.csv'
 if ci.exists():
  ss=read(Path('statistics/paired_intervals.csv'))
  g=ss[ss.data_domain.eq('prepositioned')&ss.service_scope.eq('site0')&ss.quote_mwh.eq(.01)]
  snippets=[]
  for ctrl,label in [('ProposedFixed','fixed-site policy'),('DCMarketSpatial','DC-market control')]:
   rr=g[g.control.eq(ctrl)&g.metric.eq('settled_energy_mwh')].iloc[0]
   nn=g[g.control.eq(ctrl)&g.metric.eq('net_observed_usd')].iloc[0]
   snippets.append(f"Relative to the {label}, the date-paired qualified-energy difference is {rr.difference:.2f} MWh with interval $[{rr.lower95:.2f},{rr.upper95:.2f}]$ MWh. The observed commitment-wide net-value difference is {nn.difference:.2f} USD with interval $[{nn.lower95:.2f},{nn.upper95:.2f}]$ USD.")
  put('market_summary_text.tex',' '.join(snippets)+' Unresolved outcomes remain in the commitment counts and are excluded only from the explicitly observed net-value sum; no zero economic return is imputed to them.')
 else:put('market_summary_text.tex','The market control uses the same physical acceptance and payment rules. Its per-offer records and paired date statistics are retained with the complete comparison population.')
 scale=read(Path('scaling/all_programs.csv'));rows=[]
 labels={'legacy_cold':'Cold master','persistent':'Retained master','coupled_persistent':'Coupled credit','coupled_energy_floor':'Energy floor'}
 for target in [32,64]:
  for method in ['coupled_persistent']:
   rr=scale[scale.target_jobs.eq(target)&scale.day.eq(88)&scale.variant.eq(method)].iloc[0]
   rows.append(f"{int(rr.actual_jobs)} / {labels[method]} & {rr.objective_lower:.3f} & {rr.objective_upper:.3f} & {100*rr.relative_gap_upper:.1f} & {rr.end_to_end_seconds:.1f}"+r'\\')
 control=R/'energy_floor_control/summary.csv'
 if control.exists():
  ctl=read(Path('energy_floor_control/summary.csv'))
  for rr in ctl.itertuples():
   if rr.feasible:
    rows.append(f'{int(rr.actual_jobs)} / 120-s control & {rr.objective_lower:.3f} & {rr.objective_upper:.3f} & {100*rr.relative_gap_upper:.1f} & {rr.end_to_end_seconds:.1f}'+r'\\')
 en=R/'energy_floor/summary.csv'
 if en.exists():
  ef=read(Path('energy_floor/summary.csv'))
  for rr in ef.itertuples():
   if rr.feasible:
    vals=[f'{int(rr.actual_jobs)} / Energy floor',f'{rr.objective_lower:.3f}',f'{rr.objective_upper:.3f}',f'{100*rr.relative_gap_upper:.1f}',f'{rr.end_to_end_seconds:.1f}']
    rows.append(' & '.join(map(bold,vals))+r'\\')
 put('network.tex',r'''\begin{table}[!t]
\centering\caption{Matched feasible scale instances. $L/U$: objective bounds (USD); gap: $(U-L)/|U|$ (\%); time: total seconds. Coupled rows use 30-s search, control/floor rows 120 s. The 64-task instance fails the separate accuracy gate.}\label{tab:ac}
\footnotesize\setlength{\tabcolsep}{2.6pt}
\begin{tabular}{@{}lrrrr@{}}\toprule
Tasks / master & $L$ & $U$ & Gap & Time (s)\\\midrule
'''+ '\n'.join(rows)+r'''
\bottomrule\end{tabular}\end{table}''')
 m=read(Path('meter_trajectory/summary.csv'));rows=[]
 for boundary,gpu,label in [('gpu',True,'GPU device'),('node',True,'GPU node'),('node',False,'Other node')]:
  for model,modelname in [('full_job_flat','Equal energy'),('last_hour_flat','Last hour')]:
   rr=m[m.boundary.eq(boundary)&m.gpu_node.eq(gpu)&m.method.eq(model)].iloc[0]
   rows.append(f'{label} / {modelname} & {int(rr.jobs)} & {rr.energy_weighted_interval_error_percent:.2f} & {rr.energy_weighted_under_percent:.2f}'+r'\\')
 put('independent_meter.tex',r'''\begin{table}[!t]
\centering\caption{Measured 15-minute task-age power. Error is energy-weighted absolute interval error; under is one-sided underestimation, both in percent. The GPU and GPU-node rows describe the same 28 jobs.}\label{tab:meter}
\footnotesize\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}lrrr@{}}\toprule
Boundary / reconstruction & Jobs & Error & Under\\\midrule
'''+ '\n'.join(rows)+r'''
\bottomrule\end{tabular}\end{table}''')
 put('data.tex',r'''\begin{table}[!t]
\centering\caption{Evaluation populations and declared boundaries.}\label{tab:data}
\footnotesize\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}p{.29\columnwidth}p{.64\columnwidth}@{}}\toprule
Domain & Population or setting\\\midrule
Workload inventory & 75,326 declarations; 72,827 complete labels\\
Main evaluation & 65 dates; 130 paired offers per domain\\
Service domains & Transfer/prepositioned; aggregate/locational\\
Quote sensitivity & 0.01, 0.05, 0.10, 0.25, 0.50, 1.00 MWh\\
Task-power envelope & 0, 5, 10, 25\%; declared sensitivity\\
Task scales & Targets 8/32/64; actual counts reported\\
Electrical boundary & Nine buses; intact plus six connected outages\\
Temporal obligation & 15-minute slots; common initial/final states\\
Measurement census & 278 complete node jobs, including 28 GPU jobs\\
Measured electrical replay & All 28 GPU jobs; three power profiles\\
\bottomrule\end{tabular}\end{table}''')
 manifest=dict(source_files=[dict(path=str(p.relative_to(P)),sha256=h(p)) for p in sorted(set(sources))],tables={p.name:h(p) for p in T.glob('*.tex')},source_sha256=h(Path(__file__)),authoritative_statistics='results/revision_r4/statistics/paired_intervals.csv')
 (P/'paper/results_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 from bind_r5_results import bind_r5
 bind_r5()
 print('Bound current tables to',len(sources),'legacy result sources and the R5 manifest')
if __name__=='__main__':main()
