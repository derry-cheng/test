#!/usr/bin/env bash
# Build the current manuscript from frozen numerical tables and reviewed vector figures.
set -euo pipefail
paper_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$paper_dir"
if [[ "${TSG_FROZEN_PUBLICATION:-0}" != "1" ]]; then
  "${PAPER_PYTHON:-python3}" ../code/publication/update_tables_r8.py
fi
mkdir -p build_revision
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build_revision main.tex > build_revision/compile_pass1.log
bibtex_command="${BIBTEX:-$(command -v bibtex.original || command -v bibtex)}"
"$bibtex_command" build_revision/main > build_revision/bibtex_pass.log
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build_revision main.tex > build_revision/compile_pass2.log
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build_revision main.tex > build_revision/compile_pass3.log
if grep -Eq 'undefined references|Citation .* undefined|Overfull' build_revision/compile_pass3.log; then
  grep -En 'undefined references|Citation .* undefined|Overfull' build_revision/compile_pass3.log
  exit 1
fi
cp build_revision/main.pdf main.pdf
# Publication manifest is written by the R8 audit after both PDFs are verified.
