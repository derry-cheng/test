#!/usr/bin/env bash
# Active reproducibility entrypoint. Numerical threads stay at one.
set -euo pipefail
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 HIGHS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/code/src${PYTHONPATH:+:$PYTHONPATH}"
PYTHON="${PYTHON:-python3}"
E=experiments/revision_20261209
mkdir -p reports/revision_20261209
case "${1:-check}" in
 check)
   "$PYTHON" -m pytest -q code/tests tests | tee reports/revision_20261209/tests_full.log
   "$PYTHON" code/scripts/verify_current_delivery.py --require-complete-market
   ;;
 audit)
   "$PYTHON" "$E/audit_evidence.py" | tee reports/revision_20261209/evidence_audit.log
   "$PYTHON" "$E/conic_audit.py" | tee reports/revision_20261209/conic_audit.log
   "$PYTHON" "$E/reconcile_certified_costs.py"
   "$PYTHON" "$E/audit_market_extension.py" | tee reports/revision_20261209/market_audit.log
   "$PYTHON" "$E/task_binding_audit.py" --include-market | tee reports/revision_20261209/task_binding.log
   "$PYTHON" "$E/paired_statistics.py"
   "$0" paper
   ;;
 recompute)
   "$PYTHON" "$E/credit_calibration.py" | tee reports/revision_20261209/credit_calibration.log
   "$PYTHON" "$E/measured_jobs.py" | tee reports/revision_20261209/measured_jobs.log
   "$PYTHON" "$E/check_grouped_coverage.py" | tee reports/revision_20261209/coverage.log
   "$0" audit
   ;;
 market)
   "$PYTHON" "$E/matched_market.py" --workers 2 | tee -a reports/revision_20261209/matched_market.log
   "$PYTHON" "$E/close_market_witnesses.py" freeze
   "$PYTHON" "$E/close_market_witnesses.py" score
   "$0" audit
   ;;
 paper)
   "$PYTHON" paper/generate_revision_assets.py --export-diagrams
   PAPER_PYTHON="$PYTHON" bash paper/build.sh | tee reports/revision_20261209/paper_build.log
   "$PYTHON" code/scripts/verify_current_delivery.py --require-complete-market
   ;;
 *) printf '%s\n' 'Usage: ./run_revision.sh {check|audit|recompute|market|paper}' 'check: tests and frozen-package validation' 'audit: independent task, AC, dual and settlement re-evaluation' 'recompute: rolling calibration, complete-job metering, coverage, then audit' 'market: resume frozen matched DC controls with two single-thread workers' 'paper: rebuild figures and the manuscript from stored complete results'; exit 2;;
esac
