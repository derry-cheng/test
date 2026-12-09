#!/usr/bin/env bash
set -euo pipefail
paper_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$paper_dir"
"${PAPER_PYTHON:-python3}" bind_revision_results.py
mkdir -p build_revision
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build_revision main.tex > build_revision/compile_pass1.log
bibtex_command="${BIBTEX:-$(command -v bibtex || command -v bibtex.original)}"
"$bibtex_command" build_revision/main > build_revision/bibtex_pass.log
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build_revision main.tex > build_revision/compile_pass2.log
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build_revision main.tex > build_revision/compile_pass3.log
if rg -q 'undefined references|Citation .* undefined|Overfull' build_revision/compile_pass3.log; then
  rg -n 'undefined references|Citation .* undefined|Overfull' build_revision/compile_pass3.log
  exit 1
fi
cp build_revision/main.pdf main.pdf
"${PAPER_PYTHON:-python3}" record_build.py
