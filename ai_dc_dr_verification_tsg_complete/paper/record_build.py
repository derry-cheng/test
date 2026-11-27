#!/usr/bin/env python3
"""Bind the compiled manuscript to its exact source and included graphics."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime, timezone

from pypdf import PdfReader

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent


def record(path: Path) -> dict:
    return {"path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main() -> None:
    inputs: set[Path] = set()
    def visit(path: Path) -> str:
        if path in inputs:
            return ""
        inputs.add(path)
        content = re.sub(r"(?m)(?<!\\)%.*$", "", path.read_text())
        for relative in re.findall(r"\\(?:input|include)\{([^}]+)\}", content):
            child = PAPER / relative
            if child.suffix != ".tex":
                child = child.with_suffix(".tex")
            content += "\n" + visit(child)
        return content
    content = visit(PAPER / "main.tex")
    for relative in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", content):
        path = PAPER / relative
        if not path.suffix:
            path = path.with_suffix(".pdf")
        inputs.add(path)
    for name in ("references.bib", "IEEEtran.cls", "IEEEtran.bst", "build.sh", "record_build.py"):
        inputs.add(PAPER / name)
    pdf = PAPER / "main.pdf"
    reader = PdfReader(str(pdf))
    if len(reader.pages) > 10:
        raise RuntimeError(f"The manuscript has {len(reader.pages)} pages")
    abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", content, re.S).group(1)
    words = len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", abstract))
    citations = {key.strip() for group in re.findall(r"\\cite\{([^}]+)\}", content) for key in group.split(",")}
    if not 150 <= words <= 200 or not 30 <= len(citations) <= 35:
        raise RuntimeError(f"Abstract/reference counts require review: {words}/{len(citations)}")
    def version(command):
        return subprocess.check_output(command, text=True).splitlines()[0]
    manifest = {
        "built_utc": datetime.now(timezone.utc).isoformat(),
        "pdf": {**record(pdf), "pages": len(reader.pages)},
        "inputs": [record(p) for p in sorted(inputs)],
        "toolchain": {"pdflatex": version(["pdflatex", "--version"]),
                      "bibtex": version(["bibtex", "--version"]),
                      "class": "IEEEtran journal 10pt"},
        "abstract_words": words,
        "unique_citations": len(citations),
        "visual_review": "See reports/reproducibility/nov27_visual_review.md for the separate rendered-page inspection."
    }
    (PAPER / "build_manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(f"Saved manuscript: {len(reader.pages)} pages, {words}-word abstract, {len(citations)} references")


if __name__ == "__main__":
    main()
