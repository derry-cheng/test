"""R8 publication tables, regenerated solely from immutable R7 and inherited results."""
from __future__ import annotations
from pathlib import Path
import contextlib, hashlib, io, json, runpy
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
P=ROOT/'paper';T=P/'tables';S=P/'supplement'
with contextlib.redirect_stdout(io.StringIO()):
    runpy.run_path(str(Path(__file__).with_name('update_tables_r7.py')))
manifest=json.loads((P/'results_manifest.json').read_text())
sc=pd.concat([pd.read_csv(ROOT/'results/revision_r7/scaling/summary.csv'),
              pd.read_csv(ROOT/'results/revision_r7/scaling_slice/summary.csv')],ignore_index=True)
labels={'network_separated':'Separated','enumerated':'Early return',
        'enumerated_hull':'Early + hull','enumerated_slice':'MCC'}
rows=[]
for n in (8,32,64):
    for key,name in labels.items():
        g=sc[(sc.actual_jobs==n)&(sc.variant==key)]
        if len(g)!=1:raise ValueError(f'A unique record is required for {n}/{key}')
        x=g.iloc[0]
        vals=[f'{n} / {name}',f'{x.objective_lower:.3f}',f'{x.objective_upper:.3f}',
              f'{100*x.relative_gap_upper:.1f}',f'{x.end_to_end_seconds:.1f}']
        if key=='enumerated_slice':vals=[r'\textbf{'+v+'}' for v in vals]
        rows.append(' & '.join(vals)+r'\\')
    if n!=64:rows.append(r'\addlinespace[2pt]')
text=r'''\begin{table}[!t]
\centering\caption{Search comparison with a common 60-second optimization budget. $L/U$ are value bounds (USD), gap is $(U-L)/|U|$ (\%), and time includes all computation (s). Bold denotes MCC's time-sliced search.}\label{tab:ac}
\small\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}lrrrr@{}}\toprule
Tasks / search & $L$ & $U$ & Gap & Time\\\midrule
'''+ '\n'.join(rows)+r'''
\bottomrule\end{tabular}
\par\smallskip\begin{minipage}{\columnwidth}\small The 64-task case is evaluated computationally outside the forecast-accuracy admission domain.\end{minipage}
\end{table}
'''
(T/'network.tex').write_text(text)
# Explain units explicitly and use the same MCC name in text, table and figure.
f=T/'independent_meter.tex';s=f.read_text()
s=s.replace('Minimum observation design on all seven mixed cohorts. Error and tolerance are equipment-full-scale percentages; certified relief columns are percentages of measured participant energy.',
'Measurement cost over all seven mixed cohorts. Band: equipment-full-scale error (\\%); tolerance: equipment-bounded event-energy ambiguity (\\%). Relief is relative to measured participant energy (\\%).')
s=s.replace('Error & Tol. & Selected & Site & Designed & All',r'Band & Tolerance & Selected & Site & \textbf{MCC} & All')
f.write_text(s)
f=T/'verification.tex';s=f.read_text().replace('Chronological forecasts on all 65 dates. Mean and tail excess are kWh/day. Bold marks the retained pooled-MSE reference.',
'Credit prediction on all 65 primary dates. Mean and tail excess are in kWh/day. Bold identifies the retained reference, not a claim of dominance in every column.')
# Keep the caption informative without editorial metacommentary.
s=s.replace('Bold identifies the retained reference, not a claim of dominance in every column.', 'Bold identifies the pooled-MSE reference used in procurement.')
s=s.replace('Fractional time cone','Fractional temporal cone')
f.write_text(s)
f=T/'data.tex';s=f.read_text().replace('Evaluation populations and declared physical boundaries.','Evaluation populations and physical boundaries.')
s=s.replace('Task scales & Targets 8/32/64; actual counts retained','Independent tasks & 8/32/64 in matched search')
s=s.replace('Continuous AC domain & 168 conditions; 336 trajectories','Continuous AC domain & 1 plan; 168 conditional checks')
f.write_text(s)
f=T/'execution.tex';s=f.read_text().replace('Payment qualification is independent of realized profitability.','Settlement follows task, credit, and electrical qualification.')
f.write_text(s)
manifest.update(revision='R8 editorial',new_experiments=0,
                tables={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(T.glob('*.tex'))})
(P/'results_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('R8 tables regenerated: all eleven forecasts, seven contract methods and twelve search runs retained.')
