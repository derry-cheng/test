#!/usr/bin/env python3
"""Validate the active December-9 research delivery and its evidence bindings.

Research status is separate from computational integrity. A passing package
check does not label unresolved scientific requirements as satisfied.
"""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path
import pandas as pd
from pypdf import PdfReader
P=Path(__file__).resolve().parents[2];R=P/'results/revision_20261209';REPORT=P/'reports/revision_20261209'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def expand(path,seen):
    if path in seen:return ''
    seen.add(path);s=re.sub(r'(?m)(?<!\\)%.*$','',path.read_text())
    return s+'\n'+'\n'.join(expand((P/'paper'/x).with_suffix('.tex'),seen) for x in re.findall(r'\\(?:input|include)\{([^}]+)\}',s))
def require(value,message):
    if not value:raise AssertionError(message)
def main(require_complete_market=False):
    build=read(P/'paper/build_manifest.json');pdf=P/build['pdf']['path']
    require(sha(pdf)==build['pdf']['sha256'],'PDF differs from build manifest')
    pages=len(PdfReader(pdf).pages);require(pages==build['pdf']['pages']<=10,'PDF exceeds page limit')
    for f in build['inputs']:require(sha(P/f['path'])==f['sha256'],'Modified manuscript input: '+f['path'])
    results=read(P/'paper/results_manifest.json')
    for f,h in results['sources'].items():require(sha(P/f)==h,'Modified result source: '+f)
    src=expand(P/'paper/main.tex',set());labels=re.findall(r'\\label\{([^}]+)\}',src);refs=re.findall(r'\\(?:ref|eqref)\{([^}]+)\}',src)
    require(len(labels)==len(set(labels)),'Duplicate labels');require(not(set(refs)-set(labels)),'Undefined references')
    require(not(set(labels)-set(refs)),'Unreferenced objects: '+str(set(labels)-set(refs)))
    figs=len(re.findall(r'\\begin\{figure\*?\}',src));tables=len(re.findall(r'\\begin\{table\*?\}',src))
    require(figs==5 and tables==5,'Unexpected figure/table count')
    require(200<=build['abstract_words']<=250,'Abstract length');require(30<=build['unique_citations']<=35,'Reference count')
    require(not re.search(r'(?i)TODO|TBD|INSERT HERE',src),'Draft instruction residue')
    require(not re.search(r'\\subsection',src.split('\\section{Introduction}',1)[1].split('\\input{sections/system_model}',1)[0]),'Introduction has subsections')
    require('27.9' not in src,'Superseded spatial attribution remains in active manuscript')
    require(build['fonts']['all_embedded'] and not build['fonts']['type_warnings'],'Font embedding or type warning')
    for name in ['fig0_framework.pptx','fig_method_detail.pptx']:require((P/'paper/figures'/name).exists(),'Editable diagram missing')
    checks={}
    for name,path in [('electrical',R/'evidence/audit_summary.json'),('task_binding',R/'task_binding/summary.json')]:
        x=read(path);require(x['error_count']==0,name+' audit failed');checks[name]=x
    conic=read(R/'conic_certificates/summary.json');checks['conic']=conic
    require(conic['unique_load_certificates']==64638 and conic['all_duals_persisted'] and conic['minimum_lower_vs_feasible_slack_usd']>=-2e-5,'Conic cost evidence failed')
    reconcile=read(R/'evidence/fresh_dual_margin_manifest.json');checks['cost_binding']=reconcile
    require(reconcile['comparisons']==852 and reconcile['all_settled_margins_positive'] and reconcile['largest_net_margin_difference_usd']<=reconcile['comparison_tolerance_usd'],'Fresh cost reconciliation failed')
    fit=read(R/'calibration/run_manifest.json');require(fit['fit_count']==260 and fit['maximum_future_label_violation_seconds']<=0,'Calibration timing failed')
    require(len(pd.read_csv(R/'calibration/daily_metrics.csv'))==260,'Incomplete prediction population')
    met=read(R/'metering/manifest.json');checks['metering']=met
    require(met['identity_mismatches']==0 and met['complete_node_jobs']==278 and met['complete_gpu_jobs']==28,'Same-job metering failed')
    core=pd.read_csv(R/'evidence/scored_offers.csv');require(len(core)==3538,'Changed core denominator')
    require(core.commit_pre.sum()==1110 and core.settled.sum()==671,'Core contract totals changed')
    extra=R/'market_closure/scored_offers.csv';complete=extra.exists() and len(pd.read_csv(extra))==520
    require(complete==results['market_panel_complete'],'Market status differs from paper binding')
    if require_complete_market:require(complete,'Matched market panel is incomplete')
    if complete:
        ma=read(R/'market_audit/summary.json')
        require(ma['offers']==520 and ma['all_checks_pass'] and ma['maximum_reference_event_boundary_difference_mw']<=1e-10,'Strengthened market electrical audit failed')
        require(checks['task_binding']['include_market'] and checks['task_binding']['offers']==3928,'Final combined task audit missing')
        x=pd.read_csv(extra);require(x.groupby(['data_domain','service_scope']).size().eq(130).all(),'Unbalanced supplementary panel')
        require(not x.duplicated(['day','regime','data_domain','service_scope','method']).any(),'Duplicate market condition')
        require(not (P/'paper/tables/execution.tex').read_text().count('--'),'Missing main-table result')
    tests=(REPORT/'tests_full.log').read_text();require('238 passed' in tests,'Fresh full test record missing')
    checkpaths=['paper/main.pdf','paper/build_manifest.json','paper/results_manifest.json','reports/revision_20261209/tests_full.log']
    size=sum(f.stat().st_size for f in P.rglob('*') if f.is_file() and not f.is_symlink());require(size<4_000_000_000,'Project exceeds 4 GB')
    require(not any(f.suffix.lower() in ('.ttf','.otf','.pfb','.woff','.woff2') for f in P.rglob('*') if f.is_file()),'Font files must not be distributed')
    record=dict(integrity_pass=True,pages=pages,abstract_words=build['abstract_words'],references=build['unique_citations'],figures=figs,tables=tables,fresh_tests_passed=238,core_offers=3538,core_commitments=1110,core_settlements=671,supplementary_market_complete=complete,complete_market_comparator_offers=520 if complete else 0,project_file_bytes=size,all_object_references_resolved=True,source_hashes_verified=True,files={f:sha(P/f) for f in checkpaths},scientific_status=dict(all_metric_superiority_established=False,forecast_f1_above_0_9=False,forecast_out_of_sample_budget_compliance=False,facility_counterfactual_measurements_complete=False,author_information_confirmed=False,submission_ready=False),review_scope='Passing file, algebra, numerical and document integrity checks is distinct from scientific acceptance')
    (REPORT/'current_delivery_verification.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--require-complete-market',action='store_true');main(a.parse_args().require_complete_market)
