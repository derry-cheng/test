#!/usr/bin/env bash
# R8 publication only. This entrypoint never runs research experiments.
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/tsg-r8-matplotlib}"
PYTHON="${PYTHON:-python3}"
case "${1:-build}" in
 figures)
  "$PYTHON" code/publication/create_diagrams_r8.py
  "$PYTHON" code/publication/render_results_r8.py
  out="$(mktemp -d)"; profile="$(mktemp -d)"
  trap 'rm -rf "$out" "$profile"' EXIT
  libreoffice "-env:UserInstallation=file://$profile" --headless --convert-to pdf --outdir "$out" paper/figures/fig0_framework.pptx paper/figures/fig_method_detail.pptx
  cp "$out/fig0_framework.pdf" "$out/fig_method_detail.pdf" paper/figures/;;
 build)
  PAPER_PYTHON="$PYTHON" bash paper/build.sh
  PAPER_PYTHON="$PYTHON" bash paper/supplement/build.sh
  "$PYTHON" code/publication/audit_manuscript_r8.py;;
 all)
  bash "$0" figures
  bash "$0" build;;
 audit) "$PYTHON" code/publication/audit_manuscript_r8.py;;
 *) echo 'Usage: ./run_publication.sh {figures|build|all|audit}';exit 2;;
esac
