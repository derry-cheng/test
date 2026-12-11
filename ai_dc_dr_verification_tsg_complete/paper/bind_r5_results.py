"""Bind R5 empirical tables without altering the frozen R4 comparison panel."""
from pathlib import Path
import json,hashlib
import pandas as pd
P=Path(__file__).resolve().parents[1];F=P/'paper';R=P/'results/revision_r5'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def bind_r5():
    meter=R/'meter_conditioned_credit/summary.csv';m=pd.read_csv(meter)
    configs=[('energy_only',0,'Energy only'),('site_meter',1,'Site / 15 min'),('site_meter',2,'Site / 30 min'),('site_meter',4,'Site / 60 min'),('site_plus_task_meter',1,'Site + task group')]
    # The source uses the exact method identifier below; reject missing rows.
    print('Meter identifiers:',sorted(m.method.unique()))
    methods=set(m.method)
    if 'site_plus_task_meter' not in methods:
        alternatives=[x for x in methods if x not in ('energy_only','site_meter')]
        assert len(alternatives)==1
        configs[-1]=(alternatives[0],1,'Site + task group')
    rows=[]
    for method,width,label in configs:
        values=[label]
        for domain in ['single','mixed4']:
            x=m[(m.domain==domain)&(m.method==method)&(m.meter_width_slots==width)&(m.tolerance==.05)]
            assert len(x)==1,(domain,method,width)
            values.append(f'{100*x.iloc[0].certified_fraction:.2f}')
        if label=='Site + task group':values=[r'\textbf{'+v+'}' for v in values]
        rows.append(' & '.join(values)+r'\\')
    (F/'tables/independent_meter.tex').write_text(r'''\begin{table}[!t]
\centering\caption{Certified fraction of measured participant relief (\%) under declared 5\% energy/meter bands. All 28 GPU jobs appear as single jobs and in seven four-job cohorts.}\label{tab:meter}
\footnotesize\setlength{\tabcolsep}{9pt}
\begin{tabular}{@{}lrr@{}}\toprule
Measurement rows & Single jobs & Mixed cohorts\\\midrule
'''+ '\n'.join(rows)+r'''
\bottomrule\end{tabular}\end{table}
''')
    scale=R/'definitive_scaling/summary.csv';d=pd.read_csv(scale)
    assert len(d)==12,'The complete same-budget benchmark must be available'
    print('Scale fields:',list(d.columns))
    labels={'aggregate_full':'Explicit','network_separated':'Separated','hull_separated':'+ Credit hull','chordal_separated':'+ Chordal AC'}
    rows=[]
    for n in [8,32,64]:
        for v,label in labels.items():
            q=d[(d.target_jobs==n)&(d.variant==v)];assert len(q)==1
            x=q.iloc[0];gap=100*(x.objective_upper-x.objective_lower)/abs(x.objective_upper)
            vals=[f'{int(x.actual_jobs)} / {label}',f'{x.objective_lower:.3f}',f'{x.objective_upper:.3f}',f'{gap:.1f}',f'{x.end_to_end_seconds:.1f}']
            rows.append(' & '.join(vals)+r'\\')
        if n!=64:rows.append(r'\addlinespace[2pt]')
    (F/'tables/network.tex').write_text(r'''\begin{table}[!t]
\centering\caption{Same-seed, same-budget task programs. Nominal optimization budget: 60 s. $L/U$: objective bounds (USD); gap: $(U-L)/|U|$ (\%); total: end-to-end seconds. The 64-task case is outside accuracy admission.}\label{tab:ac}
\footnotesize\setlength{\tabcolsep}{2.3pt}
\begin{tabular}{@{}lrrrr@{}}\toprule
Tasks / formulation & $L$ & $U$ & Gap & Total\\\midrule
'''+ '\n'.join(rows)+r'''
\bottomrule\end{tabular}\end{table}
''')
    path=F/'results_manifest.json';j=json.loads(path.read_text())
    for p in [meter,scale,R/'functional_forecast/summary.csv',R/'native_qos_control/audit.json',R/'meter_conditioned_credit/audit.json']:
        j['source_files'].append(dict(path=str(p.relative_to(P)),sha256=sha(p)))
    j['r5_binding_sha256']=sha(Path(__file__))
    j['tables']={p.name:sha(p) for p in (F/'tables').glob('*.tex')}
    path.write_text(json.dumps(j,indent=2)+'\n')
if __name__=='__main__':bind_r5()
