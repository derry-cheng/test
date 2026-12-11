"""Bind the R6 presentation to immutable R4/R5 numerical outputs; no experiments."""
from pathlib import Path
import hashlib,json
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];P=ROOT/'paper';T=P/'tables'
SOURCES=[]
def read(rel):
 p=ROOT/rel;SOURCES.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()});return pd.read_csv(p)
def bold(v):return r'\textbf{'+str(v)+'}'
def write(name,caption,label,cols,header,rows,tabsep='4pt',wide=False,note=None):
 env='table*' if wide else 'table'
 text=r'\begin{'+env+r'}[!t]'+'\n'+r'\centering\caption{'+caption+r'}\label{'+label+'}\n'+r'\small\setlength{\tabcolsep}{'+tabsep+'}\n'+r'\begin{tabular}{@{}'+cols+r'@{}}\toprule'+'\n'+header+r'\\\midrule'+'\n'+'\n'.join(rows)+'\n'+r'\bottomrule\end{tabular}'
 if note:text+='\n'+r'\par\smallskip\begin{minipage}{\columnwidth}\small '+note+r'\end{minipage}'
 text+='\n'+r'\end{'+env+'}\n';(T/name).write_text(text)
def main():
 f=read('results/revision_r4/forecast/summary.csv').query("domain=='primary'")
 rows=[]
 labels={'PooledMSE':'Pooled / MSE','CoherentMSE':'Joint / MSE','PooledAbsolute':'Pooled / absolute','CoherentAbsolute':'Joint / absolute','PooledFractional':'Pooled / overlap','CoherentFractional':'Joint / overlap'}
 for k,label in labels.items():
  x=f[f.method==k].iloc[0];v=[label,*[f'{x[n]:.4f}' for n in ['nrmse','pooled_f1','mean_excess_kwh','tail_excess_kwh']]]
  if k=='PooledMSE':v=list(map(bold,v))
  rows.append(' & '.join(v)+r'\\')
 x=read('results/revision_r4/posterior_action/summary.csv').iloc[0]
 rows.append('Posterior / overlap & '+' & '.join(f'{x[n]:.4f}' for n in ['nrmse','pooled_f1','mean_excess_kwh','tail_excess_kwh'])+r'\\')
 c=read('results/revision_r5/functional_forecast/summary.csv').query("domain=='primary'")
 for k,label in [('Cone','Nonnegative cone'),('TemporalCone','Temporal cone')]:
  x=c[c.model==k].iloc[0];rows.append(label+' & '+' & '.join(f'{x[n]:.4f}' for n in ['nrmse','f1','mean_excess_kwh','tail_excess_kwh'])+r'\\')
 rows.append(r'\midrule Fit budget & -- & -- & 0.1227 & 0.3842\\')
 write('verification.tex','Chronological forecasts on all 65 dates. Mean and tail excess are kWh/day. Bold marks the retained pooled-MSE reference.','tab:verification','lrrrr','Reference / objective & nRMSE & $F_1$ & Mean & Tail',rows,'2.8pt')
 s=read('results/revision_r4/credit_frontier/summary.csv');s=s[(s.radius==.05)&(s.quote_mwh==.01)&(s.envelope=='coupled')]
 methods=[('JointFixed','Joint fixed'),('JointSpatial','Joint spatial'),('PooledFixed','Pooled fixed'),('PooledSpatial','Pooled spatial'),('DCMarketSpatial','DC-market spatial'),('ProposedFixed','MCC-fixed'),('ProposedSpatial','MCC-spatial')]
 rows=[]
 for k,label in methods:
  vals=[label]
  for dom,scope in [('input_transfer','aggregate'),('input_transfer','site0'),('prepositioned','aggregate'),('prepositioned','site0')]:
   q=s[(s.method==k)&(s.data_domain==dom)&(s.service_scope==scope)];assert len(q)==1
   x=q.iloc[0];vals.append(f'{int(x.commitments)}/{int(x.settlements)} [{int(x.unknown_commitments)}]')
  if k.startswith('Proposed'):vals=list(map(bold,vals))
  rows.append(' & '.join(vals)+r'\\')
 header=r'&\multicolumn{2}{c}{Input transfer}&\multicolumn{2}{c}{Prepositioned data}\\\cmidrule(lr){2-3}\cmidrule(l){4-5}Method & Aggregate & Locational & Aggregate & Locational'
 write('execution.tex',r'Matched contract outcomes at the 5\% task-power radius and 0.01 benchmark MWh quotation. Entries are commitments/settlements [unresolved commitments] out of 130 offers. Payment qualification is independent of realized profitability.','tab:execution','lcccc',header,rows,'13pt',True)
 ci=read('results/revision_r4/statistics/paired_intervals.csv');ci=ci[(ci.data_domain=='prepositioned')&(ci.service_scope=='site0')&(ci.quote_mwh==.01)]
 prose=[]
 for ctrl,label in [('ProposedFixed','MCC-fixed'),('DCMarketSpatial','the DC-market baseline')]:
  x=ci[(ci.control==ctrl)&(ci.metric=='settled_energy_mwh')].iloc[0];n=ci[(ci.control==ctrl)&(ci.metric=='net_observed_usd')].iloc[0]
  prose.append(f"Relative to {label}, MCC-spatial adds {x.difference:.2f}~MWh of qualified energy, with a 95\\% paired interval of $[{x.lower95:.2f},{x.upper95:.2f}]$~MWh. Its observed commitment-wide net-value gain is {n.difference:.2f}~USD, with interval $[{n.lower95:.2f},{n.upper95:.2f}]$~USD.")
 prose.append('Unresolved outcomes remain in the commitment counts; the net-value sum refers to observed outcomes only.')
 (T/'market_summary_text.tex').write_text(' '.join(prose)+'\n')
 sc=read('results/revision_r5/definitive_scaling/summary.csv');assert len(sc)==12
 rows=[]
 for num in [8,32,64]:
  for variant,label in [('aggregate_full','Explicit'),('network_separated','Separated'),('hull_separated','+ credit hull'),('chordal_separated','+ chordal AC')]:
   x=sc[(sc.target_jobs==num)&(sc.variant==variant)].iloc[0];gap=100*(x.objective_upper-x.objective_lower)/abs(x.objective_upper)
   vals=[f'{int(x.actual_jobs)} / {label}',f'{x.objective_lower:.3f}',f'{x.objective_upper:.3f}',f'{gap:.1f}',f'{x.end_to_end_seconds:.1f}']
   # Bold the actual separation variant, not a false all-metric winner.
   if variant=='network_separated':vals=list(map(bold,vals))
   rows.append(' & '.join(vals)+r'\\')
  if num!=64:rows.append(r'\addlinespace[2pt]')
 write('network.tex',r'Equal-budget comparison from identical initial schedules. $L/U$: value bounds (USD); gap: $(U-L)/|U|$ (\%); time: end-to-end seconds. Nominal search budget is 60 s. Bold marks the separated formulation.','tab:ac','lrrrr','Tasks / formulation & $L$ & $U$ & Gap & Time',rows,'2.65pt',note='The 64-task input is retained for computational assessment and is outside the separate accuracy-admission domain.')
 ms=read('results/revision_r4/meter_trajectory/summary.csv');e=read('results/revision_r4/meter_trajectory/electrical_metrics.csv')
 rows=[]
 for key,label in [('measured','Measured task-age'),('full_job_flat','Equal-energy flat'),('last_hour_flat','Last-hour estimate')]:
  ee=e[e.method==key];assert len(ee)==28
  if key=='measured':err='--';under='--'
  else:
   x=ms[(ms.boundary=='gpu')&(ms.method==key)].iloc[0];assert x.jobs==28
   err=f'{x.energy_weighted_interval_error_percent:.2f}';under=f'{x.energy_weighted_under_percent:.2f}'
  vals=[label,err,under,f'{ee.conservative_saving_usd.sum():,.2f}']
  if key=='measured':vals=list(map(bold,vals))
  rows.append(' & '.join(vals)+r'\\')
 write('independent_meter.tex','Power-profile reconstruction and grid value for all 28 GPU jobs. Error and undermeasurement are energy-weighted interval percentages; savings sum complete-cycle conservative generation values.','tab:meter','lrrr','Power profile & Error & Under & Saving (USD)',rows,'3pt')
 # Data table is structural; every numerical item occurs in the frozen protocol.
 data=[('Workload records','75,326 declarations; 72,827 labels'),('Primary comparison','65 dates; 130 offers per domain'),('Contract domains','Transfer/prepositioned; aggregate/local'),('Quotes (benchmark MWh)','0.01, 0.05, 0.10, 0.25, 0.50, 1.00'),('Task-power radii','0, 5, 10, 25\\% (declared)'),('Task scales','Targets 8/32/64; actual counts retained'),('Electrical system','9 buses; intact and 6 connected outages'),('Time resolution','15 min; shared initial/terminal states'),('Complete-job measurements','278 node jobs, including 28 GPU jobs'),('Measured-power replay','28 GPU jobs; 3 power representations')]
 write('data.tex','Evaluation populations and declared physical boundaries.','tab:data',r'p{.37\columnwidth}p{.58\columnwidth}','Domain & Population or setting',[a+' & '+b+r'\\' for a,b in data],'3pt')
 manifest={'revision':'R6 editorial','numerical_experiments_run':False,'source_files':SOURCES,'tables':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(T.glob('*.tex'))}}
 (P/'results_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 print('Bound five tables and paired statistics to frozen numerical sources.')
if __name__=='__main__':main()
