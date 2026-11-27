# Current regression and release checks

The maintained test roots are `tests/` and `code/tests/`. Run from the project
root with one numerical thread:

```bash
env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 HIGHS_NUM_THREADS=1 \
  PYTHONPATH=code/src:vendor python -m pytest -q tests code/tests
```

The combined entry point uses the invoking interpreter, resolves the repository
relative to the script, sets single-thread backend limits, runs both test
directories, and then audits the saved current evidence:

```bash
python code/scripts/run_revision_checks.py
```

The audit can also be run directly without tests or experiment reconstruction:

```bash
PYTHONPATH=code/src:vendor python -m aicdr.revision_release --root .
```

Its code/data/documentation failures and scientific outcome checks remain
separate. Passing the software tests does not imply universal experimental
superiority or certification of every declared contract. Current test counts
belong to the actual run log, not to a fixed historical release total.

## Coverage

The current suites cover corrected integer-minute runtime conversion and
legacy-cache rejection; information-timed calibration and feature exclusion;
issuer-owned declaration canonicalization; nonpreemptive paired replay;
conditional work-curve shapes and future-suffix invariance; original credit,
under-credit, and continuous-overlap F1; finite risk budgets; exact spatial
assignment against independent enumeration; both false-credit disjunction
kinks; full resource reservations; transfer/network constraints; and
procurement caps that cannot use held-out truth to choose a payment.

The eight quote-domain certificates and complete 200-row scheduling index are
saved-evidence checks in the current release audit. Exp36 also provides its
own independent electrical-witness verifier:

```bash
python experiments/exp36_current_ac/verify.py
```

## Historical invariants

`tests/run_tests.py` remains a deterministic regression entry point for the
older aggregate/declaration study:

```bash
PYTHONPATH=code/src:vendor python tests/run_tests.py
```

Retained historical tests identify their input scope. Archive-only cached
checks must explicitly request `allow_legacy=True`; the ordinary workload
loader rejects incompatible schema or runtime-unit markers. An archive test
does not certify old numerical quantities as current Exp33–36 evidence.

### Compact artifact restoration

Large generated CSVs are stored losslessly as `.csv.gz` with both byte hashes
in `artifacts/compact_results.json`. From the project root, run
`python code/scripts/restore_compact_artifacts.py` before direct readers.
The combined revision-check helper and CI restore and verify these files
automatically; all experiment paths and original file contents stay unchanged.
