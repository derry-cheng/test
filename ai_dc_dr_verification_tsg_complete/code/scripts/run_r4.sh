#!/usr/bin/env bash
# Current R4 entrypoint. Frozen evidence is retained; use a copy for a fresh run.
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 HIGHS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/code/src${PYTHONPATH:+:$PYTHONPATH}"
PYTHON="${PYTHON:-python3}"
E=experiments/revision_r4
R=reports/revision_r4/logs
mkdir -p "$R"
case "${1:-check}" in
 check)
   "$PYTHON" -m pytest -q code/tests tests | tee "$R/tests_full.log"
   "$PYTHON" code/scripts/verify_r4.py | tee "$R/verification_smoke.log"
   ;;
 verify)
   "$PYTHON" code/scripts/verify_r4.py --all-duals | tee "$R/verification_all_duals.log"
   "$PYTHON" "$E/reconcile_rebuilt_core.py" | tee "$R/cost_reconciliation.log"
   ;;
 frontier)
   "$PYTHON" "$E/credit_frontier.py" all
   "$PYTHON" "$E/canonical_statistics.py"
   "$PYTHON" "$E/paid_risk.py"
   ;;
 prediction)
   "$PYTHON" "$E/forecast_objectives.py"
   "$PYTHON" "$E/posterior_action.py"
   ;;
 meter)
   "$PYTHON" "$E/meter_trajectory.py" all
   ;;
 scale)
   R4_WORKERS=1 "$PYTHON" "$E/scaling_refinement.py"
   "$PYTHON" "$E/energy_floor_refinement.py"
   "$PYTHON" "$E/energy_floor_control.py"
   ;;
 audit)
   "$PYTHON" "$E/reverify_core.py"
   "$PYTHON" "$E/reconcile_rebuilt_core.py"
   ;;
 paper)
   "$PYTHON" paper/generate_revision_assets.py
   PAPER_PYTHON="$PYTHON" BIBTEX="${BIBTEX:-$(command -v bibtex.original || command -v bibtex)}" bash paper/build.sh | tee "$R/paper_build.log"
   bash paper/supplement/build.sh
   ;;
 *) printf '%s\n' 'Usage: ./run_revision.sh {check|verify|frontier|prediction|meter|scale|audit|paper}'; exit 2;;
esac
