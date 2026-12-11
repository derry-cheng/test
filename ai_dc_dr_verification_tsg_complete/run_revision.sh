#!/usr/bin/env bash
# R6 editorial entrypoint; R5 numerical protocols are retained. Run experimental regeneration on a copy to preserve frozen records.
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 HIGHS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/code/src:$PWD/vendor${PYTHONPATH:+:$PYTHONPATH}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/tsg-r6-matplotlib}"
PYTHON="${PYTHON:-python3}"
if [[ "${1:-check}" != "paper" && "${1:-check}" != "editorial" ]]; then
  "$PYTHON" code/scripts/restore_legacy_links.py
fi
E=experiments/revision_r5
case "${1:-check}" in
 check) "$PYTHON" -m pytest tests code/tests -q; "$PYTHON" code/scripts/verify_r5.py;;
 verify) "$PYTHON" code/scripts/verify_r5.py;;
 meter) "$PYTHON" "$E/meter_envelopes.py"; "$PYTHON" "$E/meter_conditioned_credit.py";;
 native) "$PYTHON" "$E/native_qos_control.py";;
 prediction) "$PYTHON" "$E/functional_forecast.py";;
 scale) "$PYTHON" "$E/cut_scaling.py" --variants aggregate_full,network_separated,hull_separated,chordal_separated --workers 2 --output-root definitive_scaling;;
 paper)
  "$PYTHON" code/publication/create_diagrams.py
  "$PYTHON" code/publication/render_results.py
  mkdir -p paper/build_revision/diagram_export
  lo_profile="$(mktemp -d)"
  trap 'rm -rf "$lo_profile"' EXIT
  libreoffice "-env:UserInstallation=file://$lo_profile" --headless --convert-to pdf --outdir paper/build_revision/diagram_export paper/figures/fig0_framework.pptx paper/figures/fig_method_detail.pptx
  cp paper/build_revision/diagram_export/fig0_framework.pdf paper/figures/
  cp paper/build_revision/diagram_export/fig_method_detail.pdf paper/figures/
  PAPER_PYTHON="$PYTHON" bash paper/build.sh
  PAPER_PYTHON="$PYTHON" bash paper/supplement/build.sh
  "$PYTHON" code/publication/audit_manuscript.py;;
 editorial)
  PAPER_PYTHON="$PYTHON" bash paper/build.sh
  PAPER_PYTHON="$PYTHON" bash paper/supplement/build.sh
  "$PYTHON" code/publication/audit_manuscript.py;;
 *) echo 'Usage: ./run_revision.sh {check|verify|meter|native|prediction|scale|paper|editorial}';exit 2;;
esac
