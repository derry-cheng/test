#!/usr/bin/env python3
"""Create full and review-focused deliveries without font files or caches."""
from __future__ import annotations
import argparse,difflib,hashlib,json,shutil,tarfile,time,zipfile
from pathlib import Path
P=Path(__file__).resolve().parents[2];REPORT=P/'reports/revision_20261209'
SKIP={'.git','__pycache__','.pytest_cache','.mypy_cache','build','build_revision'}
FONT={'.ttf','.otf','.pfb','.woff','.woff2'}
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def eligible(f):return f.is_file() and not f.is_symlink() and not any(x in SKIP for x in f.relative_to(P).parts) and f.suffix.lower() not in FONT|{'.pyc','.pid'}
def main(destination,source_archive=None):
 out=Path(destination).resolve()
 if out==P or P in out.parents:raise ValueError('Delivery output must be outside the project')
 out.mkdir(parents=True,exist_ok=True)
 check=json.loads((REPORT/'current_delivery_verification.json').read_text())
 if not(check['integrity_pass'] and check['supplementary_market_complete']):raise ValueError('Complete validated package required')
 files=[f for f in sorted(P.rglob('*')) if eligible(f)];size=sum(f.stat().st_size for f in files)
 if size>=4_000_000_000:raise ValueError('Project exceeds 4 GB')
 record=dict(revision='20261209',recovered_source_commit='37fedbb499c7d79fc86326c2c41a2b064549d008',file_count=len(files),uncompressed_project_bytes=size,created_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),files={str(f.relative_to(P)):dict(bytes=f.stat().st_size,sha256=sha(f)) for f in files})
 manifest=out/'file_manifest.json';manifest.write_text(json.dumps(record,indent=2)+'\n')
 shutil.copy2(P/'paper/main.pdf',out/'TSG_revised_manuscript_20261209.pdf')
 shutil.copy2(REPORT/'revision_response_zh.md',out/'TSG_revision_response_20261209.md')
 print('Manifest and standalone manuscript/report written',flush=True)
 review=out/'TSG_revision_review_bundle_20261209.zip'
 def small(f):
  r=f.relative_to(P);s=str(r)
  if r.parts[0] in ('code','tests','paper'):return True
  if s.startswith(('experiments/revision_20261209/','reports/revision_20261209/')):return True
  if len(r.parts)==1:return True
  if s.startswith('results/revision_20261209/') and f.suffix in ('.csv','.json') and f.stat().st_size<8_000_000:return True
  return False
 with zipfile.ZipFile(review,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for f in files:
   if small(f):z.write(f,arcname=str(Path(P.name)/f.relative_to(P)))
  z.writestr('REVIEW_BUNDLE_SCOPE.txt','This is the manuscript/source/report/summary review bundle. Full raw measurements, immutable task plans and large electrical/dual arrays are in TSG_complete_project_20261209.zip. Use the complete bundle for full numerical reproduction.\n')
  z.write(manifest,arcname='complete_project_file_manifest.json')
 shutil.copy2(P/'paper/main.pdf',out/'TSG_revised_manuscript_20261209.pdf')
 shutil.copy2(REPORT/'revision_response_zh.md',out/'TSG_revision_response_20261209.md')
 print('Review bundle written',flush=True)
 full=out/'TSG_complete_project_20261209.zip'
 with zipfile.ZipFile(full,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
  for index,f in enumerate(files,1):
   # Avoid spending CPU recompressing already compressed scientific arrays.
   compression=zipfile.ZIP_STORED if f.suffix.lower() in {'.npz','.parquet','.gz','.zip','.png','.jpg','.jpeg','.pdf','.pptx'} else zipfile.ZIP_DEFLATED
   z.write(f,arcname=str(Path(P.name)/f.relative_to(P)),compress_type=compression,compresslevel=1 if compression==zipfile.ZIP_DEFLATED else None)
   if index%2000==0:print(f'Full archive {index}/{len(files)} files',flush=True)
  z.write(manifest,arcname=str(Path(P.name)/'delivery_file_manifest.json'))
 print('Full archive written',flush=True)
 if source_archive:
  originals={}
  with tarfile.open(source_archive,'r:gz') as t:
   for m in t:
    if m.isfile() and m.size<2_000_000 and Path(m.name).suffix in ('.py','.sh','.tex','.bib','.md'):
     try:originals[m.name]=t.extractfile(m).read().decode('utf-8')
     except UnicodeError:pass
  diffs=[]
  for f in files:
   if f.suffix not in ('.py','.sh','.tex','.bib','.md') or not small(f):continue
   rel=str(Path(P.name)/f.relative_to(P));new=f.read_text();old=originals.get(rel,'')
   if new!=old:diffs.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+rel if rel in originals else '/dev/null',tofile='b/'+rel))
  (out/'TSG_source_changes_20261209.patch').write_text(''.join(diffs))
 outputs={p.name:dict(bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(out.iterdir()) if p.is_file() and p.name!='delivery_summary.json'}
 summary=dict(project_bytes=size,project_files=len(files),outputs=outputs,scientific_status=check['scientific_status'],remote_repository_updated=False)
 (out/'delivery_summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--destination',required=True);a.add_argument('--source-archive');x=a.parse_args();main(x.destination,x.source_archive)
