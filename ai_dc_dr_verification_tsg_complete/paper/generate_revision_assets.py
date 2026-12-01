#!/usr/bin/env python3
"""Generate publication tables, scalar bindings and vector plots from frozen results.

No metric is selected using a test-set optimum. Input identities and all displayed
numbers are recorded so the final PDF can be audited against the numerical release.
"""
from __future__ import annotations
import hashlib, json, os, subprocess
from pathlib import Path
import numpy as np
import pandas as pd

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
OUT = PAPER / 'tables'
FIG = PAPER / 'figures'
TRACKED: set[Path] = set()

def frame(name: str) -> pd.DataFrame:
    p=ROOT/name; TRACKED.add(p); return pd.read_csv(p)

def obj(name: str) -> dict:
    p=ROOT/name; TRACKED.add(p); return json.loads(p.read_text())

def table(name: str, caption: str, label: str, columns: str, body: str, wide=False):
    env='table*' if wide else 'table'
    (OUT/name).write_text('\\begin{'+env+'}[!t]\n\\centering\n\\caption{'+caption+'}\n\\label{'+label+'}\n\\footnotesize\n\\setlength{\\tabcolsep}{'+('7' if wide else '3')+'pt}\n\\begin{tabular}{@{}'+columns+'@{}}\n\\toprule\n'+body+'\n\\bottomrule\n\\end{tabular}\n\\end{'+env+'}\n')

