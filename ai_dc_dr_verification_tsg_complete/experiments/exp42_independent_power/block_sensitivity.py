#!/usr/bin/env python3
"""Additional seven-date block sensitivity; no model or calibration refitting."""
from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
P=Path(__file__).resolve().parents[2];O=P/'results/exp42_independent_power'
def main():
 d=pd.read_csv(O/'daily_metrics.csv').query("split=='evaluation'");a=d[d.method.eq('joint_calibrated')].sort_values('date');n=len(a);rng=np.random.default_rng(42031)
 starts=rng.integers(0,n,size=(2000,int(np.ceil(n/7))));ix=((starts[...,None]+np.arange(7))%n).reshape(2000,-1)[:,:n];rows=[]
 def score(f,index,metric):
  count=f.n.to_numpy()[index].sum(1)
  if metric=='nrmse':return np.sqrt(f.sq_sum.to_numpy()[index].sum(1)/(count*8))/(f.truth_sum.to_numpy()[index].sum(1)/(count*8))
  return f[metric].to_numpy()[index].sum(1)/count
 for other in ['last_observation','ridge','extra_trees','mean_calibrated']:
  b=d[d.method.eq(other)].sort_values('date');assert np.array_equal(a.date,b.date)
  for metric in ['nrmse','over_wh','under_wh']:
   delta=score(a,ix,metric)-score(b,ix,metric);obs=(score(a,np.arange(n)[None],metric)-score(b,np.arange(n)[None],metric))[0]
   rows.append(dict(method='joint_calibrated',comparator=other,metric=metric,difference=float(obs),ci95_low=float(np.quantile(delta,.025)),ci95_high=float(np.quantile(delta,.975)),replicates=2000,scheme='circular_seven_date_sensitivity',block_length=7,declared_after_initial_metric_inspection=True))
 pd.DataFrame(rows).to_csv(O/'paired_seven_date_sensitivity.csv',index=False)
 (O/'sensitivity_manifest.json').write_text(json.dumps(dict(source_daily_sha256=hashlib.sha256((O/'daily_metrics.csv').read_bytes()).hexdigest(),code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),no_refitting=True,primary_intervals='paired_date_intervals.csv',scope='Sensitivity to temporal dependence, not a new primary test'),indent=2)+'\n')
 print(pd.DataFrame(rows).query("comparator=='mean_calibrated'").to_string(index=False))
if __name__=='__main__':main()
