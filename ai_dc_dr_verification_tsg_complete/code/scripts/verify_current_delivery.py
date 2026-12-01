#!/usr/bin/env python3
"""Verify current manuscript, complete evaluation denominators and baseline lineage."""
from __future__ import annotations
import hashlib,json,re,sys
from pathlib import Path
import numpy as np
import pandas as pd
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parents[2]
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    manifest=json.loads((ROOT/'paper/build_manifest.json').read_text())
    assert sha(ROOT/manifest['pdf']['path'])==manifest['pdf']['sha256']
    assert len(PdfReader(ROOT/manifest['pdf']['path']).pages)==manifest['pdf']['pages']<=10
    for entry in manifest['inputs']: assert sha(ROOT/entry['path'])==entry['sha256'],entry['path']
    rm=json.loads((ROOT/'paper/results_manifest.json').read_text())
    for path,digest in rm['source_sha256'].items(): assert sha(ROOT/path)==digest,path
    bound=0
    for name in ('exp45_unified_contract','exp50_matched_mechanisms'):
        df=pd.read_csv(ROOT/'results'/name/'planning_results.csv')
        for row in df[df.trajectory_path.notna()].itertuples():
            p=ROOT/row.trajectory_path
            assert sha(p)==row.trajectory_sha256
            with np.load(p) as z:
                x=np.ascontiguousarray(z['estimated_baseline'])
                assert hashlib.sha256(str((x.shape,x.dtype.str)).encode()+x.tobytes()).hexdigest()==row.baseline_sha256
                typ={'JointSpatial':'Joint','JointFixed':'Joint','MeanOnlySpatial':'Joint','TailOnlySpatial':'Joint','ServiceOnlySpatial':'Joint','PooledSpatial':'Pooled','MeanSpatial':'Mean','CreditSpatial':'Credit','UncalibratedSpatial':'Uncalibrated'}[row.method]
                np.testing.assert_array_equal(z['estimated_baseline'],z['baseline_'+typ])
                assert len(set(z['job_ids'].tolist()))==len(z['job_ids'])
            bound+=1
    panels={}
    for name,expected in [('exp48_unified_ac',308),('exp53_matched_ac',520)]:
        r=ROOT/'results'/name
        s=json.loads((r/'summary.json').read_text());d=pd.read_csv(r/'admitted_offers.csv')
        assert len(d)==expected==s['parents']
        assert d.strict_native_ac_admitted.eq(True).sum()==s['strict_native_ac_admissions']
        assert s['certified_inputs']==s['unique_electrical_inputs']
        assert s['certified_exposure_cells']<=s['declared_exposure_cells']
        assert s['maximum_apparent_loading']<=1+1e-5
        assert s['maximum_nodal_residual_mva']<=1e-5
        assert s['maximum_nonreference_pg_deviation_mw']<=1e-6
        panels[name]={k:s[k] for k in ['parents','unique_electrical_inputs','certified_inputs','strict_native_ac_admissions']}
    seen=set()
    def expand(path):
        if path in seen: return ''
        seen.add(path);text=path.read_text()
        for rel in re.findall(r'\\input\{([^}]+)\}',text): text+='\n'+expand((ROOT/'paper'/rel).with_suffix('.tex'))
        return text
    source=expand(ROOT/'paper/main.tex')
    labels=re.findall(r'\\label\{([^}]+)\}',source);refs=re.findall(r'\\ref\{([^}]+)\}',source)
    assert len(labels)==len(set(labels)), 'Duplicate labels'
    assert not set(refs)-set(labels), 'Undefined cross references'
    for start,end in re.findall(r'\\ref\{([^}]+)\}\)--\(\\ref\{([^}]+)\}',source):
        if start.startswith('eq:') and end.startswith('eq:'):
            i,j=labels.index(start),labels.index(end);refs.extend(labels[i:j+1])
    unused=[x for x in labels if x not in refs]
    assert not unused, 'Objects without body reference: '+str(unused)
    assert not re.search(r'(?i)TODO|TBD|INSERT HERE',source)
    assert 150<=manifest['abstract_words']<=200
    assert 30<=manifest['unique_citations']<=35
    assert source.count('\\begin{table}')+source.count('\\begin{table*}')==5
    size=sum(p.lstat().st_size for p in ROOT.rglob('*') if p.is_file() and not p.is_symlink())
    assert size<4_000_000_000
    record={'manuscript_pages':manifest['pdf']['pages'],'abstract_words':manifest['abstract_words'],'references':manifest['unique_citations'],'baseline_bindings_checked':bound,'panels':panels,'project_file_bytes':size,'all_metric_superiority_established':False,'credit_f1_above_0_9':False,'scientific_review_status':'Substantial revision; remaining scientific targets documented','source_hashes_verified':True}
    out=ROOT/'reports/revision_20261201/current_delivery_verification.json';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2))
if __name__=='__main__':main()
