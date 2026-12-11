#!/usr/bin/env bash
# R5 entrypoint. Run experimental regeneration on a copy to preserve frozen records.
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 HIGHS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/code/src:$PWD/vendor${PYTHONPATH:+:$PYTHONPATH}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/tsg-r5-matplotlib}"
PYTHON="${PYTHON:-python3}"
"$PYTHON" code/scripts/restore_legacy_links.py
E=experiments/revision_r5
case "${1:-check}" in
 check) "$PYTHON" -m pytest tests code/tests -q; "$PYTHON" code/scripts/verify_r5.py;;
 verify) "$PYTHON" code/scripts/verify_r5.py;;
 meter) "$PYTHON" "$E/meter_envelopes.py"; "$PYTHON" "$E/meter_conditioned_credit.py";;
 native) "$PYTHON" "$E/native_qos_control.py";;
 prediction) "$PYTHON" "$E/functional_forecast.py";;
 scale) "$PYTHON" "$E/cut_scaling.py" --variants aggregate_full,network_separated,hull_separated,chordal_separated --workers 2 --output-root definitive_scaling;;
 paper)
  "$PYTHON" paper/generate_r5_assets.py
  mkdir -p paper/figures/export_r5
  libreoffice -env:UserInstallation=file:///tmp/lo_tsg_r5 --headless --convert-to pdf --outdir paper/figures/export_r5 paper/figures/fig0_framework.pptx paper/figures/fig_method_detail.pptx
  cp paper/figures/export_r5/*.pdf paper/figures/
  PAPER_PYTHON="$PYTHON" bash paper/build.sh
  bash paper/supplement/build.sh;;
 *) echo 'Usage: ./run_revision.sh {check|verify|meter|native|prediction|scale|paper}';exit 2;;
esac
