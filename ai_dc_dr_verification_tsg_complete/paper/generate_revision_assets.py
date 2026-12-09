#!/usr/bin/env python3
"""Rebuild result figures from frozen CSVs and PDF diagrams from editable PPTX.

The PPTX files are the canonical editable diagrams. They retain the original
IEEE-compatible serif typography and module palette. No font files are copied.
"""
from pathlib import Path
import argparse,json,os,subprocess,tempfile,hashlib
os.environ.setdefault('MPLCONFIGDIR',str(Path(tempfile.gettempdir())/'tsg-matplotlib'))
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('pgf')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];F=P/'paper/figures';R=P/'results/revision_20261209'
def main(export_diagrams=False):
 plt.rcParams.update({'font.family':'serif','font.size':9,'pgf.texsystem':'pdflatex','pgf.rcfonts':False,'pgf.preamble':r'\pdfmapfile{=ps2pk35.map}\usepackage{mathptmx}'})
 risk=pd.read_csv(R/'calibration/summary.csv')
 fig,ax=plt.subplots(figsize=(3.5,2.45))
 for row,marker,label in zip(risk.itertuples(),['o','^','s','D'],['Pooled / MSE','Pooled / overlap','Coherent / MSE','Coherent / overlap']):ax.plot(row.mean_excess_kwh,row.pooled_f1,marker=marker,linestyle='none',label=label)
 ax.axvline(risk.mean_budget_kwh.iloc[0],linestyle='--',linewidth=1)
 ax.text(.124,.607,'Calibration budget',rotation=90,fontsize=8)
 ax.set(xlabel='Mean excess credit (kWh/day)',ylabel='Pooled credit overlap',xlim=(.117,.192),ylim=(.603,.629));ax.grid(axis='y',alpha=.2)
 ax.legend(loc='upper center',bbox_to_anchor=(.5,-.30),ncol=2,frameon=False,fontsize=7.5)
 fig.subplots_adjust(left=.18,right=.98,top=.97,bottom=.35);fig.savefig(F/'fig_verification_frontier.pdf');plt.close(fig)
 offers=pd.read_csv(R/'evidence/scored_offers.csv');panel=offers.query("target_jobs == 8 and data_domain == 'prepositioned' and service_scope == 'site0'")
 fig,ax=plt.subplots(figsize=(3.5,2.25))
 for method,label in [('ProposedFixed','Fixed-site contract'),('ProposedSpatial','Spatial contract')]:
  group=panel[panel.method.eq(method)];daily=(group.settled.astype(int)*group.offered_quantity_mwh).groupby(group.day).sum().reindex(range(56,121),fill_value=0)
  ax.step(daily.index,daily.cumsum(),where='post',label=label,linewidth=1.6)
 ax.set(xlabel='Source day',ylabel='Settled response (MWh)',xlim=(56,120),ylim=(0,.23));ax.grid(axis='y',alpha=.2);ax.legend(loc='upper left',frameon=False,fontsize=8)
 fig.subplots_adjust(left=.18,right=.98,top=.96,bottom=.23);fig.savefig(F/'fig_contract_execution.pdf');plt.close(fig)
 # A deterministic display rule; this illustrative case does not select evaluation dates.
 candidates=panel[panel.method.eq('ProposedSpatial') & panel.settled].sort_values(['realized_migrated_jobs','day','regime'],ascending=[False,True,False])
 case=candidates.iloc[0]
 with np.load(P/case.realized_ac_path) as event,np.load(P/case.realized_reference_ac_path) as reference:
  e=event['intact_loads'][:,:9];b=reference['intact_loads'][:,:9]
 hours=np.arange(len(e))*.25;relief=b[:,4]-e[:,4];increase=(e[:,[5,7,8]]-b[:,[5,7,8]]).sum(axis=1)
 fig,ax=plt.subplots(figsize=(3.5,2.25));ax.step(hours,relief,where='post',label='Participant relief',linewidth=1.3);ax.step(hours,increase,where='post',label='Other-site increase',linewidth=1.3);ax.axvspan(0,2,alpha=.12);ax.axhline(0,linestyle=':',linewidth=.7)
 ax.set(xlabel='Time after commitment (h)',ylabel='Demand change (MW)',xlim=(0,len(e)*.25));ax.legend(loc='upper right',frameon=False,fontsize=8);ax.grid(axis='y',alpha=.2)
 fig.subplots_adjust(left=.18,right=.98,top=.96,bottom=.23);fig.savefig(F/'fig_locational_case.pdf');plt.close(fig)
 if export_diagrams:
  with tempfile.TemporaryDirectory(prefix='tsg-slides-') as tmp:
   subprocess.run(['soffice','-env:UserInstallation='+Path(tmp).as_uri()+'/profile','--headless','--convert-to','pdf','--outdir',str(F),str(F/'fig0_framework.pptx'),str(F/'fig_method_detail.pptx')],check=True,capture_output=True,text=True,timeout=90)
 names=['fig0_framework.pdf','fig_method_detail.pdf','fig_verification_frontier.pdf','fig_contract_execution.pdf','fig_locational_case.pdf']
 manifest=dict(canonical_diagrams='Editable PPTX; exported with LibreOffice',result_plots='Matplotlib PGF/PDFLaTeX; Times-compatible embedded Type 1 fonts; ordinary default cycle',case_day=int(case.day),case_regime=case.regime,source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),figures={name:hashlib.sha256((F/name).read_bytes()).hexdigest() for name in names})
 (F/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Rebuilt five manuscript figures.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--export-diagrams',action='store_true');main(p.parse_args().export_diagrams)
