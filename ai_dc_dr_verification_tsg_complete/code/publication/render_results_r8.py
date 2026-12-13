"""Publication-only figures. Reads frozen records; performs no fitting or optimization."""
from __future__ import annotations
import hashlib,json,os
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];F=ROOT/'paper/figures';O=ROOT/'reports/revision_r8'
os.environ.setdefault('MPLCONFIGDIR','/tmp/tsg-r8-matplotlib')
BLUE='#2E5F91';TEAL='#118377';AMBER='#A57016';GREY='#68798B';GRID='#DCE2E7'
SOURCES=[]
def read(rel):
 p=ROOT/rel;SOURCES.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()});return pd.read_csv(p)
def main():
 import matplotlib
 matplotlib.use('pgf')
 import matplotlib.pyplot as plt
 plt.rcParams.update({'font.family':'serif','font.size':9.2,'pgf.texsystem':'pdflatex','pgf.rcfonts':False,
 'pgf.preamble':r'\pdfmapfile{=ps2pk35.map}\usepackage{mathptmx}',
 'axes.labelsize':9.2,'xtick.labelsize':9,'ytick.labelsize':9,
 'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.75})
 O.mkdir(parents=True,exist_ok=True)
 pts=read('reports/revision_r8/plot_data/forecast.csv')
 assert len(pts)==11
 fig,ax=plt.subplots(figsize=(3.5,3.18))
 for j,p in pts.iterrows():
  col=TEAL if j==0 else GREY
  ax.errorbar(p.f1,j,xerr=[[p.f1-p.lower95],[p.upper95-p.f1]],fmt='D' if j==0 else 'o',
  color=col,ecolor=col,capsize=2,linewidth=1.05,markersize=4.1 if j==0 else 3.1,zorder=3)
 ax.set_yticks(range(11),pts.label.tolist());ax.get_yticklabels()[0].set_fontweight('bold')
 for yy in (5.5,6.5,8.5):ax.axhline(yy,color=GRID,lw=.5,zorder=0)
 ax.set_ylim(10.5,-.6);ax.set_xlim(.28,.78);ax.set_xticks([.3,.45,.6,.75]);ax.set_xlabel(r'Credit overlap $F_1$')
 ax.grid(axis='x',color=GRID,lw=.5);ax.tick_params(axis='y',length=0)
 fig.subplots_adjust(left=.395,right=.985,top=.985,bottom=.16)
 fig.savefig(F/'fig_forecast_overlap.pdf');plt.close(fig)
 pts.to_csv(O/'forecast_plot_values.csv',index=False)
 ci=read('reports/revision_r8/plot_data/paired.csv')
 ci=ci[(ci.data_domain=='prepositioned')&(ci.service_scope=='site0')&(ci.metric=='settled_energy_mwh')]
 fig,ax=plt.subplots(figsize=(3.5,2.52));saved=[]
 for j,(ctrl,label,col,marker) in enumerate([('ProposedFixed','MCC-spatial -- MCC-fixed',BLUE,'s'),('DCMarketSpatial','MCC-spatial -- DC-market',TEAL,'o')]):
  g=ci[ci.control==ctrl].sort_values('quote_mwh');assert len(g)==6
  x=g.quote_mwh.to_numpy();y=g.difference.to_numpy();lo=g.lower95.to_numpy();hi=g.upper95.to_numpy()
  # Offset markers only, preserving every quotation and paired interval.
  ax.errorbar(x*(.965 if j==0 else 1.035),y,yerr=[y-lo,hi-y],color=col,marker=marker,
     markersize=4,capsize=2.3,linewidth=1.2,label=label,zorder=3)
  saved.extend(g.to_dict('records'))
 ax.axhline(0,color=GREY,lw=.85,linestyle='--');ax.set_xscale('log')
 ax.set_xticks([.01,.05,.1,.25,.5,1.],['.01','.05','.10','.25','.50','1.00'])
 ax.set_xlabel('Quotation (benchmark MWh)');ax.set_ylabel(r'Qualified-energy difference (MWh)')
 ax.grid(axis='y',color=GRID,lw=.5)
 ax.legend(frameon=False,fontsize=8.6,loc='upper left',handlelength=1.6,labelspacing=.35)
 fig.subplots_adjust(left=.18,right=.98,top=.98,bottom=.21)
 fig.savefig(F/'fig_quote_frontier.pdf');plt.close(fig)
 pd.DataFrame(saved).to_csv(O/'quote_plot_values.csv',index=False)
 d=read('reports/revision_r8/plot_data/joint.csv').sort_values(['radius','scenario','topology'])
 s=read('reports/revision_r8/plot_data/joint_summary.csv').sort_values('radius')
 assert len(d)==168 and d.groupby('radius').size().eq(56).all()
 fig,ax=plt.subplots(figsize=(3.5,2.47))
 for k,(rad,g) in enumerate(d.groupby('radius')):
  # All records are displayed; the fixed offset separates coincident points only.
  offset=np.tile(np.linspace(-.25,.25,7),8)
  ax.scatter(100*rad+offset,g.certified_margin_usd,s=10,marker='o',facecolors='none',edgecolors=GREY,
     linewidths=.55,alpha=.7,label='Scenario--topology margins' if k==0 else None,zorder=2)
 ax.plot(100*s.radius,s.minimum_margin_usd,color=AMBER,marker='D',markersize=4.3,linewidth=1.6,label='MCC minimum',zorder=4)
 for _,r in s.iterrows():
  ax.text(100*r.radius,2.5,f'{r.minimum_margin_usd:.2f}',ha='center',va='center',color=AMBER,fontsize=8.5,fontweight='bold')
 ax.set_xlim(0,11);ax.set_ylim(0,64);ax.set_xticks([1,5,10]);ax.set_yticks([0,15,30,45,60])
 ax.set_xlabel(r'Task-power radius (\%)');ax.set_ylabel('Certified margin (USD)')
 ax.grid(axis='y',color=GRID,lw=.5)
 lg=ax.legend(frameon=False,loc='upper center',bbox_to_anchor=(.54,1.20),fontsize=8.0,handlelength=1.35,labelspacing=.25)
 for t in lg.get_texts():
  if t.get_text()=='MCC minimum':t.set_fontweight('bold')
 fig.subplots_adjust(left=.17,right=.98,top=.85,bottom=.22)
 fig.savefig(F/'fig_joint_certificate.pdf');plt.close(fig)
 d.to_csv(O/'joint_plot_values.csv',index=False)
 m=read('reports/revision_r8/plot_data/meter.csv')
 fig,ax=plt.subplots(figsize=(3.5,2.5))
 for noise,col,marker in [(.005,BLUE,'s'),(.01,TEAL,'o')]:
  g=m[m.noise_full_scale==noise].sort_values(['selected','ambiguity_fraction'])
  u=g.drop_duplicates(['selected','designed_fraction'])
  ax.plot(u.selected,100*u.designed_fraction,color=col,marker=marker,markersize=4.4,linewidth=1.4,
      label=f'{noise*100:g}\\% full scale',zorder=4)
  level=100*float(g.all_group_samples_fraction.iloc[0]);last=u.iloc[-1]
  ax.plot([float(last.selected),56],[100*float(last.designed_fraction),level],color=col,lw=.9,linestyle='--',zorder=2)
  ax.scatter([56],[level],edgecolors=col,marker=marker,s=28,facecolors='white',linewidths=1.1,zorder=5)
  for _,v in u.iterrows():
   same=g[(g.selected==v.selected)&(g.designed_fraction==v.designed_fraction)]
   label=', '.join(f'{x*100:g}\\%' for x in sorted(same.ambiguity_fraction))
   if noise==.005:ofs=(6,7);align='left'
   else:ofs=(6,-13);align='left'
   ax.annotate(label,(v.selected,100*v.designed_fraction),xytext=ofs,textcoords='offset points',
       ha=align,fontsize=8.7,color=col)
 ax.set_xlim(12,60);ax.set_ylim(90,100);ax.set_xticks([16,28,38,56]);ax.set_yticks([90,92,94,96,98,100])
 ax.set_xlabel('Acquired task-group observations');ax.set_ylabel(r'Certified participant relief (\%)')
 ax.grid(axis='y',color=GRID,lw=.5);ax.legend(loc='lower right',frameon=False,fontsize=8.8,handlelength=1.8)
 fig.subplots_adjust(left=.175,right=.985,top=.985,bottom=.22)
 fig.savefig(F/'fig_meter_resolution.pdf');plt.close(fig)
 m.to_csv(O/'meter_plot_values.csv',index=False)
 names=['fig_forecast_overlap.pdf','fig_quote_frontier.pdf','fig_joint_certificate.pdf','fig_meter_resolution.pdf']
 manifest={'revision':'R8 editorial visualization','new_experiments':0,'source_files':SOURCES,
  'font':'Nimbus Roman / Times-compatible, inherited from manuscript',
  'palette':{'measurement':BLUE,'execution':TEAL,'grid_value':AMBER,'comparison':GREY},
  'figure_files':{n:hashlib.sha256((F/n).read_bytes()).hexdigest() for n in names},
  'display_offsets':'Fixed horizontal offsets separate coincident condition and quotation markers only; CSVs retain original x values.'}
 (O/'result_figure_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 print('R8 result figures rendered from frozen records; no numerical experiment was run.')
if __name__=='__main__':main()
