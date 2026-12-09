# Project organization and lineage

The active implementation, experiment drivers, results, report and manuscript are separated as described in the root README. `revision_20261209` is the only active reporting namespace. Historical `exp*` and earlier `revision_*` directories are retained because frozen plans, measurement comparisons, or original source bindings refer to them. Renaming these dependencies would invalidate stored identities and reproduction commands.

Current experimental entrypoints are indexed in `experiments/revision_20261209/README.md`. Library code belongs to `code/src/aicdr/revision`; only orchestration and output serialization belong to `experiments`. The `paper` build reads results and cannot choose evaluation dates, discard uncommitted offers, or tune a model. Plots read full denominators and tables are regenerated only from complete panels.

Safe cleanup removes Python bytecode, test caches, obsolete process-ID files, and redundant unbound intermediate builds. Original measurements, frozen inputs, task plans, electrical arrays, cost duals, submitted historical evidence and all trial outcomes are preserved. The cleanup report records exact deletions and byte totals. The complete project has a decimal 4 GB hard check in the delivery verifier.
