"""Redraw R6 result figures from frozen observations and resampling indices.

Reaggregation is solely for visualization. No prediction, optimization, or
experimental record is modified, selected, or regenerated.
"""
from pathlib import Path
import json,hashlib,os
os.environ.setdefault('MPLCONFIGDIR','/mnt/data/r6_checks/mpl')
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];F=ROOT/'paper/figures';O=ROOT/'reports/revision_r6'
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
 a=np.load(source('results/revision_r4/forecast/predictions.npz'));b=np.load(source('results/revision_r4/posterior_action/predictions.npz'));c=np.load(source('results/revision_r5/functional_forecast/predictions.npz'))
 mask=(a['days']>=56)&(a['days']<=120);assert np.array_equal(a['days'][mask],np.arange(56,121))
 truth=np.maximum(a['truth'][mask]-a['meter'][mask],0)
 methods=[('PooledMSE','Pooled / MSE',a),('CoherentMSE','Joint / MSE',a),('PooledAbsolute','Pooled / absolute',a),('CoherentAbsolute','Joint / absolute',a),('PooledFractional','Pooled / overlap',a),('CoherentFractional','Joint / overlap',a),('prediction','Posterior / overlap',b),('Cone','Nonnegative cone',c),('TemporalCone','Temporal cone',c)]
 points=[]
 for key,label,z in methods:
  pick=(z['days']>=56)&(z['days']<=120);assert np.array_equal(z['days'][pick],np.arange(56,121))
  assert np.allclose(z['truth'][pick],a['truth'][mask]);q=np.maximum(z[key][pick]-z['meter'][pick],0)
  n=2*np.minimum(q,truth).sum((1,2));d=(q+truth).sum((1,2));v=n.sum()/d.sum();draw=n[idx].sum(1)/d[idx].sum(1);lo,hi=np.quantile(draw,[.025,.975]);points.append({'method':key,'label':label,'f1':v,'lower95':lo,'upper95':hi})
 pd.DataFrame(points).to_csv(O/'forecast_plot_values.csv',index=False)
 fig,ax=plt.subplots(figsize=(3.50,2.72))
 for j,p in enumerate(points):
  col=TEAL if j==0 else GREY
  ax.errorbar(p['f1'],j,xerr=[[p['f1']-p['lower95']],[p['upper95']-p['f1']]],fmt='D' if j==0 else 'o',color=col,ecolor=col,capsize=2,linewidth=1.1,markersize=4 if j==0 else 3.4,zorder=3)
 ax.set_yticks(range(len(points)),[p['label'] for p in points]);ax.get_yticklabels()[0].set_fontweight('bold')
 ax.set_ylim(len(points)-.45,-.55);ax.set_xlim(.28,.88);ax.set_xticks([.3,.45,.6,.75]);ax.set_xlabel('Credit overlap $F_1$')
 ax.grid(axis='x',color='#DCE2E7',linewidth=.5,zorder=0);ax.tick_params(axis='y',length=0)
 fig.subplots_adjust(left=.365,right=.985,top=.985,bottom=.17);fig.savefig(F/'fig_forecast_overlap.pdf');plt.close(fig)
 df=pd.read_csv(source('results/revision_r4/credit_frontier/scored_contracts.csv'))
 df=df[(df.data_domain=='prepositioned')&(df.service_scope=='site0')&(df.envelope=='coupled')&(df.radius==.05)]
 fig,ax=plt.subplots(figsize=(3.5,2.52));frontier=[]
 for method,label,marker,col,lw in [('ProposedSpatial','MCC-spatial','o',TEAL,1.7),('ProposedFixed','MCC-fixed','s',BLUE,1.2),('DCMarketSpatial','DC-market','^',GREY,1.2)]:
  xx=[];yy=[];lows=[];highs=[]
  for quote,g in df[df.method==method].groupby('quote_mwh'):
   assert len(g)==130
   val=(g.full_settlement.astype(float)*quote).groupby(g.day).sum().reindex(range(56,121),fill_value=0).to_numpy();draw=val[idx].sum(1);lo,hi=np.quantile(draw,[.025,.975])
   xx.append(quote);yy.append(val.sum());lows.append(lo);highs.append(hi);frontier.append({'method':method,'quote':quote,'energy':val.sum(),'lower95':lo,'upper95':hi})
  if method=='ProposedSpatial':ax.fill_between(xx,lows,highs,color=col,alpha=.14,linewidth=0)
  ax.plot(xx,yy,marker=marker,color=col,markersize=3.8,linewidth=lw,label=label,zorder=4)
 ax.set_xscale('log');ax.set_xticks([.01,.05,.1,.25,.5,1.],['.01','.05','.10','.25','.50','1.00'])
 ax.set_xlabel('External quotation (benchmark MWh)');ax.set_ylabel('Qualified energy (benchmark MWh)');ax.set_ylim(bottom=0)
 ax.grid(axis='y',color='#DCE2E7',linewidth=.5)
 leg=ax.legend(frameon=False,fontsize=8.3,loc='upper left',handlelength=1.6,labelspacing=.35)
 for t in leg.get_texts():
  if t.get_text().startswith('MCC'):t.set_fontweight('bold')
 fig.subplots_adjust(left=.19,right=.98,top=.985,bottom=.20);fig.savefig(F/'fig_quote_frontier.pdf');plt.close(fig)
 pd.DataFrame(frontier).to_csv(O/'quote_plot_values.csv',index=False)
 m=pd.read_csv(source('results/revision_r5/meter_conditioned_credit/summary.csv'));m=m[m.tolerance==.05]
 configs=[('energy_only',0,'Energy only'),('site_meter',1,'Site / 15 min'),('site_meter',2,'Site / 30 min'),('site_meter',4,'Site / 60 min'),('site_plus_task_meter',1,'Site + task group')]
 fig,ax=plt.subplots(figsize=(3.50,2.45));mvals=[]
 for j,(method,width,label) in enumerate(configs):
  vals=[]
  for domain in ['single','mixed4']:
   p=m[(m.domain==domain)&(m.method==method)&(m.meter_width_slots==width)];assert len(p)==1
   v=float(p.iloc[0].certified_fraction)*100;vals.append(v);mvals.append({'domain':domain,'configuration':label,'certified_percent':v})
  ax.plot(vals,[j-.10,j+.10],color='#B4BEC7',linewidth=.8,zorder=1)
  ax.scatter(vals[0],j-.10,s=24,marker='o',facecolors='white',edgecolors=BLUE,linewidths=1.1,label='Single task' if j==0 else None,zorder=3)
  ax.scatter(vals[1],j+.10,s=23,marker='s',color=TEAL,label='Mixed cohort' if j==0 else None,zorder=3)
  if j==4:ax.axhspan(j-.39,j+.39,color=TEAL,alpha=.065,zorder=0)
 ax.set_yticks(range(len(configs)),[x[2] for x in configs]);ax.get_yticklabels()[-1].set_fontweight('bold')
 ax.set_ylim(4.65,-.65);ax.set_xlim(-3,103);ax.set_xticks([0,25,50,75,100]);ax.set_xlabel(r'Certified participant relief (\%)')
 ax.tick_params(axis='y',length=0);ax.grid(axis='x',color='#DCE2E7',linewidth=.5)
 ax.legend(loc='upper center',bbox_to_anchor=(.57,1.22),frameon=False,fontsize=8.1,ncol=2,handletextpad=.4,columnspacing=.9)
 fig.subplots_adjust(left=.37,right=.98,top=.84,bottom=.20);fig.savefig(F/'fig_meter_resolution.pdf');plt.close(fig)
 pd.DataFrame(mvals).to_csv(O/'meter_plot_values.csv',index=False)
 manifest={'revision':'R6 editorial visualization','new_experiments':False,'sources':SOURCES,'palette':{'credit':BLUE,'MCC':TEAL,'grid_value':AMBER,'comparison':GREY},'font':'Times-compatible Nimbus Roman, consistent with body','figures':{n:hashlib.sha256((F/n).read_bytes()).hexdigest() for n in ['fig_forecast_overlap.pdf','fig_quote_frontier.pdf','fig_meter_resolution.pdf']}}
 (O/'result_figure_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 print('Three result figures redrawn from frozen records; all dates, jobs, and comparison methods retained.')
if __name__=='__main__':main()
