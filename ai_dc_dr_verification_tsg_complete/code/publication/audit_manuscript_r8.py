#!/usr/bin/env python3
"""Validate publication structure and the unchanged R7 scientific snapshot."""
from __future__ import annotations
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile
import fitz

ROOT=Path(__file__).resolve().parents[2]
PAPER=ROOT/'paper'
REPORT=ROOT/'reports/revision_r8'

def sha(p: Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()

def expand(p: Path,root: Path,seen=None)->str:
    seen=set() if seen is None else seen
    if p in seen:raise ValueError(f'Repeated TeX input: {p}')
    seen.add(p)
    s=re.sub(r'(?m)(?<!\\)%.*$','',p.read_text())
    return re.sub(r'\\input\{([^}]+)\}',lambda m:expand(root/(m[1] if m[1].endswith('.tex') else m[1]+'.tex'),root,seen),s)

def prose(s: str)->str:
    s=re.sub(r'\\begin\{(equation\*?|align\*?|tabular)\}.*?\\end\{\1\}',' ',s,flags=re.S)
    s=re.sub(r'\$.*?\$',' ',s,flags=re.S)
    s=re.sub(r'\\(?:label|ref|eqref|cite|includegraphics)(?:\[[^\]]*\])?\{[^}]*\}',' ',s)
    s=re.sub(r'\\[A-Za-z]+\*?',' ',s)
    return s

def inspect(path:Path,root:Path)->dict:
    s=expand(path,root)
    labels=re.findall(r'\\label\{([^}]+)\}',s)
    refs=re.findall(r'\\(?:eqref|ref)\{([^}]+)\}',s)
    dup=[k for k,n in Counter(labels).items() if n>1]
    missing=sorted(set(refs)-set(labels));unref=sorted(set(labels)-set(refs))
    assert not (dup or missing or unref),(path.name,dup,missing,unref)
    for kind in ('figure','table','equation'):
        for block in re.findall(r'\\begin\{'+kind+r'\*?\}(.*?)\\end\{'+kind+r'\*?\}',s,re.S):
            assert re.search(r'\\label\{',block),(path.name,kind,'unlabeled')
            if kind!='equation':assert r'\caption{' in block,(kind,'uncaptioned')
    cites=re.findall(r'\\cite\{([^}]+)\}',s)
    # Protect conventional abbreviations before splitting prose sentences.
    sentences=s
    for word in ['Fig.','Figs.','Eq.','Eqs.','Sec.','Sect.','et al.','i.e.','e.g.']:
        sentences=sentences.replace(word,word.replace('.','<DOT>'))
    over=[]
    for sentence in re.split(r'(?<=[.!?])\s+',sentences):
        groups=re.findall(r'\\cite\{([^}]+)\}',sentence)
        n=sum(len(g.split(',')) for g in groups)
        if n>2:over.append({'citations':n,'sentence':sentence[-600:]})
    assert not over,over
    pdf=fitz.open(path.with_suffix('.pdf'))
    fonts=Counter()
    for pg in pdf:
        for b in pg.get_text('dict')['blocks']:
            if 'lines' not in b:continue
            for line in b['lines']:
                for sp in line['spans']:
                    if sp['text'].strip():fonts[(sp['font'],round(sp['size'],2))]+=len(sp['text'])
    return {'pages':len(pdf),'labels':len(labels),'all_labels_referenced':True,
            'all_references_resolved':True,'all_citation_sentences_at_most_two':True,
            'figures':len(re.findall(r'\\begin\{figure\*?\}',s)),
            'tables':len(re.findall(r'\\begin\{table\*?\}',s)),
            'references':len(set(k.strip() for g in cites for k in g.split(','))),
            'dominant_pdf_fonts':[{'font':k[0],'size_pt':k[1],'characters':v} for k,v in fonts.most_common(7)],
            'sha256':sha(path.with_suffix('.pdf'))}

def main()->None:
    REPORT.mkdir(exist_ok=True)
    a=inspect(PAPER/'main.tex',PAPER)
    b=inspect(PAPER/'supplement/supplement.tex',PAPER/'supplement')
    s=expand(PAPER/'main.tex',PAPER);raw=(PAPER/'main.tex').read_text()
    assert r'\documentclass[10pt,journal]{IEEEtran}' in raw
    assert a['pages']==10 and a['tables']==5 and a['figures']==5,a
    assert 30<=a['references']<=35
    abst=re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}',raw,re.S)[1]
    words=len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*",abst))
    assert 230<=words<=250,words
    a['abstract_words']=words;a['body_font_pt']=10
    text=prose(s)
    forbidden=[x for x in ('ChatGPT','/mnt/data','.csv','.npz','R7','R8','Supplement','Rather than','rather than') if x in text]
    assert not forbidden,forbidden
    assert not re.search(r'\b(?:We|we)\b',text)
    for name,root in [('main',PAPER),('supplement',PAPER/'supplement')]:
        logs=list((root/'build_revision').glob('compile_pass*.log'))
        if not logs:logs=list((root/'build').glob('*.log'))
        if logs:
            log=sorted(logs)[-1].read_text(errors='replace')
            assert not re.search(r'Overfull|undefined references|Citation .* undefined',log)
    diagrams=[]
    for name in ['fig0_framework','fig_method_detail']:
        p=PAPER/'figures'/f'{name}.pptx'
        with ZipFile(p) as z:
            slides=[q for q in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',q)]
            assert len(slides)==1
            xml=z.read(slides[0]).decode()
            assert '<p:pic>' not in xml and 'outerShdw' not in xml
        diagrams.append({'name':name,'native_editable':True,'shadow_free':True,'sha256':sha(p)})
    baseline=json.loads((REPORT/'scientific_baseline.json').read_text())
    changed=[];missing=[]
    for rec in baseline['files']:
        p=ROOT/rec['path']
        if not p.exists():missing.append(rec['path'])
        elif sha(p)!=rec['sha256']:changed.append(rec['path'])
    assert not changed and not missing,{'changed':changed,'missing':missing}
    checked=[]
    for p in sorted((ROOT/'code/publication').glob('*r8.py')):
        ast.parse(p.read_text());checked.append(str(p.relative_to(ROOT)))
    sections=[]
    for match in re.finditer(r'\\(?:sub)*section\{([^}]+)\}',s):
        nextmatch=re.search(r'\\(?:sub)*section\{',s[match.end():])
        end=match.end()+nextmatch.start() if nextmatch else len(s)
        sections.append({'heading':match[1],'approx_prose_words':len(re.findall(r'\b[A-Za-z]+\b',prose(s[match.end():end])))})
    out={'revision':'R8','scope':'editorial and visualization only','main':a,'supplement':b,
         'diagrams':diagrams,'sections':sections,'new_research_experiments':0,'fresh_full_regression':False,
         'inherited_regression':{'revision':'R7','passed':285,'warnings':5},
         'scientific_integrity':{'checked_files':len(baseline['files']),'changed_files':changed,'missing_files':missing},
         'syntax_checked':checked,'author_identity_confirmed':False,
         'scientific_submission_ready':False,'editorial_checks_passed':True,
         'note':'Scientific acceptance remains governed by the R7 evidence; editorial checks do not constitute journal acceptance.'}
    (REPORT/'editorial_audit.json').write_text(json.dumps(out,indent=2)+'\n')
    print(f"R8 editorial audit: {a['pages']} pages; {words}-word abstract; {a['references']} references; {len(baseline['files'])} scientific files unchanged.")

if __name__=='__main__':main()
