# Manuscript source and reproducible figures

`main.pdf` is the current ten-page manuscript. `build_manifest.json` binds it to exact LaTeX, graphics and toolchain inputs; `results_manifest.json` binds displayed values to numerical results.

Run from the project directory:

```bash
python paper/generate_revision_assets.py
PAPER_PYTHON=python bash paper/build.sh
python code/scripts/verify_current_delivery.py
```

The two framework diagrams retain editable PowerPoint sources in `figures/`. The generator preserves their geometry, icons, type and color system. Result figures are vector PDF with embedded Times-compatible fonts. Five tables and scalar macros are generated from frozen evaluation outputs. The selected forecast domain and complete matched-condition denominators are recorded explicitly.

The current methodological changes and unresolved scientific targets are documented in `reports/revision_20261201/review_and_actions_zh.md`. Earlier manuscript versions remain in Git history. A ten-page build and numerical verification are publication-readiness checks, not a peer-review acceptance claim.
