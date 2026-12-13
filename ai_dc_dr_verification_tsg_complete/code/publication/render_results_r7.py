"""Redraw R7 result figures from frozen observations and resampling indices.

Reaggregation is solely for visualization. No prediction, optimization, or
experimental record is modified, selected, or regenerated.
"""
from pathlib import Path
import json,hashlib,os
os.environ.setdefault('MPLCONFIGDIR','/mnt/data/r6_checks/mpl')
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];F=ROOT/'paper/figures';O=ROOT/'reports/revision_r7'
BLUE='#2E5F91';TEAL='#118377';GREY='#68798B';AMBER='#A57016'
SOURCES=[]
def source(rel):
 p=ROOT/rel;SOURCES.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()});return p

def main():
 import matplotlib
 matplotlib.use('pgf')
 import matplotlib.pyplot as plt
 plt.rcParams.update({'font.family':'serif','font.size':9,'pgf.texsystem':'pdflatex','pgf.rcfonts':False,'pgf.preamble':r'\pdfmapfile{=ps2pk35.map}\usepackage{mathptmx}', 'axes.labelsize':9, 'xtick.labelsize':8.5,'ytick.labelsize':8.5, 'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.7})
 idx=np.load(source('results/revision_r4/statistics/bootstrap_indices.npz'))['indices'];assert idx.shape==(2000,65)
 a=np.load(source('results/revision_r4/forecast/predictions.npz'));b=np.load(source('results/revision_r4/posterior_action/predictions.npz'));c=np.load(source('results/revision_r5/functional_forecast/predictions.npz'));extra=np.load(source('results/revision_r7/fractional_forecast/predictions.npz'))
 mask=(a['days']>=56)&(a['days']<=120);assert np.array_equal(a['days'][mask],np.arange(56,121))
 truth=np.maximum(a['truth'][mask]-a['meter'][mask],0)
 methods=[('PooledMSE','Pooled / MSE',a),('CoherentMSE','Joint / MSE',a),('PooledAbsolute','Pooled / absolute',a),('CoherentAbsolute','Joint / absolute',a),('PooledFractional','Pooled / overlap',a),('CoherentFractional','Joint / overlap',a),('prediction','Posterior / overlap',b),('Cone','Nonnegative cone',c),('TemporalCone','Temporal cone',c),('OverlapCone','Fractional / cone',extra),('OverlapTemporal','Fractional / temporal',extra)]
 points=[]
 for key,label,z in methods:
  pick=(z['days']>=56)&(z['days']<=120);assert np.array_equal(z['days'][pick],np.arange(56,121))
  assert np.allclose(z['truth'][pick],a['truth'][mask]);q=np.maximum(z[key][pick]-z['meter'][pick],0)
  n=2*np.minimum(q,truth).sum((1,2));d=(q+truth).sum((1,2));v=n.sum()/d.sum();draw=n[idx].sum(1)/d[idx].sum(1);lo,hi=np.quantile(draw,[.025,.975]);points.append({'method':key,'label':label,'f1':v,'lower95':lo,'upper95':hi})
 pd.DataFrame(points).to_csv(O/'forecast_plot_values.csv',index=False)
 fig,ax=plt.subplots(figsize=(3.50,2.95))
 for j,p in enumerate(points):
  col=TEAL if j==0 else GREY
  ax.errorbar(p['f1'],j,xerr=[[p['f1']-p['lower95']],[p['upper95']-p['f1']]],fmt='D' if j==0 else 'o',color=col,ecolor=col,capsize=2,linewidth=1.1,markersize=4 if j==0 else 3.4,zorder=3)
 ax.set_yticks(range(len(points)),[p['label'] for p in points]);ax.get_yticklabels()[0].set_fontweight('bold')
 ax.set_ylim(len(points)-.45,-.55);ax.set_xlim(.28,.88);ax.set_xticks([.3,.45,.6,.75]);ax.set_xlabel('Credit overlap $F_1$')
 ax.grid(axis='x',color='#DCE2E7',linewidth=.5,zorder=0);ax.tick_params(axis='y',length=0)
 fig.subplots_adjust(left=.365,right=.985,top=.985,bottom=.17);fig.savefig(F/'fig_forecast_overlap.pdf');plt.close(fig)
 ci=pd.read_csv(source('results/revision_r4/statistics/paired_intervals.csv'))
 ci=ci[(ci.data_domain=='prepositioned')&(ci.service_scope=='site0')&(ci.metric=='settled_energy_mwh')]
 fig,ax=plt.subplots(figsize=(3.5,2.35))
 pair_records=[]
 for j,(ctrl,label,col,marker) in enumerate([('ProposedFixed','Spatial − fixed',BLUE,'s'),('DCMarketSpatial','Spatial − DC market',TEAL,'o')]):
  g=ci[ci.control==ctrl].sort_values('quote_mwh');x=g.quote_mwh.to_numpy();y=g.difference.to_numpy();lo=g.lower95.to_numpy();hi=g.upper95.to_numpy()
  ax.errorbar(x*(.96 if j==0 else 1.04),y,yerr=[y-lo,hi-y],color=col,marker=marker,markersize=3.3,capsize=2,linewidth=1.1,label=label)
  pair_records.extend(g.to_dict('records'))
 ax.axhline(0,color=GREY,linewidth=.7,linestyle='--');ax.set_xscale('log');ax.set_xticks([.01,.05,.1,.25,.5,1.],['.01','.05','.10','.25','.50','1.00'])
 ax.set_xlabel('External quotation (benchmark MWh)');ax.set_ylabel('Paired qualified-energy gain (MWh)')
 ax.grid(axis='y',color='#DCE2E7',linewidth=.5);ax.legend(frameon=False,fontsize=8.0,loc='best')
 fig.subplots_adjust(left=.19,right=.98,top=.98,bottom=.22);fig.savefig(F/'fig_quote_frontier.pdf');plt.close(fig)
 pd.DataFrame(pair_records).to_csv(O/'quote_plot_values.csv',index=False)
 m=pd.read_csv(source('results/revision_r7/meter_design/summary.csv'))
 fig,ax=plt.subplots(figsize=(3.50,2.35));records=[]
 for noise,col,marker in [(.005,BLUE,'s'),(.01,TEAL,'o')]:
  g=m[m.noise_full_scale==noise].sort_values(['selected','ambiguity_fraction']);u=g.drop_duplicates(['selected','designed_fraction'])
  ax.plot(u.selected,100*u.designed_fraction,color=col,marker=marker,markersize=4.,linewidth=1.3,label=f'{noise*100:g}\\% full scale')
  level=100*float(g.all_group_samples_fraction.iloc[0]);ax.axhline(level,color=col,linewidth=.8,linestyle='--',alpha=.7)
  ax.scatter([56],[level],color=col,marker=marker,s=25,facecolors='none')
  records.extend(g.to_dict('records'))
 ax.set_xlim(12,60);ax.set_ylim(90,100);ax.set_xticks([16,28,38,56]);ax.set_yticks([90,92,94,96,98,100]);ax.set_xlabel('Acquired task-group observations');ax.set_ylabel(r'Certified participant relief (\%)')
 ax.grid(axis='y',color='#DCE2E7',linewidth=.5);ax.legend(loc='lower right',frameon=False,fontsize=8.1)
 fig.subplots_adjust(left=.18,right=.98,top=.98,bottom=.22);fig.savefig(F/'fig_meter_resolution.pdf');plt.close(fig)
 pd.DataFrame(records).to_csv(O/'meter_plot_values.csv',index=False)
 manifest={'revision':'R7 editorial visualization','new_experiments':True,'sources':SOURCES,'palette':{'credit':BLUE,'MCC':TEAL,'grid_value':AMBER,'comparison':GREY},'font':'Times-compatible Nimbus Roman, consistent with body','figures':{n:hashlib.sha256((F/n).read_bytes()).hexdigest() for n in ['fig_forecast_overlap.pdf','fig_quote_frontier.pdf','fig_meter_resolution.pdf']}}
 (O/'result_figure_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 print('Three result figures redrawn from frozen records; all dates, jobs, and comparison methods retained.')
if __name__=='__main__':main()
