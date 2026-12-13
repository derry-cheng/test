#!/usr/bin/env bash
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
if [[ "${TSG_FROZEN_PUBLICATION:-0}" != "1" ]]; then
  "${PAPER_PYTHON:-python3}" bind_results.py
fi
mkdir -p build
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build supplement.tex > build/compile_pass1.log
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build supplement.tex > build/compile_pass2.log
if grep -E 'undefined references|Overfull' build/compile_pass2.log; then exit 1; fi
cp build/supplement.pdf supplement.pdf
