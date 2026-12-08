> Recovered December 8 draft components are in [revisions/revision_20261208](revisions/revision_20261208/README.md). The historical PDF and source below remain unchanged.

# Historical manuscript source and reproducible figures

## Status after the December 3 checkpoint submission

`main.pdf`, the LaTeX sources, figures and existing build/result manifests in this directory remain the December 1 version. The revised PDF/source reported during the later working session was not recoverable for this submission. This directory must not be treated as an updated or submission-ready December 3 manuscript.

The historical 27.9% admitted-energy difference has been superseded as evidence of spatial flexibility. The recovered witness summary validates fixed-site assignments for all 34 admitted spatial schedules, each with zero migrations. See `../results/revision_20261203/restricted_witness/summary.json` and `../reports/revision_20261203/README.md`.

## Rebuild the historical version only

The existing `build_manifest.json` binds the historical PDF to its exact inputs, and `results_manifest.json` binds its displayed values. From the project directory:

```bash
python paper/generate_revision_assets.py
PAPER_PYTHON=python bash paper/build.sh
python code/scripts/verify_current_delivery.py
```

These commands rebuild/check the historical result domain; they do not incorporate the newly preserved score tables or complete the missing temporal AC validation. Editable PowerPoint diagram sources and vector result figures remain preserved. A future manuscript update requires the missing sources, complete numerical certificates and consistent result bindings documented in the new submission manifest.
