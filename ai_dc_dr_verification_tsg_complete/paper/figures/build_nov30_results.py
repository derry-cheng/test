"""Current tables and plot; all values are read from frozen evaluation ledgers."""
from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
import matplotlib.pyplot as plt
import build_nov29_results as previous
import build_revision_results as style
P=Path(__file__).resolve().parents[2];F=P/'paper/figures';T=P/'paper/tables';R=P/'results';sources=[]
def rec(p):return dict(path=str(p.relative_to(P)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def main():
 # Regenerate the gate block from its immutable numerical ledgers.
 path=T/'verification.tex'
 old=P/'experiments/exp34_independent_verification/results/state_v4/summary_metrics.csv'
 gate=P/'experiments/exp38_conditional_queue/results/summary_metrics.csv'
 gate_rows=[('History with gate state',old,'HistoricalState'),('Declaration ridge with state',old,'DeclarationRidgeState'),('Extra trees with state',old,'ExtraTreesState'),('Physical boosting with state',old,'PhysicalHGBState'),('Conditional workload curve',old,'ConditionalWorkCurve'),('Meter persistence',old,'MeterPersistence'),('Unconstrained pooled forecast',old,'SingleProjection'),('Mean-only reference pool',old,'TotalOnly_0.75'),('Joint reference pool',old,'Joint_0.75'),('Empirical queue, 14-day history',gate,'EmpiricalQueue14'),('Forecast-residual queue, 14-day history',gate,'ResidualQueue14'),('Conditional queue, selected 28-day history',gate,'ConditionalQueue28'),('Conditional queue + mean risk',gate,'QueueCommonMean'),(r'\textbf{Conditional queue + joint risk}',gate,'QueueCommonJoint')]
 header=[r'\begin{table*}[!t]',r'\centering',r'\caption{Verification on the same 65 days and uncapped credit target. Gate-time and common-meter policies are distinct; comparators within each policy receive identical observations. Excess, tail, and under-credit are kWh/day; the tail uses the worst seven days. Bold values are best within each policy.}',r'\label{tab:verification}',r'\footnotesize',r'\setlength{\tabcolsep}{8pt}',r'\begin{tabular}{@{}lrrrrr@{}}',r'\toprule',r'Method & nRMSE & Excess credit & Tail excess & Under-credit & Pooled $F_1$\\',r'\midrule',r'\multicolumn{6}{@{}l}{\textit{A. Gate-time reference}}\\']
 gv=np.array([previous.selected(src,key) for label,src,key in gate_rows]);gb=np.r_[gv[:,:4].min(0),gv[:,4].max()]
 for (label,src,key),values in zip(gate_rows,gv):
  cells=[r'\textbf{'+f'{v:.3f}'+'}' if np.isclose(v,b,atol=1e-10,rtol=1e-7) else f'{v:.3f}' for v,b in zip(values,gb)]
  header.append(label+' & '+' & '.join(cells)+r'\\')
 header.append(r'\midrule');s='\n'.join(header)+'\n'
 data=pd.read_csv(R/'exp41_certified_recalibration/summary_metrics.csv').query("split=='evaluation_retrospective'").set_index('method')
 methods=[('EmpiricalQueue14','Empirical queue'),('ResidualQueue14','Forecast-residual queue'),('ConditionalQueue14','Conditional queue, selected 14-day history'),('SettlementMean','Pooled mean-risk calibration'),('SettlementJoint','Pooled joint-risk calibration'),('CoherentProjection','Coherent unconstrained calibration'),('CoherentMean','Coherent mean-risk calibration'),('CoherentJointMSE','Coherent joint MSE control'),('CoherentJointF1',r'\textbf{Coherent joint credit calibration}')]
 cols=['nrmse','mean_false_credit_kwh','tail_false_credit_kwh','mean_under_credit_kwh','f1'];v=data.loc[[k for k,_ in methods],cols].to_numpy(float);best=np.r_[v[:,:4].min(0),v[:,4].max()]
 lines=[r'\multicolumn{6}{@{}l}{\textit{B. Common-meter settlement}}\\']
 for (k,label),values in zip(methods,v):
  cells=[(r'\textbf{'+f'{val:.3f}'+'}') if np.isclose(val,b,atol=1e-10,rtol=1e-7) else f'{val:.3f}' for val,b in zip(values,best)]
  lines.append(label+' & '+' & '.join(cells)+r'\\')
 s+='\n'.join(lines)+'\n'+r'\bottomrule'+'\n'+r'\end{tabular}'+'\n'+r'\end{table*}'+'\n';path.write_text(s)
 # Five distinguishable families; full ablations remain in Table II.
 fig=plt.figure(figsize=(3.45,2.24));ax=fig.add_subplot(111)
 points=[('EmpiricalQueue14','Empirical',style.C['gray'],'o',(7,-8)),('ResidualQueue14','Residual',style.C['blue'],'D',(7,0)),('ConditionalQueue14','Conditional',style.C['purple'],'^',(-53,5)),('SettlementJoint','Pooled joint',style.C['teal'],'s',(-22,-16)),('CoherentJointF1','Coherent joint',style.C['gold'],'P',(-36,8))]
 for k,label,color,marker,offset in points:
  r=data.loc[k];ax.scatter(r.mean_false_credit_kwh,r.f1,s=28,marker=marker,color=color,zorder=4);ax.annotate(label,(r.mean_false_credit_kwh,r.f1),xytext=offset,textcoords='offset points',fontsize=8,color=color)
 ax.set(xlim=(.45,.615),ylim=(.548,.643),xlabel='Mean excess credit (kWh/day)',ylabel='Pooled credit $F_1$');ax.grid(alpha=.18,lw=.5)
 for spine in ('top','right'):ax.spines[spine].set_visible(False)
 fig.subplots_adjust(left=.17,bottom=.22,right=.98,top=.98);style.save(fig,'fig_verification_frontier')
 meter=pd.read_csv(R/'exp42_independent_power/summary_metrics.csv').query("split=='evaluation'")
 lines=[r'\begin{table}[!t]',r'\centering',r'\caption{Independent measured-power prediction over 53 dates. Mean overprediction ($O$), its worst-$\lceil0.1n\rceil$ tail ($T$), and mean underprediction ($U$) are Wh per two-hour node window. Bold numbers are column bests within each population.}',r'\label{tab:meter}',r'\footnotesize',r'\setlength{\tabcolsep}{3pt}',r'\begin{tabular}{@{}lrrrr@{}}',r'\toprule',r'Method & nRMSE & $O$ & $T$ & $U$\\',r'\midrule',r'\multicolumn{5}{@{}l}{\textit{All nodes: 4,215 windows}}\\']
 methods=[('last_observation','Persistence'),('historical_2h_mean','Historical mean'),('ridge','Ridge'),('extra_trees','Extra trees'),('projection','Unconstrained pool'),('mean_calibrated','Mean risk'),('joint_calibrated',r'\textbf{Joint risk}')];cols=['nrmse','mean_over_wh','tail_over_wh','mean_under_wh']
 for group,title in [('all',''),('GPU',r'\textit{GPU nodes: 1,474 windows}')]:
  frame=meter[meter.group.eq(group)].set_index('method');best=frame[cols].min().to_numpy()
  if group=='GPU':lines += [r'\midrule',r'\multicolumn{5}{@{}l}{'+title+r'}\\']
  for key,label in methods:
   values=frame.loc[key,cols].to_numpy(float);cells=[]
   for j,(val,b) in enumerate(zip(values,best)):
    txt=f'{val:.3f}' if j==0 else f'{val:.2f}'
    cells.append(r'\textbf{'+txt+'}' if np.isclose(val,b) else txt)
   lines.append(label+' & '+' & '.join(cells)+r'\\')
 lines += [r'\bottomrule',r'\end{tabular}',r'\end{table}'];(T/'independent_meter.tex').write_text('\n'.join(lines)+'\n')
 inputs=[old,gate,F/'build_nov29_results.py',R/'exp41_certified_recalibration/summary_metrics.csv',R/'exp41_certified_recalibration/paired_intervals.csv',R/'exp42_independent_power/summary_metrics.csv',Path(__file__),F/'build_revision_results.py'];outputs=[T/'verification.tex',T/'independent_meter.tex',F/'fig_verification_frontier.pdf',F/'fig_verification_frontier.png']
 (F/'nov30_artifact_sources.json').write_text(json.dumps(dict(inputs=[rec(x) for x in inputs],outputs=[rec(x) for x in outputs],display_rounding={'verification':3,'meter_nrmse':3,'meter_energy_wh':2},scientific_status='retrospective workload comparison; independent chronological measured-power evaluation'),indent=2)+'\n')
if __name__=='__main__':main()