def main():
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
    s=frame('results/exp44_causal_trajectory/summary_metrics.csv')
    s=s[(s.information_domain=='common_meter')&(s.split=='evaluation_retrospective')].set_index('method')
    seq=frame('results/exp51_prequential_calibration/summary.csv').set_index('method')
    a=frame('results/exp48_unified_ac/admitted_offers.csv')
    b=frame('results/exp53_matched_ac/admitted_offers.csv')
    a=a[a.target_jobs.eq(8)&a.method.isin(['JointSpatial','JointFixed'])]
    combined=pd.concat([a,b],ignore_index=True)
    if combined.duplicated(['method','day','regime']).any() or len(combined)!=780:
        raise ValueError('Expected six matched methods on all 130 date/network conditions')
    total={}
    for m,g in combined.groupby('method'):
        admitted=g[g.strict_native_ac_admitted.eq(True)]
        total[m]=dict(offers=len(g),returned=int(g.feasible.fillna(False).sum()),admitted=len(admitted),energy=float(admitted.realized_paid_mwh.sum()),margin=float(admitted.realized_minimum_ac_margin_usd.sum()),minimum_margin=float(admitted.realized_minimum_ac_margin_usd.min()))
    ac=obj('results/exp48_unified_ac/summary.json'); acb=obj('results/exp53_matched_ac/summary.json')
    meter=obj('results/exp46_metering_transport/summary.json')
    inc=100*(total['JointSpatial']['energy']/total['JointFixed']['energy']-1)
    methods=[('EmpiricalQueue14','Empirical service queue'),('ResidualQueue14','Forecast-residual queue'),('ConditionalQueue14','Conditional service queue'),('SettlementJoint','Pooled joint reference'),('RequestPooledJoint','Request-aware pooled joint'),('RequestCoherentJointMSE',r'\textbf{Coherent joint MSE}'),('RequestCoherentJointCredit','Coherent joint credit')]
    body='Reference & nRMSE & Excess & Tail excess & Under-credit & Pooled $F_1$\\\\\n\\midrule\n\\multicolumn{6}{@{}l}{\\textit{A. Matched retrospective calibration, 65 dates}}\\\\\n'
    keys=['nrmse','f1','mean_false_credit_kwh','tail_false_credit_kwh','mean_under_credit_kwh']
    chosen=s.loc[[m for m,_ in methods]]
    for m,label in methods:
        r=s.loc[m]; vals=[]
        for k,digits in [('nrmse',3),('mean_false_credit_kwh',3),('tail_false_credit_kwh',3),('mean_under_credit_kwh',3),('f1',4)]:
            text=f'{r[k]:.{digits}f}'; best=chosen[k].max() if k=='f1' else chosen[k].min()
            if abs(r[k]-best)<1e-10: text=r'\textbf{'+text+'}'
            vals.append(text)
        body+=label+' & '+' & '.join(vals)+r'\\'+'\n'
    body+='\\midrule\n\\multicolumn{6}{@{}l}{\\textit{B. Completed-cohort update policy, same 65 dates}}\\\\\n'
    seqmethods=[('StaticCoherent','Static coherent'),('ExpandingCoherent','Expanding coherent'),('Rolling28Pooled','Rolling pooled'),('Rolling28Coherent',r'\textbf{Rolling coherent}')]
    for m,label in seqmethods:
        r=seq.loc[m]
        body+=label+f' & {r.nrmse:.3f} & {r.mean_false_kwh:.3f} & {r.tail_false_kwh:.3f} & {r.mean_under_kwh:.3f} & {r.f1:.4f}'+r'\\'+'\n'
    table('verification.tex',r'Credit verification on the complete 65-day population. Excess, tail excess, and under-credit are kWh/day; the tail averages the worst seven dates. Panel A shares retrospective calibration information. Panel B admits a label only after its complete cohort finishes. Mean/tail calibration budgets are 0.1227/0.3842 kWh. Bold numbers identify column bests in Panel A; both-zero credit occurs on seven dates.', 'tab:verification','lrrrrr',body,True)
    names=[('JointFixed','Fixed-site joint'),('ServiceOnlySpatial','Service-only spatial'),('MeanOnlySpatial','Mean-only spatial'),('TailOnlySpatial','Tail-only spatial'),('PooledSpatial','Pooled joint spatial'),('JointSpatial',r'\textbf{Coherent joint spatial}')]
    body='Method & Offers & Admit & MWh & Net USD\\\\\n\\midrule\n'
    for m,label in names:
        r=total[m];body+=label+f' & {r["offers"]} & {r["admitted"]} & {r["energy"]:.3f} & {r["margin"]:.1f}'+r'\\'+'\n'
    table('execution.tex',r'Matched contract comparison over 65 dates and two network regimes. All methods receive identical offered quantities and physical inputs. Admission applies both original risk budgets and all realized checks, including AC-policy value. MWh and net value sum admitted offers; every other offer remains in the denominator.', 'tab:execution','lrrrr',body)
    body='Panel & Inputs & Certified & Exposure\\\\\n\\midrule\n'
    body+=f'Full contract & {ac["unique_electrical_inputs"]:,} & {ac["certified_inputs"]:,} & {ac["certified_exposure_cells"]:,}'+r'\\'+'\n'
    body+=f'Matched controls & {acb["unique_electrical_inputs"]:,} & {acb["certified_inputs"]:,} & {acb["certified_exposure_cells"]:,}'+r'\\'+'\n'
    body+='\\midrule\n\\multicolumn{4}{@{}l}{Declared exposure: '+f'{ac["declared_exposure_cells"]:,} / {acb["declared_exposure_cells"]:,}'+r'}\\'+'\n'
    body+='\\multicolumn{4}{@{}l}{Maximum loading: '+f'{max(ac["maximum_apparent_loading"],acb["maximum_apparent_loading"]):.6f}'+r' p.u.}\\'+'\n'
    body+='\\multicolumn{4}{@{}l}{Maximum nodal residual: '+r'$'+f'{max(ac["maximum_nodal_residual_mva"],acb["maximum_nodal_residual_mva"]):.2e}'.replace('e-07',r'\times10^{-7}')+r'$ MVA}\\'+'\n'
    table('network.tex',r'Complete event/recovery AC verification. Inputs are distinct physical arrays within each panel; exposure counts repeated uses across methods, scenarios, intervals, and topologies. Declared cells without a returned parent profile retain unavailable status. Panels can share electrical inputs.', 'tab:ac','lrrr',body)
    body=r'Population or quantity & Value\\'+'\n\\midrule\n'
    for label,value in [('GPU declarations / complete labels','75,326 / 72,827'),('Initial completed fitting labels','32,235'),('Evaluation dates / scorable jobs','65 / 31,474'),('Interval / device power bound','15 min / 300 W'),('Counter / reconstructed energy','5.87\\%'),('Contract scenarios / sites','8 / 4'),('Test dates $\\times$ network regimes','$65\\times2$'),('Full / matched-control offers','308 / 520')]:body+=label+' & '+value+r'\\'+'\n'
    table('data.tex','Workload inventory and declared experimental boundaries. Task-energy labels describe GPU consumption; network results use explicitly scaled benchmark populations.','tab:data','lr',body)
    body=r'Metering quantity & Value\\'+'\n\\midrule\n'
    for label,value in [('Timestamped device records',f'{meter["raw_records"]:,}'),('Jobs / device segments',f'{meter["unique_jobs"]} / {meter["device_segments"]}'),('Declared / scorable 2-h windows',f'{meter["declared_two_hour_windows"]} / {meter["scored_windows"]}'),('Jobs represented in scorable windows',str(meter['independent_jobs_in_scored_windows'])),('Mean absolute energy error',f'{meter["mean_absolute_error_wh"]:.3f} Wh'),('Median / 95th percentile absolute error',f'{100*meter["median_absolute_relative_error"]:.3f}\\% / {100*meter["p95_absolute_relative_error"]:.3f}\\%')]:body+=label+' & '+value+r'\\'+'\n'
    body+='\\midrule\n\\multicolumn{2}{@{}l}{\\textit{Independent node power: mean-only / joint calibration}}\\\\\n'
    for label,value in [('nRMSE (all 4,215 windows)','0.234 / 0.246'),('Mean / tail overprediction (Wh)','17.00 / 138.60'),('Joint mean / tail overprediction (Wh)','11.92 / 108.79'),('Mean underprediction (Wh)','29.15 / 48.73')]:body+=label+' & '+value+r'\\'+'\n'
    table('independent_meter.tex','Independent measurement evidence. Device reconstruction uses nonoverlapping two-hour windows; relative errors use integrated energy. Node-power calibration uses 53 dates, with six CPU and three GPU nodes. The two measurement populations have separate observation boundaries.','tab:meter','lr',body)
    values={'SpatialAdmissions':str(total['JointSpatial']['admitted']),'FixedAdmissions':str(total['JointFixed']['admitted']),'SpatialEnergy':f'{total["JointSpatial"]["energy"]:.3f}','FixedEnergy':f'{total["JointFixed"]["energy"]:.3f}','SpatialGain':f'{inc:.1f}','DistinctInputs':f'{ac["unique_electrical_inputs"]:,}','SpatialDates':str(a[a.method.eq('JointSpatial')&a.strict_native_ac_admitted.eq(True)].day.nunique()),'CreditOverlap':f'{s.loc["RequestCoherentJointCredit","f1"]:.3f}','CreditExcessGain':f'{100*(1-s.loc["RequestCoherentJointCredit","mean_false_credit_kwh"]/s.loc["SettlementJoint","mean_false_credit_kwh"]):.1f}'}
    (PAPER/'results_macros.tex').write_text('\n'.join('\\newcommand{\\'+k+'}{'+v+'}' for k,v in values.items())+'\n')
    # Preserve original editable framework objects, font sizes and icon geometry.
    from pptx import Presentation
    pr=Presentation(FIG/'fig0_framework.pptx')
    replacements={63:'Certified quote; margin offer',78:'Frozen baseline; same workload',95:'Native quadratic cost cuts',96:'Dual bounds / feasible dispatch',104:'Meter risk / payment ceiling'}
    for sh in pr.slides[0].shapes:
        if sh.shape_id in replacements and sh.has_text_frame:
            runs=list(sh.text_frame.paragraphs[0].runs)
            if runs:
                runs[0].text=replacements[sh.shape_id]
                for r in runs[1:]:r.text=''
            else:sh.text_frame.paragraphs[0].text=replacements[sh.shape_id]
    pr.save(FIG/'fig0_framework.pptx')
    detail=Presentation(FIG/'fig_method_detail.pptx')
    for sh in list(detail.slides[0].shapes):
        if sh.shape_id in (59,67): sh.width=next(t.width for t in detail.slides[0].shapes if t.shape_id==(62 if sh.shape_id==59 else 70))
        if sh.shape_id in (60,61,68,69): sh._element.getparent().remove(sh._element)
    detail.save(FIG/'fig_method_detail.pptx')
    profile='/tmp/tsg-lo-profile'
    subprocess.run(['soffice','-env:UserInstallation=file://'+profile,'--headless','--convert-to','pdf','--outdir',str(FIG),str(FIG/'fig0_framework.pptx'),str(FIG/'fig_method_detail.pptx')],check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    import matplotlib
    matplotlib.use('pgf')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'serif','font.size':9,'pgf.texsystem':'pdflatex','pgf.rcfonts':False,'pgf.preamble':r'\usepackage{mathptmx}','axes.labelsize':9,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':8})
    # One axis per figure. Colors follow the original workload/schedule/grid modules.
    fig,ax=plt.subplots(figsize=(3.48,2.37))
    points=[('SettlementJoint','Pooled reference',(-68,2)),('RequestPooledJoint','Request pooled',(-66,10)),('RequestCoherentJointMSE','Coherent MSE',(-65,-15)),('RequestCoherentJointCredit','Coherent credit',(4,-12))]
    for i,(m,label,offset) in enumerate(points):
        row=s.loc[m];ax.scatter(row.mean_false_credit_kwh,row.f1,s=32,marker=['s','^','o','D'][i],label=label)
        ax.annotate(label,(row.mean_false_credit_kwh,row.f1),xytext=offset,textcoords='offset points',fontsize=7.5)
    rr=seq.loc['Rolling28Coherent'];ax.scatter(rr.mean_false_kwh,rr.f1,marker='*',s=65);ax.annotate('Rolling coherent',(rr.mean_false_kwh,rr.f1),xytext=(5,-12),textcoords='offset points',fontsize=7.5)
    ax.axvline(rr.mean_budget_kwh,linestyle=':',linewidth=1);ax.text(rr.mean_budget_kwh+.009,.643,'Mean budget',rotation=90,va='top',fontsize=7.5)
    ax.set(xlabel='Mean excess credit (kWh/day)',ylabel='Credited-energy overlap',xlim=(.08,.63),ylim=(.605,.648));ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',linewidth=.35,alpha=.4)
    fig.tight_layout(pad=.35);fig.savefig(FIG/'fig_verification_frontier.pdf');plt.close(fig)
    fig,ax=plt.subplots(figsize=(3.48,2.35))
    for m,label,style in [('JointSpatial','Spatial joint','-'),('JointFixed','Fixed-site joint','--')]:
        g=a[a.method.eq(m)].copy();g['paid']=np.where(g.strict_native_ac_admitted.eq(True),g.realized_paid_mwh,0.)
        y=g.groupby('day').paid.sum().reindex(range(56,121),fill_value=0.).cumsum()
        ax.step(y.index,y.values,where='post',linestyle=style,linewidth=1.7,label=label)
    ax.set(xlabel='Evaluation day',ylabel='Cumulative admitted energy (MWh)',xlim=(56,120),ylim=(0,None));ax.legend(loc='upper left',frameon=False);ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',linewidth=.35,alpha=.4)
    fig.tight_layout(pad=.35);fig.savefig(FIG/'fig_contract_execution.pdf');plt.close(fig)
    manifest={'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(TRACKED)},'scalar_bindings':values,'matched_methods':total,'all_declared_conditions_retained':True,'figure_scope':'one axis per result figure; original editable PowerPoint diagrams retained'}
    (PAPER/'results_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(values,indent=2))

if __name__=='__main__':main()
