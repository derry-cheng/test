#!/usr/bin/env python3
"""Verify revision receipts without refitting, rewriting or contacting a network."""
from pathlib import Path
import json,hashlib
P=Path(__file__).resolve().parents[2]
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def load(p):return json.loads((P/p).read_text())
def check(path,digest):
 p=P/path
 if not p.is_file() or sha(p)!=digest:raise AssertionError('File/hash mismatch: '+str(path))
n=0
f=load('results/exp41_certified_recalibration/prediction_freeze.json')
for key,path in [('protocol_sha256','experiments/exp41_certified_recalibration/protocol.json'),('prediction_sha256','results/exp41_certified_recalibration/frozen_predictions.npz'),('fits_sha256','results/exp41_certified_recalibration/fits.json'),('source_code_sha256','experiments/exp41_certified_recalibration/run.py'),('module_sha256','code/src/aicdr/certified_calibration.py')]:check(path,f[key]);n+=1
f=load('results/exp42_independent_power/prediction_freeze.json')
for key,path in [('forecast_sha256','results/exp42_independent_power/frozen_predictions.npz'),('fit_sha256','results/exp42_independent_power/fits_and_selection.json'),('index_sha256','results/exp42_independent_power/window_index.csv'),('source_code_sha256','experiments/exp42_independent_power/run.py'),('time_quality_amendment_sha256','experiments/exp42_independent_power/time_quality_amendment.json')]:check(path,f[key]);n+=1
for name,h in f['raw_sources'].items():check('data/external/surf_lisa_sample/'+name,h);n+=1
f=load('results/exp43_multiday_native_value/all_decisions_frozen.json')
for key,path in [('protocol_sha256','experiments/exp43_multiday_native_value/protocol.json'),('source_sha256','experiments/exp43_multiday_native_value/run.py'),('capacity_csv_sha256','results/exp43_multiday_native_value/all_capacity_bounds.csv'),('offers_csv_sha256','results/exp43_multiday_native_value/all_planned_offers.csv')]:check(path,f[key]);n+=1
for path,h in f['case_freezes'].items():
 check(path,h);n+=1;case=load(path);base=Path(path).parent
 for name,digest in case['trajectory_hashes'].items():check(base/'trajectories'/name,digest);n+=1
 for name,digest in case['capacity_witness_hashes'].items():check(base/name,digest);n+=1
 protocol=load(str(base/'protocol_freeze.json'))
 for name,digest in protocol['source_sha256'].items():check(name,digest);n+=1
for name in ['paper/figures/nov30_artifact_sources.json','paper/build_manifest.json']:
 f=load(name)
 for item in f['inputs']+f.get('outputs',[]):check(item['path'],item['sha256']);n+=1
f=load('paper/build_manifest.json');check(f['pdf']['path'],f['pdf']['sha256']);n+=1
m=load('reports/revision_20261130/storage_migration.json')
for x in m['moves']:
 old=P/x['original'];target=P/x['storage']
 assert old.is_symlink() and old.resolve()==target.resolve()
 assert sum(1 for q in target.rglob('*') if q.is_file())==x['files']
for x in P.rglob('*'):
 if x.is_symlink() and not x.exists():raise AssertionError('Broken symlink: '+str(x))
print(json.dumps(dict(status='pass',sha256_checks=n,result_directory_links=len(m['moves']),paper_pages=f['pdf']['pages'],abstract_words=f['abstract_words'],cited_references=f['unique_citations'],scientific_goals_all_met=False,remote_repository_modified=False),indent=2))
