"""Create compact, immutable publication views of frozen research records."""
from pathlib import Path
import hashlib,json
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/revision_r8/plot_data'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 OUT.mkdir(parents=True,exist_ok=True);records=[]
 specs=[('reports/revision_r7/forecast_plot_values.csv','forecast.csv',None),
 ('results/revision_r4/statistics/paired_intervals.csv','paired.csv',None),
 ('results/revision_r7/robust_reserve/results.csv','joint.csv',['radius','scenario','topology','certified_margin_usd']),
 ('results/revision_r7/robust_reserve/summary.csv','joint_summary.csv',None),
 ('results/revision_r7/meter_design/summary.csv','meter.csv',None)]
 for src,name,cols in specs:
  p=ROOT/src;d=pd.read_csv(p);total=len(d)
  if name=='paired.csv':
   d=d[(d.data_domain=='prepositioned')&(d.service_scope=='site0')&(d.metric=='settled_energy_mwh')&d.control.isin(['ProposedFixed','DCMarketSpatial'])]
  if cols:d=d[cols]
  out=OUT/name;d.to_csv(out,index=False)
  pd.testing.assert_frame_equal(d.reset_index(drop=True),pd.read_csv(out),check_exact=False,rtol=1e-14,atol=1e-14)
  records.append({'source':src,'source_sha256':sha(p),'source_rows':total,'publication_view':str(out.relative_to(ROOT)),'rows':len(d),'sha256':sha(out),'columns':list(d.columns)})
 (OUT/'manifest.json').write_text(json.dumps({'scope':'Lossless column/condition views for publication; original research files unchanged','sources':records},indent=2)+'\n')
 print('Compact plot inputs verified against their original frozen records.')
if __name__=='__main__':main()
