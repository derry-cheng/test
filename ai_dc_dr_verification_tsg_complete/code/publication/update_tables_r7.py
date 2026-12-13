"""Bind all manuscript tables to the preserved historical and new experiment records."""
from pathlib import Path
import json,hashlib,runpy
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];P=ROOT/'paper';T=P/'tables';S=P/'supplement'
# Historical tables and controls retain their canonical generator and sources.
old=runpy.run_path(str(Path(__file__).with_name('update_tables.py')));old['main']()
sources=json.loads((P/'results_manifest.json').read_text())['source_files']
def read(rel):
 p=ROOT/rel;sources.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()});return pd.read_csv(p)
write=old['write'];bold=old['bold']
f=read('results/revision_r7/fractional_forecast/summary.csv').query("domain=='primary'")
text=(T/'verification.tex').read_text();rows=[]
for key,label in [('OverlapCone','Fractional cone'),('OverlapTemporal','Fractional time cone')]:
 x=f[f.model==key].iloc[0];rows.append(label+' & '+' & '.join(f'{x[k]:.4f}' for k in ['nrmse','f1','mean_excess_kwh','tail_excess_kwh'])+r'\\')
text=text.replace(r'\midrule Fit budget','\n'.join(rows)+'\n'+r'\midrule Fit budget');(T/'verification.tex').write_text(text)
# Preserve old physical-profile and integer panels in the supplement.
oldmeter=(T/'independent_meter.tex').read_text().replace('tab:meter','tab:oldprofiles')
(S/'profile_value_table.tex').write_text(oldmeter)
oldscale=(T/'network.tex').read_text().replace('tab:ac','tab:oldscale')
(S/'previous_scale_table.tex').write_text(oldscale)
sc=pd.concat([read('results/revision_r7/scaling/summary.csv'),read('results/revision_r7/scaling_slice/summary.csv')],ignore_index=True)
rows=[];fullrows=[]
labels={'network_separated':'Separated','enumerated':'Early return','enumerated_hull':'Early + hull','enumerated_slice':'Time-sliced'}
for n in [8,32,64]:
 for key in labels:
  x=sc[(sc.actual_jobs==n)&(sc.variant==key)].iloc[0]
  vals=[f'{n} / {labels[key]}',f'{x.objective_lower:.3f}',f'{x.objective_upper:.3f}',f'{100*x.relative_gap_upper:.1f}',f'{x.end_to_end_seconds:.1f}']
  if key=='enumerated_slice':vals=list(map(bold,vals))
  row=' & '.join(vals)+r'\\';fullrows.append(row)
  if key!='enumerated_hull':rows.append(row)
 if n!=64:rows.append(r'\addlinespace[2pt]');fullrows.append(r'\addlinespace[2pt]')
caption=r'Matched 60-second searches. $L/U$: value bounds in USD; gap: $(U-L)/|U|$ (\%); time: all-in seconds. Bold marks time-sliced verified search.'
write('network.tex',caption,'tab:ac','lrrrr','Tasks / search & $L$ & $U$ & Gap & Time',rows,'3pt',note='The 64-task case is outside the separate forecast-accuracy admission domain.')
write('_full_scale.tex',caption,'tab:r7allscale','lrrrr','Tasks / search & $L$ & $U$ & Gap & Time',fullrows,'4pt')
(S/'new_scale_table.tex').write_text((T/'_full_scale.tex').read_text());(T/'_full_scale.tex').unlink()
m=read('results/revision_r7/meter_design/summary.csv');rows=[]
for _,x in m.iterrows():
 vals=[f'{x.noise_full_scale*100:g}',f'{x.ambiguity_fraction*100:g}',f'{int(x.selected)}/56',f'{100*x.site_only_fraction:.1f}',f'{100*x.designed_fraction:.1f}',f'{100*x.all_group_samples_fraction:.1f}']
 vals[2]=bold(vals[2]);vals[4]=bold(vals[4]);rows.append(' & '.join(vals)+r'\\')
write('independent_meter.tex',r'Minimum observation design on all seven mixed cohorts. Error and tolerance are equipment-full-scale percentages; certified relief columns are percentages of measured participant energy.','tab:meter','rrrrrr',r'Error & Tol. & Selected & Site & Designed & All',rows,'3pt')
r=read('results/revision_r7/robust_reserve/summary.csv');rows=[]
for _,x in r.iterrows():rows.append(' & '.join([f'{100*x.radius:g}',f'{int(x.continuous_ac)}/{int(x.conditions)}',f'{x.minimum_margin_usd:.6f}',f'{x.minimum_credit_mwh:.6f}',f'{x.minimum_payable_mwh:.6f}',f'{x.maximum_contraction:.6f}'])+r'\\')
write('_joint.tex',r'Common-box continuous AC, credit and economic verification. Margins are after resource cost and the 0.01 benchmark MWh quotation.','tab:r7joint','rrrrrr',r'Radius (\%) & Passed & Margin (USD) & Signed (MWh) & Payable (MWh) & Contraction',rows,'4pt')
(S/'joint_table.tex').write_text((T/'_joint.tex').read_text());(T/'_joint.tex').unlink()
d=(T/'data.tex').read_text().replace(r'Measured-power replay & 28 GPU jobs; 3 power representations\\',r'Continuous AC domain & 168 conditions; 336 trajectories\\'+'\n'+r'Measurement design & 7 cohorts; 42 exact designs\\');(T/'data.tex').write_text(d)
manifest={'revision':'R7','source_files':sources,'tables':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(T.glob('*.tex'))}}
(P/'results_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('R7 tables bound to historical records, 12 fresh integer solves, 42 designs and 168 continuous-box conditions.')
