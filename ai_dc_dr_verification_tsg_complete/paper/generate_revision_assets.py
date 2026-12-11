#!/usr/bin/env python3
"""Rebuild manuscript plots from the frozen paired samples and exact result tables.

Editable PowerPoint diagrams retain the reviewed template. No fonts are bundled.
"""
from pathlib import Path
import json,os,hashlib
os.environ.setdefault('MPLCONFIGDIR','/mnt/data/tsg_r4_matplotlib')
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('pgf')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];R=P/'results/revision_r4';F=P/'paper/figures'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 plt.rcParams.update({'font.family':'serif','font.size':9,'pgf.texsystem':'pdflatex','pgf.rcfonts':False,'pgf.preamble':r'\pdfmapfile{=ps2pk35.map}\usepackage{mathptmx}'})
 stats=R/'statistics';stats.mkdir(exist_ok=True)
 index=stats/'bootstrap_indices.npz'
 rng=np.random.default_rng(20261209);starts=rng.integers(0,65,size=(2000,10));idx=((starts[:,:,None]+np.arange(7))%65).reshape(2000,-1)[:,:65]
 if index.exists():assert np.array_equal(np.load(index)['indices'],idx)
 else:np.savez_compressed(index,indices=idx,source_days=np.arange(56,121))
 z=np.load(R/'forecast/predictions.npz');post=np.load(R/'posterior_action/predictions.npz')
 mask=z['days']<=120;truth=np.maximum(z['truth'][mask]-z['meter'][mask],0)
 methods=['PooledMSE','CoherentMSE','PooledAbsolute','CoherentAbsolute','PooledFractional','CoherentFractional','Posterior']
 labels=['Pooled MSE','Coherent MSE','Pooled absolute','Coherent absolute','Pooled overlap','Coherent overlap','Posterior overlap'];points=[];intervals=[]
 for name in methods:
  pp=post['prediction'] if name=='Posterior' else z[name][mask]
  q=np.maximum(pp-z['meter'][mask],0)
  num=2*np.minimum(q,truth).sum((1,2));den=(q+truth).sum((1,2));value=num.sum()/den.sum()
  draw=num[idx].sum(1)/den[idx].sum(1);lo,hi=np.quantile(draw,[.025,.975]);points.append(value);intervals.append([value-lo,hi-value])
 fig,ax=plt.subplots(figsize=(3.5,2.55));positions=np.arange(len(methods))
 ax.errorbar(points,positions,xerr=np.asarray(intervals).T,fmt='o',capsize=2,linewidth=1.1,markersize=4)
 ax.set_yticks(positions,labels);ax.invert_yaxis();ax.set_xlabel('Pooled credit overlap $F_1$');ax.grid(axis='x',alpha=.2);ax.set_xlim(.25,.9)
 ax.tick_params(axis='both',labelsize=8);fig.subplots_adjust(left=.36,right=.98,top=.97,bottom=.20);fig.savefig(F/'fig_forecast_overlap.pdf');plt.close(fig)
 d=pd.read_csv(R/'credit_frontier/scored_contracts.csv')
 d=d[d.data_domain.eq('prepositioned')&d.service_scope.eq('site0')&d.envelope.eq('coupled')&d.radius.eq(.05)]
 fig,ax=plt.subplots(figsize=(3.5,2.45))
 for method,label,marker in [('ProposedSpatial','Task-coupled spatial','o'),('ProposedFixed','Task-coupled fixed','s'),('DCMarketSpatial','DC-market spatial','^')]:
  xs=[];ys=[];los=[];his=[]
  for quote,g in d[d.method.eq(method)].groupby('quote_mwh'):
   values=(g.full_settlement.astype(float)*quote).groupby(g.day).sum().reindex(range(56,121),fill_value=0).to_numpy();samples=values[idx].sum(1)
   xs.append(quote);ys.append(values.sum());lo,hi=np.quantile(samples,[.025,.975]);los.append(lo);his.append(hi)
  line=ax.plot(xs,ys,marker=marker,markersize=3.5,linewidth=1.2,label=label)[0]
  # Fill uses the plotting library's default cycle, without a custom color map.
  ax.fill_between(xs,los,his,alpha=.10)
 ax.set_xscale('log');ax.set_xticks([.01,.05,.1,.25,.5,1.],['.01','.05','.10','.25','.50','1.00']);ax.set(xlabel='External quote (benchmark MWh)',ylabel='Qualified energy (benchmark MWh)');ax.grid(axis='y',alpha=.2)
 ax.legend(frameon=False,fontsize=7.6,loc='upper left');fig.subplots_adjust(left=.19,right=.98,top=.97,bottom=.22);fig.savefig(F/'fig_quote_frontier.pdf');plt.close(fig)
 e=pd.read_csv(R/'meter_trajectory/electrical_metrics.csv');base=e[e.method.eq('measured')].set_index('job_id').conservative_saving_usd
 fig,ax=plt.subplots(figsize=(3.5,2.45))
 for name,label,marker in [('full_job_flat','Equal-energy flat','o'),('last_hour_flat','Last-hour flat','^')]:
  yy=e[e.method.eq(name)].set_index('job_id').conservative_saving_usd.reindex(base.index);ax.scatter(base,yy,label=label,marker=marker,s=18,alpha=.7)
 ax.plot([0,160],[0,160],linestyle='--',linewidth=.8,label='Equal value');ax.set(xlabel='Measured task-age saving (USD)',ylabel='Reconstructed saving (USD)',xlim=(0,160),ylim=(0,160));ax.legend(frameon=False,fontsize=7.5,loc='upper left');ax.grid(alpha=.15)
 fig.subplots_adjust(left=.19,right=.98,top=.97,bottom=.22);fig.savefig(F/'fig_measured_value.pdf');plt.close(fig)
 names=['fig0_framework.pdf','fig_method_detail.pdf','fig_forecast_overlap.pdf','fig_quote_frontier.pdf','fig_measured_value.pdf']
 (F/'manifest.json').write_text(json.dumps(dict(source_sha256=sha(Path(__file__)),bootstrap_sha256=sha(index),scored_sha256=sha(R/'credit_frontier/scored_contracts.csv'),figures={n:sha(F/n) for n in names},diagram_sources='editable reviewed-template PPTX; no font files distributed'),indent=2)+'\n')
 print('Three result plots and two edited PowerPoint diagrams are bound to current inputs.')
if __name__=='__main__':main()
