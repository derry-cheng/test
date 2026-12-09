# Scientific implementation

The import root is `code/src`. Core recovered scheduling libraries remain byte-identical to their frozen R2 source where required by the planning manifests. New active modules are organized under `aicdr/revision`:

`physical_credit.py` implements the physical baseline/event-meter transport inequality and maximal safe rectangular credit. `grouped_risk.py` implements date-block predictable-risk confidence bounds. `cached_verifier.py` independently reconstructs full AC paths with exact network-matrix reuse. The recovered temporal dispatch, native causal AC, conic relaxation, dual verifier and policy-union modules provide the execution and value certificates.

Run the fresh suite with `PYTHONPATH=code/src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -q code/tests tests`. The active package checker is `code/scripts/verify_current_delivery.py`; passing it certifies file/numerical/document consistency, not outstanding scientific claims. The original legacy runner and documentation are archived under `artifacts/archive/legacy_entrypoints.tar.gz`.
