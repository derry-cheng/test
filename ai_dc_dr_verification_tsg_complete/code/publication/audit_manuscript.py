#!/usr/bin/env python3
"""Check the active editorial build without changing scientific results."""
from __future__ import annotations
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / 'paper'
REPORT = ROOT / 'reports/revision_r6'

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def expand(path: Path, root: Path, seen: set[Path] | None = None) -> str:
    seen = set() if seen is None else seen
    if path in seen:
        raise ValueError(f'Duplicate or recursive input: {path.relative_to(ROOT)}')
    seen.add(path)
    text = re.sub(r'(?m)(?<!\\)%.*$', '', path.read_text(encoding='utf-8'))
    return re.sub(r'\\input\{([^}]+)\}', lambda m: expand(root / (m[1] if m[1].endswith('.tex') else m[1]+'.tex'), root, seen), text)

def inspect_tex(path: Path, root: Path) -> dict:
    text = expand(path, root)
    labels = re.findall(r'\\label\{([^}]+)\}', text)
    refs = re.findall(r'\\(?:eqref|ref)\{([^}]+)\}', text)
    duplicate = [k for k, n in Counter(labels).items() if n > 1]
    missing = sorted(set(refs) - set(labels))
    unreferenced = sorted(set(labels) - set(refs))
    if duplicate or missing or unreferenced:
        raise ValueError(f'{path.name}: duplicate={duplicate}, missing={missing}, unreferenced={unreferenced}')
    citation_groups = re.findall(r'\\cite\{([^}]+)\}', text)
    if any(len(g.split(',')) > 2 for g in citation_groups):
        raise ValueError('A citation group contains more than two references')
    reader = PdfReader(path.with_suffix('.pdf'))
    return dict(pages=len(reader.pages), labels=len(labels), all_labels_referenced=True,
                all_references_resolved=True, duplicate_labels=duplicate,
                figures=len(re.findall(r'\\begin\{figure\*?\}',text)),
                tables=len(re.findall(r'\\begin\{table\*?\}',text)),
                citations=len({k.strip() for g in citation_groups for k in g.split(',')}),
                figure_and_table_captions=len(re.findall(r'\\caption\{',text)))

def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    stats = inspect_tex(PAPER/'main.tex', PAPER)
    supplement = inspect_tex(PAPER/'supplement/supplement.tex', PAPER/'supplement')
    raw = (PAPER/'main.tex').read_text()
    assert r'\documentclass[10pt,journal]{IEEEtran}' in raw
    assert stats['pages'] == 10 and stats['tables'] == 5 and stats['figures'] == 5
    assert 30 <= stats['citations'] <= 35
    abstract = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', raw, re.S).group(1)
    words = len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", abstract))
    assert 150 <= words <= 200
    text = expand(PAPER/'main.tex', PAPER)
    prose = re.sub(r'\\(?:input|includegraphics|label|ref|cite)\{[^}]*\}', '', text)
    forbidden = [p for p in ('ChatGPT', 'Author information pending', 'Supplement', '/mnt/data', '.csv', '.npz', 'R4', 'R5', 'R6') if p in prose]
    assert not forbidden, forbidden
    assert not re.search(r'\b(?:We|we|Rather than|rather than)\b', prose)
    log = (PAPER/'build_revision/compile_pass3.log').read_text()
    assert not re.search(r'Overfull|undefined references|Citation .* undefined', log)
    checked_sources=[]
    for file in sorted((ROOT/'code/publication').glob('*.py')):
        ast.parse(file.read_text(), filename=file.name)
        checked_sources.append(str(file.relative_to(ROOT)))
    source_manifests=[PAPER/'results_manifest.json', REPORT/'result_figure_manifest.json']
    ppt=[]
    for name in ('fig0_framework','fig_method_detail'):
        path=PAPER/'figures'/f'{name}.pptx'
        with ZipFile(path) as z:
            slides=[p for p in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',p)]
            assert len(slides)==1
            xml=z.read(slides[0]).decode()
            assert 'outerShdw' not in xml
            assert '<p:pic>' not in xml  # the two method diagrams remain native editable vectors
        ppt.append({'path':str(path.relative_to(ROOT)), 'sha256':sha(path), 'native_editable_shapes':True, 'explicit_shadow_shapes':False})
    out={'revision':'R6', 'scope':'editorial, visualization and publication validation only',
         'main':{**stats, 'abstract_words':words,'body_font_pt':10,'sha256':sha(PAPER/'main.pdf')},
         'supplement':{**supplement,'sha256':sha(PAPER/'supplement/supplement.pdf')},
         'diagrams':ppt,'syntax_checked_sources':checked_sources,
         'new_numerical_experiments':0,'fresh_full_regression':False,
         'source_manifests':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in source_manifests],
         'manual_review':'reports/revision_r6/visual_review.md',
         'scientific_status_source':'reports/revision_r5/acceptance.json',
         'scientific_submission_ready':False}
    (REPORT/'editorial_audit.json').write_text(json.dumps(out,indent=2)+'\n')
    print(f"Editorial checks passed: {stats['pages']} pages, {words} abstract words, {stats['citations']} references, five figures and five tables.")

if __name__=='__main__':
    main()
