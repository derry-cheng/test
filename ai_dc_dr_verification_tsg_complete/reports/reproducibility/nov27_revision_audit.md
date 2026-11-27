# November current-revision release audit

Evidence/code integrity: **True**.
Manuscript/source integrity: **True**.
Scientific performance targets met: **False**.

Current Exp33--36 evidence and recursively included manuscript only; legacy448-check audit is not counted.

Passing integrity checks does not establish scientific dominance, prospective generalization, or journal acceptance.

| Check | Domain | Status |
|---|---|---|
| exp33.complete_cells | evidence | pass |
| exp33.unique_global_cells | evidence | pass |
| exp33.metadata_columns | evidence | pass |
| exp33.union_scope | evidence | pass |
| exp33.union_hash | code | pass |
| exp33.feasible_optimal_denominator | evidence | pass |
| exp33.input_hashes | code | pass |
| exp33.recorded_denominators | evidence | pass |
| exp33.frozen_source_hashes | code | pass |
| exp33.fixed_accuracy_domain_certificate | evidence | pass |
| exp34.current_code_hashes | code | pass |
| exp34.manuscript_snapshot_hash | manuscript | warning |
| exp34.protocol_hashes | code | pass |
| exp34.common_source_clock | evidence | pass |
| exp34.causal_label_availability | evidence | pass |
| exp34.curve_interface_hashes | code | pass |
| exp34.same_65_days | evidence | pass |
| exp34.pooled_f1_definition | evidence | pass |
| exp34.identical_paired_outcomes | evidence | pass |
| exp34.block_interval_domain | evidence | pass |
| exp34.saved_dedicated_tests | code | pass |
| science.f1_target | science | fail |
| science.all_metric_dominance | science | fail |
| exp35.complete_domain | evidence | pass |
| exp35.unique_cells | evidence | pass |
| exp35.result_hash | code | pass |
| exp35.source_profiles | code | pass |
| exp35.source_ledgers | code | pass |
| exp35.connected_outage_domain | evidence | pass |
| exp36.planned.fixed_domain | evidence | pass |
| exp36.planned.outcome_denominator | evidence | pass |
| exp36.planned.row_outcomes | evidence | pass |
| exp36.planned.output_hashes | code | pass |
| exp36.planned.input_freeze_hash | code | pass |
| exp36.planned.source_hashes | code | pass |
| exp36.realized.fixed_domain | evidence | pass |
| exp36.realized.outcome_denominator | evidence | pass |
| exp36.realized.row_outcomes | evidence | pass |
| exp36.realized.output_hashes | code | pass |
| exp36.realized.input_freeze_hash | code | pass |
| exp36.realized.source_hashes | code | pass |
| exp36.planned_reactive.fixed_domain | evidence | pass |
| exp36.planned_reactive.outcome_denominator | evidence | pass |
| exp36.planned_reactive.row_outcomes | evidence | pass |
| exp36.planned_reactive.output_hashes | code | pass |
| exp36.planned_reactive.input_freeze_hash | code | pass |
| exp36.planned_reactive.source_hashes | code | pass |
| exp36.realized_reactive.fixed_domain | evidence | pass |
| exp36.realized_reactive.outcome_denominator | evidence | pass |
| exp36.realized_reactive.row_outcomes | evidence | pass |
| exp36.realized_reactive.output_hashes | code | pass |
| exp36.realized_reactive.input_freeze_hash | code | pass |
| exp36.realized_reactive.source_hashes | code | pass |
| paper.recursive_inputs | manuscript | pass |
| paper.unique_labels | manuscript | pass |
| paper.resolved_references | manuscript | pass |
| paper.cited_equations_figures_tables | manuscript | pass |
| paper.figure_captions_labels | manuscript | pass |
| paper.table_captions_labels | manuscript | pass |
| paper.table_count | manuscript | pass |
| paper.citation_count | manuscript | pass |
| paper.citations_exist | manuscript | pass |
| paper.abstract_words | manuscript | pass |
| paper.pdf_page_limit | manuscript | pass |
| paper.figure_assets_exist | manuscript | pass |
| paper.pdf_current_to_inputs | manuscript | pass |
| paper.pdf_current_to_figures | manuscript | pass |
| paper.verification_table_numbers | provenance | pass |
| paper.artifact_generators_and_unit_source | provenance | pass |
| paper.generated_artifact_provenance | provenance | pass |
| tests.explicit_discovery_roots | code | pass |
| tests.saved_regression_result | code | pass |

## Items requiring attention

### exp34.manuscript_snapshot_hash (warning)

[
  {
    "path": "paper/sections/state_calibration.tex",
    "expected": "d4ba7987584da7ba38f270d862d142ac2af3205fe0331ea6821510e4de083485",
    "actual": "954879b7b1554d312a6b8c32270b586b33afbf23edf9cd85d88c9915fca305cf",
    "matches": false
  }
]

### science.f1_target (fail)

0.3746033095579085

### science.all_metric_dominance (fail)

{
  "nrmse": false,
  "mean_false_credit_mwh": false,
  "tail90_false_credit_mwh": false,
  "mean_under_credit_mwh": false,
  "f1": false
}
