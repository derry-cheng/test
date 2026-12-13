#!/usr/bin/env bash
# Retained R7 research protocols and the R8 publication-only entrypoint.
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 HIGHS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/code/src:$PWD/vendor:$PWD/experiments/revision_r5:$PWD/experiments/revision_r4${PYTHONPATH:+:$PYTHONPATH}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/tsg-r7-matplotlib}"
PYTHON="${PYTHON:-python3}"
E=experiments/revision_r7
case "${1:-verify}" in
 check)
  "$PYTHON" code/scripts/restore_legacy_links.py
  "$PYTHON" -m pytest tests code/tests -q
  "$PYTHON" code/scripts/verify_r7.py;;
 verify) "$PYTHON" code/scripts/verify_r7.py;;
 meter) "$PYTHON" "$E/meter_design.py";;
 joint) "$PYTHON" "$E/robust_reserve.py"; "$PYTHON" "$E/verify_joint.py";;
 prediction) "$PYTHON" "$E/fractional_forecast.py";;
 accounting) "$PYTHON" "$E/commitment_accounting.py";;
 scale)
  "$PYTHON" "$E/cut_scaling.py" --variants network_separated,enumerated,enumerated_hull --workers 2 --output-root scaling
  "$PYTHON" "$E/cut_scaling.py" --variants enumerated_slice --workers 1 --output-root scaling_slice;;
 measured) "$PYTHON" "$E/measured_replay.py" electrical;;
 legacy-verify) "$PYTHON" code/scripts/restore_legacy_links.py; "$PYTHON" code/scripts/verify_r5.py;;
 paper) bash run_publication.sh all;;
 editorial) bash run_publication.sh build;;
 *) echo 'Usage: ./run_revision.sh {verify|check|meter|joint|prediction|accounting|scale|measured|legacy-verify|paper|editorial}';exit 2;;
esac
