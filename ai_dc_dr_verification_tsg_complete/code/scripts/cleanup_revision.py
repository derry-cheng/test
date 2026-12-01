#!/usr/bin/env python3
"""Archive retired figure builders and remove regenerable local intermediates.

Scientific input and result directories are never deleted. History remains in Git.
"""
from pathlib import Path
import hashlib,json,shutil,tarfile
ROOT=Path(__file__).resolve().parents[2]
retired=[ROOT/'paper/sections/state_calibration.tex',ROOT/'paper/tables/integrity.tex']
retired += [p for p in (ROOT/'paper/figures').iterdir() if p.is_file() and (p.suffix in ('.mjs','.py','.json','.png'))]
archive=ROOT/'reports/archive/retired_visual_builders_20261201.tar.gz'
records=[]
if retired and not archive.exists():
    archive.parent.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive,'w:gz') as tar:
        for p in retired:
            if p.exists():
                records.append({'path':str(p.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
                tar.add(p,arcname=str(p.relative_to(ROOT)))
    (ROOT/'reports/archive/retired_visual_builders_20261201.json').write_text(json.dumps(records,indent=2)+'\n')
    for p in retired:
        if p.is_file():p.unlink()
for p in list(ROOT.rglob('__pycache__')):
    if p.is_dir() and not p.is_symlink():shutil.rmtree(p)
for name in ('.pytest_cache','paper/build_revision'):
    p=ROOT/name
    if p.is_dir() and not p.is_symlink():shutil.rmtree(p)
print('Archived retired visual builders; retained all scientific inputs and results.')
