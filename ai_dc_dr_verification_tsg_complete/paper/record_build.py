#!/usr/bin/env python3
"""Bind the compiled manuscript to its exact source and included graphics."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import shutil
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
    for name in ("references.bib", "IEEEtran.cls", "IEEEtran.bst", "build.sh", "record_build.py", "results_manifest.json"):
        inputs.add(PAPER / name)
    inputs.update((ROOT / "code/publication").glob("*.py"))
    inputs.update((PAPER / "figures").glob("fig0_framework.pptx"))
    inputs.update((PAPER / "figures").glob("fig_method_detail.pptx"))
    pdf = PAPER / "main.pdf"
    reader = PdfReader(str(pdf))
    if len(reader.pages) != 10:
        raise RuntimeError(f"The manuscript has {len(reader.pages)} pages")
    abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", content, re.S).group(1)
    words = len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", abstract))
    citations = {key.strip() for group in re.findall(r"\\cite\{([^}]+)\}", content) for key in group.split(",")}
    if not 200 <= words <= 250 or not 30 <= len(citations) <= 35:
        raise RuntimeError(f"Abstract/reference counts require review: {words}/{len(citations)}")
    def version(command):
        return subprocess.check_output(command, text=True, stderr=subprocess.STDOUT).splitlines()[0]
    font_process = subprocess.run(["pdffonts", str(pdf)], text=True,
                                  capture_output=True, check=True)
    font_rows = [line.split() for line in font_process.stdout.splitlines()[2:] if line.strip()]
    all_fonts_embedded = bool(font_rows) and all(row[-5] == "yes" for row in font_rows)
    if not all_fonts_embedded or font_process.stderr.strip():
        raise RuntimeError("PDF font embedding/type validation failed: " + font_process.stderr.strip())
    external_fonts = []
    for name in ("ps2pk35.map", "utmr8a.pfb", "utmb8a.pfb", "utmri8a.pfb", "utmbi8a.pfb"):
        resolved = Path(subprocess.check_output(["kpsewhich", name], text=True).strip())
        external_fonts.append({"name": name, "resolved_path": str(resolved),
            "sha256": hashlib.sha256(resolved.read_bytes()).hexdigest()})
    manifest = {
        "revision": "R7 research revision with independently replayed numerical evidence",
        "built_utc": datetime.now(timezone.utc).isoformat(),
        "pdf": {**record(pdf), "pages": len(reader.pages)},
        "inputs": [record(p) for p in sorted(inputs)],
        "toolchain": {"pdflatex": version(["pdflatex", "--version"]),
                      "bibtex": version([shutil.which("bibtex") or shutil.which("bibtex.original"), "--version"]),
                      "pdftoppm": version(["pdftoppm", "-v"]),
                      "result_figure_backend": "Matplotlib PGF/PDFLaTeX and editable PowerPoint diagrams exported to PDF; embedded Times-compatible Type 1 fonts",
                      "class": "IEEEtran journal 10pt"},
        "fonts": {"all_embedded": all_fonts_embedded,
                  "font_count": len(font_rows),
                  "type_warnings": font_process.stderr.strip(),
                  "font_names": [row[0] for row in font_rows],
                  "external_font_dependencies": external_fonts},
        "abstract_words": words,
        "unique_citations": len(citations),
        "visual_review": "See reports/revision_r7/visual_review.md for the separate rendered-page inspection."
    }
    (PAPER / "build_manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(f"Saved manuscript: {len(reader.pages)} pages, {words}-word abstract, {len(citations)} references")


if __name__ == "__main__":
    main()
