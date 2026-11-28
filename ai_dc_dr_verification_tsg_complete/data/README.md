# Data directories and current inputs

[DATA.md](../DATA.md) is the authoritative provenance and unit guide. It describes Slurm runtime conversion, reconstructed GPU energy, label availability, benchmark replication and the separate gate/settlement information policies.

`raw/mit_supercloud/` and `raw/burstgpt/` hold optional restored public CSVs and source notices; large CSVs are excluded from Git. `raw/pglib/` contains the tracked network case. `processed/` retains the historical aggregate tensors and manifests for Exp1–32. Current corrected job manifests and independent scoring records are under `experiments/exp34_independent_verification/results/`; new forecasts and marginal service curves are under Exp38.

From the project root, restore public inputs and verify their recorded byte counts and SHA-256 digests with:

```bash
python code/scripts/download_public_inputs.py
```

For an already restored local dataset, `--check-only` verifies files without downloading. Source calibration requires the two MIT CSVs. Exp37–40 reconstruction consumes the compact corrected records and fixed trajectories described in [experiments/README.md](../experiments/README.md). Exp40 additionally preserves native quadratic generator costs, separate planning/actual active-generation exports and complete AC witnesses. Its public-trace outcomes remain retrospective, with exposure chronology recorded beside the quotation protocol.

Generated result CSVs and NPZ witnesses use the separate lossless mapping in `artifacts/compact_results.json`; restore them with `python code/scripts/restore_compact_artifacts.py`. The current package returns 532 original files to their exact paths. Raw data restoration and generated-result restoration have separate manifests and purposes.
