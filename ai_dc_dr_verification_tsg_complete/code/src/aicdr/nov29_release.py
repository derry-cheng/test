"""Read-only final release audit of retained Exp33--40 evidence.

Historical source snapshots are accepted only through an exact path/hash map.
Current tests, current manuscript numbers, and scientific performance are
separate checks; a retrospective artifact capture is never preregistration.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

import numpy as np
import pandas as pd

from .revision_release import ReleaseAudit, json_safe, read_json, sha256, true_values


def test_source_hashes(root: Path) -> dict[str, str]:
    """Bind a real pytest execution to the complete current Python sources."""
    names = set()
    for folder in ("code/src", "code/scripts", "tests", "code/tests"):
        names.update(p for p in (root / folder).rglob("*.py") if "__pycache__" not in p.parts)
    for experiment in range(33, 41):
        for folder in (root / "experiments").glob(f"exp{experiment}_*"):
            names.update(p for p in folder.rglob("*.py") if "diagnostics" not in p.parts)
    return {str(p.relative_to(root)): sha256(p) for p in sorted(names)}


def verification_table_checks(root: Path, table: str, specifications: list[dict]) -> list[dict]:
    """Compare every published numeric row to its exact method/split source."""
    rows = []
    number = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
    for line in table.splitlines():
        if "&" not in line:
            continue
        cells = line.split("&")
        # Only a numeric second column identifies a result, never a group title.
        second = re.sub(r"\\textbf\{([^}]*)\}", r"\1", cells[1]).strip()
        if not re.match(r"^" + number, second):
            continue
        values = []
        for cell in cells[1:]:
            cell = re.sub(r"\\textbf\{([^}]*)\}", r"\1", cell).strip()
            match = re.match(r"^" + number, cell)
            values.append(float(match.group()) if match else np.nan)
        rows.append((re.sub(r"\s+", "", cells[0]), values))
    checks = [dict(kind="row_count", matches=len(rows) == len(specifications) and bool(rows),
                   actual=len(rows), expected=len(specifications))]
    for index, specification in enumerate(specifications):
        record: dict[str, Any] = dict(kind="numeric_row", row=index, **specification)
        try:
            source = (root / specification["csv"]).resolve()
            source.relative_to(root.resolve())
            data = pd.read_csv(source)
            selected = data[(data.method == specification["method"]) &
                            (data.split == specification["split"])]
            if len(selected) != 1:
                raise ValueError(f"Expected one method/split record, found {len(selected)}")
            columns, factors = specification["columns"], specification["factors"]
            if len(columns) != len(factors):
                raise ValueError("Column/factor dimensions disagree")
            expected = np.round(selected.iloc[0][columns].to_numpy(float) *
                                np.asarray(factors, float), int(specification["decimals"]))
            actual_label, actual = rows[index] if index < len(rows) else (None, [])
            label_ok = actual_label == re.sub(r"\s+", "", specification["label"])
            numbers_ok = len(actual) == len(expected) and np.allclose(actual, expected, atol=1e-12, rtol=0)
            record.update(actual_label=actual_label, actual=actual, expected=expected.tolist(),
                          csv_sha256=sha256(source), label_matches=label_ok,
                          matches=bool(label_ok and numbers_ok))
        except Exception as error:
            record.update(matches=False, error=str(error))
        checks.append(record)
    return checks


def tex_label(value: str) -> str:
    # The figure metadata can retain a Python-escaped TeX backslash. Collapse
    # that representation only; scientific labels and bold markup still match.
    while "\\\\" in value:
        value = value.replace("\\\\", "\\")
    return re.sub(r"\s+", "", value)


def tex_cells(table: str, label: str) -> list[str]:
    rows = [line.split("&")[1:] for line in table.splitlines()
            if "&" in line and tex_label(line.split("&")[0]) == tex_label(label)]
    if len(rows) != 1:
        raise ValueError(f"Expected one published row for {label!r}, found {len(rows)}")
    result = []
    for cell in rows[0]:
        cell = re.sub(r"\\\\\s*$", "", cell.strip()).strip()
        multi = re.fullmatch(r"\\multicolumn\{\d+\}\{[^}]*\}\{([^}]*)\}", cell)
        if multi:
            cell = multi.group(1)
        cell = re.sub(r"\\textbf\{([^}]*)\}", r"\1", cell).strip().strip("$")
        result.append(cell)
    return result


def selected_rows(root: Path, spec: dict) -> pd.DataFrame:
    frame = pd.read_csv(root / spec["csv"])
    for key, value in spec.get("filters", {}).items():
        frame = frame[frame[key] == value]
    return frame


def result_labels(table: str) -> list[str]:
    """Inventory numeric/count result rows, including rows absent from metadata."""
    labels = []
    for line in table.splitlines():
        if "&" not in line:
            continue
        cells = line.split("&")
        value = re.sub(r"\\textbf\{([^}]*)\}", r"\1", cells[1]).strip().lstrip("$")
        if re.match(r"[-+]?(?:\d|\.\d)", value):
            labels.append(tex_label(cells[0]))
    return labels


def declared_numeric_table_checks(root: Path, table: str, specifications: list[dict]) -> list[dict]:
    checks = []
    for spec in specifications:
        record = dict(label=spec["label"], csv=spec["csv"], filters=spec.get("filters", {}))
        try:
            source = selected_rows(root, spec)
            if len(source) != 1:
                raise ValueError(f"Expected one source row, found {len(source)}")
            if len(spec["columns"]) != len(spec["factors"]):
                raise ValueError("Column/factor dimensions disagree")
            actual = tex_cells(table, spec["label"])
            expected = []
            for column, factor in zip(spec["columns"], spec["factors"]):
                value = source.iloc[0][column]
                mapping = spec.get("value_maps", {}).get(column)
                expected.append(mapping[str(value).lower()] if mapping else round(float(value)*factor, spec["decimals"]))
            matches = len(actual) == len(expected)
            if matches:
                for shown, value in zip(actual, expected):
                    matches &= shown == value if isinstance(value, str) else np.isclose(float(shown), value, atol=1e-12, rtol=0)
            record.update(matches=bool(matches), actual=actual, expected=expected)
        except Exception as error:
            record.update(matches=False, error=str(error))
        checks.append(record)
    return checks


def native_value_checks(ledger: pd.DataFrame, values: pd.DataFrame) -> list[dict]:
    """Recompute every commercial margin on the complete fixed-topology domain."""
    checks = []
    outages = {-1, 1, 2, 4, 5, 7, 8}
    for row in ledger.itertuples():
        part = values[values.quotation_key.eq(row.suite + "__" + row.method)]
        domain_ok = (len(part) == 7 and set(part.outage) == outages and
                     part.scenario.eq(0).all() and part.horizon_slots.eq(108).all() and
                     true_values(part.all_slots_certified).all())
        minimum_saving = float(part.native_ac_saving_usd.min())
        margin = minimum_saving - row.resource_cost_usd - row.realized_payment_usd
        paid = min(row.service_commitment_mwh, row.realized_closed_credit_mwh)
        planned_ac = bool(row.planned_complete_admission)
        planned_dc = planned_ac and row.planned_native_minimum_margin_usd > 1e-8
        actual_other = (bool(row.realized_resources_pass) and bool(row.realized_verification_pass)
                        and bool(row.realized_delivery_pass) and row.realized_operator_net_usd >= -1e-8)
        expected_ac = planned_ac and actual_other and domain_ok and margin > 1e-8
        expected_dc = planned_dc and actual_other and row.realized_native_dc_margin_usd > 1e-8
        good = (domain_ok and np.isclose(margin, row.realized_ac_minimum_margin_usd, atol=1e-10, rtol=0)
                and np.isclose(minimum_saving, row.realized_ac_minimum_saving_usd, atol=1e-10, rtol=0)
                and np.isclose(paid, row.realized_paid_quantity_mwh, atol=1e-10, rtol=0)
                and np.isclose(row.price_per_mwh_usd * paid, row.realized_payment_usd, atol=1e-10, rtol=0)
                and bool(row.planned_native_dc_complete_admission) == planned_dc
                and bool(row.planned_ac_complete_admission) == planned_ac
                and bool(row.strict_native_dc_admitted) == expected_dc
                and bool(row.strict_native_ac_admitted) == expected_ac)
        checks.append(dict(suite=row.suite, cell=row.cell, topologies=len(part), domain_complete=bool(domain_ok),
                           minimum_saving_usd=minimum_saving, payment_usd=float(row.realized_payment_usd),
                           minimum_margin_usd=margin, strict_native_dc=bool(expected_dc),
                           strict_native_ac=bool(expected_ac), matches=bool(good)))
    return checks


class Nov29ReleaseAudit(ReleaseAudit):
    def record(self, key: str, category: str, ok: bool | None, observed: Any,
               expected: Any = None, required: bool = True) -> None:
        if key in {"science.f1_target", "science.all_metric_dominance", "exp34.saved_dedicated_tests"}:
            key, category, required = "historical." + key, "historical", False
        super().record(key, category, ok, observed, expected, required)

    def compare_hashes(self, mapping: dict, base: Path | None = None) -> list[dict]:
        manifest_path = self.path("reports/reproducibility/source_snapshots/manifest.json")
        manifest = read_json(manifest_path) if manifest_path.is_file() else {}
        snapshots = manifest.get("files", [])
        records = []
        for name, expected in mapping.items():
            path = ((base or self.root) / name).resolve()
            try:
                relative = str(path.relative_to(self.root))
            except ValueError:
                records.append(dict(path=str(path), expected=expected, actual=None,
                                    current_matches=False, matches=False, source_kind="outside_project"))
                continue
            actual = sha256(path) if path.is_file() else None
            if actual is not None:
                self.sources[relative] = actual
            record = dict(path=relative, expected=expected, actual=actual,
                          current_matches=actual == expected, matches=actual == expected,
                          source_kind="current")
            if actual != expected:
                matches = [entry for entry in snapshots if entry.get("original_path") == relative
                           and entry.get("sha256") == expected]
                if len(matches) == 1:
                    entry = matches[0]
                    frozen = (self.root / entry["frozen_path"]).resolve()
                    try:
                        frozen.relative_to(self.root / "reports/reproducibility/source_snapshots")
                    except ValueError:
                        frozen = None
                    frozen_actual = sha256(frozen) if frozen and frozen.is_file() else None
                    record.update(frozen_path=entry["frozen_path"], frozen_actual=frozen_actual,
                                  source_commit=entry.get("source_commit"))
                    if frozen_actual == expected:
                        record.update(matches=True, source_kind="frozen_snapshot")
                        self.sources[entry["frozen_path"]] = frozen_actual
            records.append(record)
        return records

    def _hash_check(self, key: str, mapping: dict, base: Path | None = None,
                    allow_empty: bool = False) -> None:
        records = self.compare_hashes(mapping, base)
        self.record(key, "code", (bool(records) or allow_empty) and all(r["matches"] for r in records), records)

    def _exp37_domain(self, suffix: str, expected_capacity: int, expected_offers: int,
                      expected_optima: int, expected_witnesses: int) -> None:
        prefix = "experiments/exp37_capacity_quotation/" + suffix
        base = self.root / prefix / "results"
        key = "exp37." + ("queue_interface" if suffix else "primary")
        protocol = read_json(self.path(prefix + "protocol.json"))
        summary = read_json(self.path(prefix + "results/summary.json"))
        capacity = pd.read_csv(self.path(prefix + "results/capacity_results.csv"))
        offers = pd.read_csv(self.path(prefix + "results/all_offer_results.csv"))
        frozen = read_json(self.path(prefix + "results/all_decisions_frozen.json"))
        self._hash_check(key + ".decision_manifest_hashes",
                         {f"{suite}/decisions_frozen.json": digest for suite, digest in frozen["suites"].items()}, base)
        suites = protocol["source_suites"]
        self.record(key + ".complete_declared_domain", "evidence",
                    len(capacity) == expected_capacity == summary["capacity_cells"] and
                    len(offers) == expected_offers == summary["offer_cells"] and
                    set(offers.suite) == set(suites) == set(frozen["suites"]) and
                    not offers.duplicated(["suite", "cell"]).any() and
                    not capacity.duplicated(["suite", "day", "regime", "method"]).any(),
                    dict(capacity_cells=len(capacity), offer_cells=len(offers), suites=suites),
                    dict(capacity_cells=expected_capacity, offer_cells=expected_offers))
        capacity_parts, offer_parts = [], []
        witnesses, offer_witnesses = 0, 0
        for suite in suites:
            folder = base / suite
            decision = read_json(self.path(prefix + f"results/{suite}/decisions_frozen.json"))
            freeze = read_json(self.path(prefix + f"results/{suite}/protocol_freeze.json"))
            self._hash_check(key + "." + suite + ".source_protocol_hashes", freeze["sources"])
            self._hash_check(key + "." + suite + ".frozen_output_hashes", {
                "planning_results.csv": decision["planning_results_sha256"],
                "capacity_results.csv": decision["capacity_results_sha256"],
                "protocol_freeze.json": decision["protocol_freeze_sha256"]}, folder)
            self._hash_check(key + "." + suite + ".capacity_witness_hashes",
                             decision["capacity_trajectory_hashes"], folder / "capacity_trajectories", True)
            self._hash_check(key + "." + suite + ".offer_witness_hashes",
                             decision["trajectory_hashes"], folder / "trajectories", True)
            witnesses += len(decision["capacity_trajectory_hashes"])
            offer_witnesses += len(decision["trajectory_hashes"])
            actual_capacity = {p.name for p in (folder / "capacity_trajectories").glob("*.npz")}
            actual_offers = {p.name for p in (folder / "trajectories").glob("*.npz") if not p.stem.endswith("_realized")}
            realized_offers = {p.name for p in (folder / "trajectories").glob("*_realized.npz")}
            expected_realized = {Path(name).stem + "_realized.npz" for name in decision["trajectory_hashes"]}
            self.record(key + "." + suite + ".witness_inventory", "evidence",
                        actual_capacity == set(decision["capacity_trajectory_hashes"]) and
                        actual_offers == set(decision["trajectory_hashes"]) and realized_offers == expected_realized and
                        decision["heldout_labels_read"] is False and freeze["heldout_labels_read"] is False,
                        dict(capacity=len(actual_capacity), offers=len(actual_offers), realized=len(realized_offers)))
            capacity_parts.append(pd.read_csv(folder / "capacity_results.csv"))
            final = folder / "strict_closed_contract_results.csv"
            final = final if final.exists() else folder / "closed_contract_results.csv"
            self.path(str(final.relative_to(self.root)))
            part = pd.read_csv(final)
            if "strict_complete_contract_admitted" not in part:
                part["strict_complete_contract_admitted"] = False
            offer_parts.append(part)
            if (folder / "scoring_manifest.json").exists():
                score = read_json(self.path(str((folder / "scoring_manifest.json").relative_to(self.root))))
                self._hash_check(key + "." + suite + ".scoring_hashes", {
                    "scored_results.csv": score["scored_results_sha256"],
                    "decisions_frozen.json": score["frozen_decisions_sha256"]}, folder)
                self._hash_check(key + "." + suite + ".scoring_label_hash", {
                    "experiments/exp34_independent_verification/results/online_v3/scoring_labels.csv": score["labels_sha256"]})
                closing = read_json(self.path(str((folder / "closed_contract_summary.json").relative_to(self.root))))
                self._hash_check(key + "." + suite + ".settlement_hashes", {
                    "closed_contract_results.csv": closing["closed_results_sha256"],
                    "quantity_capped_scenario_audit.csv": closing["capped_scenario_audit_sha256"]}, folder)
        for label, actual, parts in [("capacity", capacity, capacity_parts), ("offer", offers, offer_parts)]:
            expected = pd.concat(parts, ignore_index=True)
            # CSV inference differs when some suite statuses are integer and
            # the combined table also contains textual terminal statuses.
            if "status" in actual:
                actual = actual.copy()
                actual["status"] = actual.status.astype(str)
                expected["status"] = expected.status.astype(str)
            try:
                pd.testing.assert_frame_equal(actual, expected[actual.columns], check_dtype=False,
                                              check_exact=False, rtol=1e-10, atol=1e-12)
                equal = True
            except AssertionError:
                equal = False
            self.record(key + "." + label + "_aggregate_lineage", "evidence", equal,
                        dict(aggregate_rows=len(actual), source_rows=len(expected)))
        optimal = capacity.capacity_status.eq("optimal")
        called = true_values(capacity.solver_called)
        screen = true_values(capacity.all_common_baselines_excluded)
        status_ok = (capacity.loc[called & ~optimal, "status"] == 2).all()
        status_ok &= capacity.loc[called & ~optimal, "capacity_status"].eq("proven_infeasible").all()
        status_ok &= capacity.loc[screen, "capacity_status"].eq("accuracy_domain_empty").all()
        status_ok &= np.allclose(capacity.loc[optimal, "robust_response_mwh"],
                                 capacity.loc[optimal, "response_upper_bound_mwh"], atol=1e-8, rtol=0)
        accuracy = true_values(capacity.frozen_baseline_accuracy_pass)
        status_ok &= capacity.loc[~accuracy, "admitted_capacity_mwh"].eq(0).all()
        self.record(key + ".capacity_certificates", "evidence",
                    bool(status_ok) and int(optimal.sum()) == witnesses == expected_optima and
                    offer_witnesses == expected_witnesses and int(called.sum()) == summary["solver_capacity_cells"] and
                    int(screen.sum()) == summary["variance_screened_capacity_cells"],
                    dict(statuses=capacity.capacity_status.value_counts().to_dict(), witnesses=witnesses,
                         offer_witnesses=offer_witnesses, optimal_but_accuracy_excluded=int((optimal & ~accuracy).sum())))
        strict = true_values(offers.strict_complete_contract_admitted)
        derived = (true_values(offers.capped_realized_closed_meter_admitted) &
                   offers.realized_exact_allocation_limit_excess_seconds.le(1e-8) &
                   offers.realized_label_coverage.eq(1))
        independent = offers.loc[strict, ["day", "regime"]].drop_duplicates().to_dict("records")
        self.record(key + ".strict_complete_denominator", "evidence",
                    strict.equals(derived) and int(strict.sum()) == 8 == summary["strict_complete_contract_cells"] and
                    independent == summary["independent_complete_day_regimes"] == [{"day": 114, "regime": "nominal"}],
                    dict(strict_cells=int(strict.sum()), independent_day_regimes=independent,
                         denominator=len(offers)), "Eight paired cells from one independent day/regime")
        audit = read_json(self.path(prefix + "results/independent_audit/summary.json"))
        self.record(key + ".independent_witness_reconstruction", "evidence",
                    audit.get("passed") is True and audit.get("errors") == [] and
                    audit.get("frozen_capacity_witnesses_verified") == expected_optima and
                    audit.get("original_offer_trajectories_reconstructed") == expected_witnesses,
                    audit)

    def exp37(self) -> None:
        manifest = read_json(self.path("experiments/exp37_capacity_quotation/retrospective_finalization.json"))
        for group in ["code_records", "input_records", "protocol_records", "output_records"]:
            self._hash_check("exp37.finalization." + group, {r["path"]: r["sha256"] for r in manifest[group]})
        self.record("exp37.retrospective_finalization_scope", "evidence",
                    manifest.get("capture_after_execution") is True and manifest.get("preregistration") is False,
                    dict(scope=manifest.get("scope"), finalized_at_utc=manifest.get("finalized_at_utc")))
        self._exp37_domain("", 40, 160, 20, 64)
        self._exp37_domain("queue_interface/", 24, 48, 14, 20)
        path = "experiments/exp37_capacity_quotation/queue_interface/results/interface_limit_audit.json"
        interface = read_json(self.path(path))
        self.record("exp37.queue_interface.same_limits_population", "evidence",
                    interface.get("passed") is True and interface.get("maximum_original_limit_difference") == 0 and
                    interface.get("same_accepted_task_population") is True and
                    interface.get("original_full_horizon_scenarios_retained") is True,
                    interface)
        diagnostic = "experiments/exp37_capacity_quotation/results/joint_scenario_diagnostic/"
        freeze = read_json(self.path(diagnostic + "protocol_freeze.json"))
        source_path = "experiments/exp34_independent_verification/results/online_v3/validation_daily_residuals.csv"
        self._hash_check("exp37.paired_diagnostic.frozen_inputs", {
            source_path: freeze["source_sha256"],
            "experiments/exp37_capacity_quotation/joint_scenario_diagnostic.py": freeze["code_sha256"]})
        source = pd.read_csv(self.path(source_path))
        recorded = pd.read_csv(self.path(diagnostic + "leave_one_day_out_coverage.csv"))
        reconstructed = []
        for index, row in source.iterrows():
            rest = source.drop(index=index)
            coverage = {}
            for field in ["energy_ratio", "runtime_ratio"]:
                lo, hi = rest[field].quantile([.05, .95])
                coverage[field + "_covered"] = bool(lo <= row[field] <= hi)
            coverage["joint_box_covered"] = all(coverage.values())
            reconstructed.append(coverage)
        equal = len(recorded) == len(source) == 16 and sorted(source.day.tolist()) == list(range(40, 56))
        for field in ["energy_ratio_covered", "runtime_ratio_covered", "joint_box_covered"]:
            equal &= true_values(recorded[field]).tolist() == [r[field] for r in reconstructed]
        self.record("exp37.paired_diagnostic.leave_one_day_out", "evidence", bool(equal),
                    {field: sum(r[field] for r in reconstructed) for field in reconstructed[0]},
                    "All 16 distinct validation days; empirical paired energy/runtime labels")

    def exp38(self) -> None:
        prefix = "experiments/exp38_conditional_queue/"
        manifest = read_json(self.path(prefix + "retrospective_finalization.json"))
        for category in ["input_records", "code_records", "protocol_records", "output_records"]:
            entries = manifest[category]
            self._hash_check("exp38." + category, {r["path"]: r["sha256"] for r in entries})
            self.record("exp38." + category + ".unique", "evidence",
                        len({r["path"] for r in entries}) == len(entries), len(entries))
        self.record("exp38.retrospective_scope", "evidence",
                    "Retrospective" in manifest["scope"] and "not an independent preregistration" in manifest["scope"],
                    dict(scope=manifest["scope"], finalized_at_utc=manifest["finalized_at_utc"]))
        source = np.load(self.path("experiments/exp34_independent_verification/results/state_v4/state_conditioned_profiles.npz"))
        main_summaries = {}
        for domain, folder, npz_name, expected_methods in [
                ("gate", "results/", "all_forecasts.npz", 26),
                ("settlement", "results/settlement_conditioned/", "forecasts.npz", 12)]:
            base = prefix + folder
            daily = pd.read_csv(self.path(base + "daily_metrics.csv"))
            main = daily[daily.split == "evaluation_retrospective"]
            summary = pd.read_csv(self.path(base + "summary_metrics.csv"))
            selected = summary[summary.split == "evaluation_retrospective"].set_index("method")
            main_summaries[domain] = selected
            days = {m: sorted(g.day.tolist()) for m, g in main.groupby("method")}
            self.record("exp38." + domain + ".complete_65_days", "evidence",
                        len(days) == expected_methods and all(d == list(range(56, 121)) for d in days.values()) and
                        set(days) == set(selected.index), {m: len(d) for m, d in days.items()}, expected_methods)
            forecasts = np.load(self.path(base + npz_name))
            identical = all(np.array_equal(forecasts[k], source[k]) for k in ["days", "no_event_truth", "event_meter"])
            self.record("exp38." + domain + ".unchanged_paired_truth", "evidence", identical,
                        dict(days=len(forecasts["days"]), identical_truth_meter=identical))
            residuals = []
            for method, group in main.groupby("method"):
                numerator = 2 * group.overlap_mwh.sum()
                denominator = (group.paid_credit_mwh + group.true_response_mwh).sum()
                derived = dict(f1=numerator / denominator,
                               mean_false_credit_mwh=group.false_credit_mwh.mean(),
                               tail90_false_credit_mwh=group.false_credit_mwh.nlargest(int(np.ceil(.1 * len(group)))).mean(),
                               mean_under_credit_mwh=group.under_credit_mwh.mean())
                for metric, value in derived.items():
                    if not np.isclose(value, selected.loc[method, metric], atol=1e-11, rtol=1e-8):
                        residuals.append(dict(method=method, metric=metric, derived=value, recorded=selected.loc[method, metric]))
            self.record("exp38." + domain + ".recomputed_pooled_metrics", "evidence", not residuals, residuals)
        fits = []
        for path in sorted((self.root / prefix / "results").glob("*_fit_audit.csv")):
            frame = pd.read_csv(self.path(str(path.relative_to(self.root))))
            bad = frame.latest_training_completion_seconds > frame.label_cutoff_seconds + 1e-8
            fits.append(dict(path=str(path.relative_to(self.root)), gates=len(frame), late_labels=int(bad.sum())))
        self.record("exp38.causal_completed_training_labels", "evidence", len(fits) == 4 and all(f["late_labels"] == 0 for f in fits), fits)
        for days in (14, 28):
            folder = self.root / prefix / f"results/service_curves/window{days}"
            interface = read_json(self.path(str((folder / "curve_interface.json").relative_to(self.root))))
            self._hash_check(f"exp38.curves{days}.interface_hashes", {
                "pending_job_curves.csv": interface["curve_sha256"],
                "calibration_pending_job_curves.csv": interface["calibration_curve_sha256"],
                "fit_availability_audit.csv": interface["fit_audit_sha256"]}, folder)
            frame = pd.read_csv(folder / "pending_job_curves.csv")
            curves = frame[[f"core_power_mw_{i}" for i in range(8)]].to_numpy()
            alias = frame[[f"joint_power_mw_{i}" for i in range(8)]].to_numpy()
            ok = (frame.id_job.nunique() == len(frame) == 42083 and np.isfinite(curves).all() and
                  curves.min() >= -1e-12 and np.diff(curves, axis=1).max() <= 1e-12 and
                  np.all(curves <= 300 * frame.requested_gpus.to_numpy()[:, None] / 1e6 + 1e-12) and
                  np.array_equal(curves, alias))
            self.record(f"exp38.curves{days}.causal_service_interface", "evidence", bool(ok),
                        dict(rows=len(frame), joint_is_compatibility_alias=True, scope=interface["forecast_scope"]))
        for domain, primary, comparators in [
                ("gate", "QueueCommonJoint", ["Previous_HistoricalState", "Previous_DeclarationRidgeState", "Previous_ExtraTreesState", "Previous_PhysicalHGBState", "Previous_ConditionalWorkCurve", "Previous_MeterPersistence", "Previous_Joint_0.75", "QueueCommonMean"]),
                ("settlement", "SettlementJoint", ["EmpiricalQueue14", "ResidualQueue14", "ConditionalQueue14", "ConditionalQueue28", "SettlementProjection", "SettlementMean"])]:
            frame = main_summaries[domain]
            row, baseline = frame.loc[primary], frame.loc[comparators]
            comparisons = {metric: bool((row[metric] <= baseline[metric] + 1e-12).all()) for metric in
                           ["nrmse", "mean_false_credit_mwh", "tail90_false_credit_mwh", "mean_under_credit_mwh"]}
            comparisons["f1"] = bool((row.f1 >= baseline.f1 - 1e-12).all())
            self.record("science.current_" + domain + ".f1_target", "science", .9 < row.f1 < 1,
                        dict(method=primary, f1=float(row.f1), information_domain=domain), "0.9 < F1 < 1 on all 65 evaluation days")
            self.record("science.current_" + domain + ".all_metric_dominance", "science", all(comparisons.values()),
                        dict(method=primary, comparisons=comparisons, baselines=comparators), "Every original metric across matched comparators")

    def exp39(self) -> None:
        prefix = "experiments/exp39_full_horizon_ac/results/"
        base = self.root / prefix
        summary = read_json(self.path(prefix + "summary.json"))
        freeze = read_json(self.path(prefix + "input_freeze.json"))
        self._hash_check("exp39.input_freeze_hash", {"input_freeze.json": summary["input_freeze_sha256"]}, base)
        self._hash_check("exp39.current_sources", freeze["source_sha256"])
        self._hash_check("exp39.frozen_input_hashes", freeze["input_hashes"], base)
        self._hash_check("exp39.output_hashes", summary["output_sha256"], base)
        frame = pd.read_csv(self.path(prefix + "ac_cell_results.csv"))
        domain = pd.read_csv(self.path(prefix + "common_domain_manifest.csv"))
        keys = ["parent_id", "role", "slot", "outage"]
        actual = set(map(tuple, frame[keys].astype(str).to_numpy()))
        expected = set(map(tuple, domain[keys].astype(str).to_numpy()))
        self.record("exp39.full_recovery_outage_domain", "evidence",
                    actual == expected and len(actual) == len(frame) == 51072 == freeze["declared_cells"] and
                    frame.parent_id.nunique() == 36 and set(frame.outage) == set(freeze["connected_outages"]),
                    dict(cells=len(frame), unique_cells=len(actual), parents=frame.parent_id.nunique(),
                         slots=frame.groupby("parent_id").slot.nunique().to_dict()),
                    "All 36 parents, both roles, all recovery slots, intact case and all six connected outages")
        cols = {"certified": "certificate_success", "limit_violations": "limit_violation",
                "numerical_unknown": "numerical_unknown", "unavailable": "unavailable"}
        counts = {name: int(true_values(frame[col]).sum()) for name, col in cols.items()}
        exclusive = np.column_stack([true_values(frame[col]) for col in cols.values()]).sum(axis=1)
        self.record("exp39.exhaustive_outcomes", "evidence",
                    (exclusive == 1).all() and all(counts[k] == summary[k] for k in counts) and
                    counts == dict(certified=45276, limit_violations=0, numerical_unknown=0, unavailable=5796), counts)
        audit = read_json(self.path(prefix + "independent_verification.json"))
        self.record("exp39.independent_ac_witnesses", "evidence",
                    audit["complete_domain_exact"] is True and audit["all_output_hashes_match"] is True and
                    audit["physical_inputs_unchanged"] is True and audit["independently_checked_witnesses"] == 364 and
                    audit["maximum_nodal_balance_residual_mva"] <= 1e-5, audit)
        bridge_prefix = "reports/reproducibility/nov29_exp37_exp39_bridge/"
        bridge = read_json(self.path(bridge_prefix + "summary.json"))
        self._hash_check("exp39.quotation_bridge.current_inputs", bridge["source_sha256"])
        self._hash_check("exp39.quotation_bridge.script_hash", {
            "reports/reproducibility/audit_exp37_exp39_bridge.py": bridge["script_sha256"]})
        self._hash_check("exp39.quotation_bridge.output_hashes", bridge["output_sha256"], self.root / bridge_prefix)
        mappings = pd.read_csv(self.path(bridge_prefix + "candidate_mappings.csv"))
        coverage = pd.read_csv(self.path(bridge_prefix + "canonical_ac_domain.csv"))
        actual_keys = set(zip(mappings.extension, mappings.suite, mappings.cell))
        expected_keys = set()
        for extension, suffix in [("primary", ""), ("conditional_interface", "queue_interface/")]:
            ledger = pd.read_csv(self.root / ("experiments/exp37_capacity_quotation/" + suffix + "results/all_offer_results.csv"))
            admitted = ledger[true_values(ledger.strict_complete_contract_admitted)]
            expected_keys.update((extension, row.suite, row.cell) for row in admitted.itertuples())
        residual_columns = ["active_load_residual_mw", "reactive_load_residual_mvar", "complete_input_residual"]
        exact = all(coverage[col].eq(0).all() for col in residual_columns)
        self.record("exp39.quotation_bridge.complete_physical_mapping", "evidence",
                    bridge["passed"] is True and bridge["errors"] == [] and
                    actual_keys == expected_keys and len(actual_keys) == len(mappings) == 16 and
                    len(coverage) == 1512 and not coverage.duplicated(["parent_id", "role", "slot", "outage"]).any() and
                    coverage.ac_case_sha256.nunique() == 70 and exact and
                    true_values(coverage.electrical_hash_identical).all() and coverage.certificate_success.eq(1).all() and
                    mappings.physical_profile_pair_sha256.nunique() == bridge["unique_physical_profile_pairs"] == 1 and
                    mappings[["day", "regime"]].drop_duplicates().to_dict("records") == [{"day": 114, "regime": "nominal"}],
                    dict(offers=len(mappings), unique_day_regimes=bridge["independent_day_regimes"],
                         unique_profile_pairs=bridge["unique_physical_profile_pairs"], role_slot_outage_rows=len(coverage),
                         unique_electrical_cases=coverage.ac_case_sha256.nunique(), exact_input_arrays=bool(exact)),
                    "All 16 strictly admitted quotations share one complete 108-slot physical trajectory pair and existing AC witnesses")

    def _exp40_ac_domain(self, layer: str, cells: int, canonical: int, unique: int) -> None:
        prefix = f"experiments/exp40_exact_value_contract/ac_native/{layer}/results/"
        base = self.root / prefix
        key = "exp40.ac_" + layer
        summary = read_json(self.path(prefix + "summary.json"))
        freeze = read_json(self.path(prefix + "input_freeze.json"))
        self._hash_check(key + ".freeze_hash", {"input_freeze.json": summary["input_freeze_sha256"]}, base)
        self._hash_check(key + ".source_hashes", freeze["source_sha256"])
        self._hash_check(key + ".input_hashes", freeze["input_hashes"], base)
        self._hash_check(key + ".output_hashes", summary["output_sha256"], base)
        frame = pd.read_csv(self.path(prefix + "ac_cell_results.csv"))
        domain = pd.read_csv(self.path(prefix + "common_domain_manifest.csv"))
        keys = ["parent_id", "role", "slot", "outage"]
        actual = set(map(tuple, frame[keys].astype(str).to_numpy()))
        declared = set(map(tuple, domain[keys].astype(str).to_numpy()))
        outcomes = ["certificate_success", "limit_violation", "numerical_unknown", "unavailable"]
        counts = {k: int(true_values(frame[k]).sum()) for k in outcomes}
        good = (actual == declared and len(actual) == len(frame) == cells == freeze["declared_cells"]
                and set(frame.outage) == set(freeze["connected_outages"]) == {-1, 1, 2, 4, 5, 7, 8}
                and frame.groupby("parent_id").slot.nunique().eq(108).all()
                and set(frame.role) == {"no_event", "event"}
                and frame.ac_case_sha256.nunique() == unique == summary["unique_electrical_cases"]
                and freeze["canonical_scenario_role_slot_outage_cells"] == canonical
                and freeze["distinct_physical_trajectory_sets"] == 1
                and counts == dict(certificate_success=cells, limit_violation=0, numerical_unknown=0, unavailable=0)
                and summary["certified"] == cells and summary["all_slots_and_outages_retained"] is True)
        self.record(key + ".complete_new_dispatch_domain", "evidence", bool(good),
                    dict(exposures=len(frame), canonical_cells=canonical, unique_electrical_inputs=unique,
                         outcomes=counts, maximum_loading=summary["maximum_loading"],
                         maximum_residual_mva=summary["maximum_residual_mva"]),
                    "All fixed connected topologies and all 108 recovery slots, with the new native-quadratic generator plans")
        audit = read_json(self.path(prefix + "independent_verification.json"))
        self.record(key + ".independent_witness_recheck", "evidence",
                    all(audit[k] is True for k in ["complete_domain_exact", "all_output_hashes_match", "physical_inputs_unchanged"])
                    and audit["independently_checked_witnesses"] == unique
                    and audit["maximum_nodal_balance_residual_mva"] <= 1e-5, audit)
        external_path = f"reports/reproducibility/nov29_exp40_independent_{layer}_ac.json"
        external = read_json(self.path(external_path))
        self._hash_check(key + ".external_auditor_hash", {
            "reports/reproducibility/audit_exp40_ac.py": external["source_sha256"]})
        self._hash_check(key + ".external_input_hashes", external["source_files"])
        external_flags = ["all_repeated_exposure_assignments_checked", "all_input_reconstructions_passed",
                          "all_witnesses_passed", "all_fixed_topology_valuations_passed"]
        self.record(key + ".direct_equations_and_native_polynomial", "evidence",
                    all(external[k] is True for k in external_flags)
                    and external["contract_exposure_cells"] == cells
                    and external["canonical_scenario_role_slot_outage_cells"] == canonical
                    and external["unique_electrical_inputs"] == unique
                    and external["duplicate_domain_keys"] == 0
                    and external["maximum_native_cost_value_difference_usd"] <= 1e-8,
                    {k: external[k] for k in external_flags + ["maxima", "maximum_native_cost_value_difference_usd"]})

    def exp40(self) -> None:
        prefix = "experiments/exp40_exact_value_contract/"
        base = self.root / prefix
        manifest = read_json(self.path(prefix + "retrospective_finalization.json"))
        byte_checks = []
        for group in ["code_records", "input_records", "protocol_records", "output_records"]:
            self._hash_check("exp40.finalization." + group, {r["path"]: r["sha256"] for r in manifest[group]})
            for record in manifest[group]:
                path = self.root / record["path"]
                byte_checks.append(path.is_file() and path.stat().st_size == record["bytes"])
        self.record("exp40.finalization.byte_lengths", "code", bool(byte_checks) and all(byte_checks),
                    dict(records=len(byte_checks), byte_lengths_match=sum(byte_checks)))
        quote = read_json(self.path(prefix + "planning_ac_quotation/quotes_frozen.json"))
        exposure = read_json(self.path(prefix + "planning_ac_quotation/exposure_scope.json"))
        self.record("exp40.retrospective_exposure_chronology", "evidence",
                    manifest["capture_after_execution"] is True and manifest["preregistration"] is False
                    and manifest["original_frozen_files_unchanged"] is True
                    and quote["actual_outcomes_already_inspected"] is True
                    and quote["heldout_labels_read_by_quotation_function"] is False
                    and quote["rule_changed_after_actual_inspection"] is False
                    and quote["original_forty_decisions_unchanged"] is True
                    and exposure["original_forty_decisions_frozen"] is True
                    and exposure["additional_eight_quotes_frozen_at_disclosure"] is False,
                    dict(scope=manifest["scope"], additional_quote_scope=quote["scope"],
                         fixed_price=quote["price_per_mwh_usd"], strict_ac_margin=quote["strict_margin_usd"]))
        self._hash_check("exp40.additional_quote_sources", quote["source_sha256"])
        self._hash_check("exp40.additional_quote_output", {
            "quotation_results.csv": quote["quotation_results_sha256"]}, base / "planning_ac_quotation")
        summary = read_json(self.path(prefix + "final_results/summary.json"))
        self._hash_check("exp40.final_ledger_sources", summary["source_sha256"])
        self._hash_check("exp40.final_ledger_outputs", summary["output_sha256"], base / "final_results")
        capacity = pd.read_csv(self.path(prefix + "final_results/capacity_bounds.csv"))
        bounds = []
        for (suite, method), pair in capacity.groupby(["suite", "method"]):
            lower = pair[pair.bound.eq("feasible")]
            upper = pair[pair.bound.eq("upper")]
            lo = float(lower.quantity_mwh.iloc[0]) if len(lower) == 1 else np.nan
            hi = float(upper.objective_upper_bound.iloc[0]) if len(upper) == 1 else np.nan
            bounds.append(dict(suite=suite, method=method, feasible_mwh=lo, upper_mwh=hi,
                               gap_mwh=hi-lo, matches=bool(np.isfinite([lo, hi]).all() and 0 <= lo <= hi + 1e-8)))
        self.record("exp40.native_quadratic_capacity_intervals", "evidence",
                    len(capacity) == 16 and len(bounds) == 8 and all(b["matches"] for b in bounds)
                    and capacity.status.eq(0).all() and true_values(capacity.optimal).all()
                    and capacity.constraint_violation.le(1e-7).all()
                    and capacity.native_cost_envelope_error_usd.between(0, .004841).all(),
                    dict(intervals=bounds, full_horizon_cost_error_usd=float(capacity.native_cost_envelope_error_usd.max())),
                    "Feasible secant-cost lower capacity and unrestricted economic-dispatch tangent-cost upper capacity")
        independent = read_json(self.path("reports/reproducibility/nov29_exp40_independent_planning.json"))
        self._hash_check("exp40.independent_planning_sources", independent["frozen_source_sha256"])
        self._hash_check("exp40.independent_planning_auditor", {
            "reports/reproducibility/audit_exp40_native_value.py": independent["source_sha256"]})
        self.record("exp40.independent_planning_equations", "evidence",
                    independent["all_checks_passed"] is True and independent["planning_witnesses_checked"] == 40
                    and len(independent["capacity_intervals"]) == 8 and independent["pending_suites"] == [],
                    dict(witnesses=independent["planning_witnesses_checked"], capacity_intervals=independent["capacity_intervals"],
                         topologies=independent["independent_topologies"]))
        self._exp40_ac_domain("planned", 60480, 7560, 301)
        self._exp40_ac_domain("realized", 12096, 1512, 70)
        ledger = pd.read_csv(self.path(prefix + "final_results/all_contract_results.csv"))
        values = pd.read_csv(self.path(prefix + "ac_native/realized/results/fixed_topology_values.csv"))
        rows = native_value_checks(ledger, values)
        counts = {k: int(true_values(ledger[k]).sum()) for k in ["planned_native_dc_complete_admission",
                  "planned_ac_complete_admission", "strict_native_dc_admitted", "strict_native_ac_admitted"]}
        additional = ledger[ledger.experiment_arm.eq("additional_planning_ac_eight")]
        independent_days = ledger.loc[true_values(ledger.strict_native_ac_admitted), ["day", "regime"]].drop_duplicates().to_dict("records")
        self.record("exp40.complete_native_cost_ledger", "evidence",
                    len(ledger) == 48 and not ledger.duplicated(["suite", "cell"]).any()
                    and ledger.experiment_arm.value_counts().to_dict() == {"original_forty": 40, "additional_planning_ac_eight": 8}
                    and all(r["matches"] for r in rows)
                    and counts == dict(planned_native_dc_complete_admission=42, planned_ac_complete_admission=48,
                                       strict_native_dc_admitted=24, strict_native_ac_admitted=24)
                    and not true_values(additional.strict_native_ac_admitted).any()
                    and ledger.price_per_mwh_usd.eq(10).all()
                    and independent_days == summary["independent_complete_day_regimes"] == [{"day": 114, "regime": "nominal"}]
                    and summary["unique_realized_load_and_generation_pairs"] == 1
                    and summary["original_risk_accuracy_and_task_limits_changed"] is False,
                    dict(contracts=len(ledger), counts=counts, independent_day_regimes=independent_days,
                         unique_realized_load_generation_pairs=1, rows=rows),
                    "All 48 original quantities retained, including every non-admitted quantity; one independent physical cohort")
        bridge = read_json(self.path(prefix + "ac_native/all_offers/independent_offer_bridge.json"))
        self._hash_check("exp40.all_offer_bridge_sources", bridge["source_sha256"])
        self._hash_check("exp40.all_offer_bridge_outputs", bridge["output_sha256"], base / "ac_native/all_offers")
        identity = pd.read_csv(self.path(prefix + "ac_native/all_offers/byte_identity_bridge.csv"))
        fields = [k for k in identity if k.startswith("planned_") or k.startswith("realized_")]
        self.record("exp40.all_offer_same_new_electrical_inputs", "evidence",
                    len(identity) == 48 and len(fields) == 9 and all(true_values(identity[k]).all() for k in fields)
                    and set(zip(identity.suite, identity.cell)) == set(zip(ledger.suite, ledger.cell))
                    and bridge["source_decisions_or_quantities_changed"] is False
                    and bridge["fixed_topology_rows"] == 336 and bridge["strict_admitted"] == 24,
                    dict(offer_rows=len(identity), exact_array_comparisons=len(identity)*len(fields), fixed_topology_rows=336))
        scoring = read_json(self.path("reports/reproducibility/nov29_exp40_independent_scoring.json"))
        self._hash_check("exp40.independent_scoring_sources", scoring["source_files"])
        self._hash_check("exp40.independent_scoring_auditor", {
            "reports/reproducibility/audit_exp40_scoring.py": scoring["source_sha256"]})
        score_flags = ["all_numerical_fields_match", "all_closed_meter_rules_match", "all_seconds_level_bounds_match",
                       "all_actual_profiles_and_native_pg_match", "final_ledger_admission_flags_match"]
        self.record("exp40.independent_scoring_equations", "evidence",
                    all(scoring[k] is True for k in score_flags) and scoring["rows_checked"] == 48
                    and scoring["score_fields_checked"] == 23 and scoring["strict_native_ac_admitted"] == 24
                    and max(scoring["maximum_absolute_error_by_field"].values()) <= 1e-8,
                    {k: scoring[k] for k in score_flags + ["rows_checked", "maximum_absolute_error_by_field"]})
        self.storage()

    def storage(self) -> None:
        audit = read_json(self.path("reports/reproducibility/nov29_exp40_storage_roundtrip.json"))
        manifest = read_json(self.path("artifacts/compact_results.json"))
        self._hash_check("storage.current_roundtrip_sources", {
            "artifacts/compact_results.json": audit["manifest_sha256"],
            "code/scripts/restore_compact_artifacts.py": audit["restorer_sha256"],
            "code/scripts/package_exp40_artifacts.py": audit["exp40_packager_sha256"],
            audit["prior_storage_manifest_path"]: audit["prior_storage_manifest_sha256"]})
        archives, original, lengths = {}, {}, []
        for artifact in manifest["artifacts"] + manifest["bundles"]:
            archives[artifact["archive"]] = artifact["archive_sha256"]
            path = self.root / artifact["archive"]
            lengths.append(path.is_file() and path.stat().st_size == artifact["archive_bytes"])
            for member in artifact.get("members", [artifact] if "path" in artifact else []):
                original[member["path"]] = member["sha256"]
                path = self.root / member["path"]
                lengths.append(path.is_file() and path.stat().st_size == member["bytes"])
        self._hash_check("storage.lossless_archive_hashes", archives)
        self._hash_check("storage.restored_original_hashes", original)
        prior = read_json(self.path(audit["prior_storage_manifest_path"]))
        previous_entries_unchanged = all(entry in manifest[k] for k in ["artifacts", "bundles"] for entry in prior[k])
        flags = ["all_prior_entries_and_archives_unchanged", "all_files_bytewise_equal_to_originals",
                 "all_source_hashes_unchanged", "second_restore_writes_zero_files", "deterministic_repack_verified"]
        self.record("storage.immutable_extension_and_roundtrip", "code",
                    all(audit[k] is True for k in flags) and previous_entries_unchanged and all(lengths)
                    and len(original) == audit["total_files_restored"] == 532
                    and len(manifest["artifacts"]) == audit["gzip_artifacts"] == 22
                    and len(manifest["bundles"]) == audit["bundles"] == 3,
                    dict(files=len(original), archives=len(archives), byte_lengths_verified=len(lengths),
                         previous_storage_entries_unchanged=previous_entries_unchanged,
                         roundtrip_flags={k: audit[k] for k in flags}, uncompressed_bytes=audit["total_uncompressed_bytes"]))

    def numeric_provenance(self, text: str, assets: list[str]) -> None:
        manifest = self.path("paper/figures/revision_artifact_sources.json")
        if not manifest.exists():
            self.record("paper.generated_artifact_provenance", "provenance", False, "Missing artifact manifest")
            return
        document = read_json(manifest)
        table = self.path("paper/tables/verification.tex")
        checks = verification_table_checks(self.root, table.read_text(), document.get("verification_rows", [])) if table.exists() else []
        self.record("paper.verification_table_numbers", "provenance",
                    bool(checks) and all(c["matches"] for c in checks),
                    checks, "Every manifest-declared row, exact method/split, units and three-decimal rounding")
        for table_spec in document.get("numeric_tables", []):
            source_table = self.path(table_spec["path"]).read_text()
            numeric = declared_numeric_table_checks(self.root, source_table, table_spec["rows"])
            for spec in table_spec["rows"]:
                self.path(spec["csv"])
            self.record("paper." + Path(table_spec["path"]).stem + ".declared_numeric_rows", "provenance",
                        bool(numeric) and all(r["matches"] for r in numeric), numeric)
        execution_path = self.path("paper/tables/execution.tex")
        control_checks = []
        for spec in document.get("execution_controls", []):
            try:
                source = selected_rows(self.root, spec)
                actual = tex_cells(execution_path.read_text(), spec["label"])
                count = int(spec["denominator"])
                expected = [f"{int(true_values(source.success).sum())}/{count}",
                            f"{int(true_values(source.planned_risk_pass).sum())}/{count}", round(float(source.elapsed_seconds.max()), 2)]
                good = len(source) == count and len(actual) == 3 and actual[:2] == expected[:2] and np.isclose(float(actual[2]), expected[2], atol=1e-12, rtol=0)
                control_checks.append(dict(label=spec["label"], source_rows=len(source), actual=actual, expected=expected, matches=bool(good)))
                self.path(spec["csv"])
            except Exception as error:
                control_checks.append(dict(label=spec["label"], matches=False, error=str(error)))
        if document.get("execution_controls"):
            self.record("paper.execution.physical_risk_controls", "provenance",
                        bool(control_checks) and all(r["matches"] for r in control_checks), control_checks)
        network_path = self.path("paper/tables/network.tex")
        network_checks = []
        for spec in document.get("network_domains", []):
            try:
                expected, maxima = [], []
                for kind in ["planned_csv", "realized_csv"]:
                    frame = pd.read_csv(self.path(spec[kind]))
                    frame = frame[frame.method.eq(spec["method"])]
                    expected.append(f"{int(frame.certified.sum())}/{int(frame.declared_cells.sum())}")
                    field = "max_loading" if "max_loading" in frame else "max_apparent_loading"
                    maxima.append(float(frame[field].max()))
                expected.append(round(max(maxima), spec["decimals"]))
                actual = tex_cells(network_path.read_text(), spec["label"])
                good = len(actual) == 3 and actual[:2] == expected[:2] and np.isclose(float(actual[2]), expected[2], atol=1e-12, rtol=0)
                network_checks.append(dict(label=spec["label"], actual=actual, expected=expected, matches=bool(good)))
            except Exception as error:
                network_checks.append(dict(label=spec["label"], matches=False, error=str(error)))
        if document.get("network_domains"):
            self.record("paper.network.complete_policy_domains", "provenance",
                        bool(network_checks) and all(r["matches"] for r in network_checks), network_checks)
        coverage = []
        for path, extra in [("paper/tables/execution.tex", document.get("execution_controls", [])),
                            ("paper/tables/network.tex", document.get("network_domains", []))]:
            declarations = list(extra)
            for group in document.get("numeric_tables", []):
                if group["path"] == path:
                    declarations.extend(group["rows"])
            expected = [tex_label(row["label"]) for row in declarations]
            actual = result_labels(self.path(path).read_text())
            coverage.append(dict(path=path, actual=actual, declared=expected,
                                 matches=bool(actual) and len(actual) == len(set(actual)) == len(expected)
                                         and set(actual) == set(expected)))
        self.record("paper.execution_network_numeric_coverage", "provenance",
                    all(row["matches"] for row in coverage), coverage,
                    "Every published numeric or count row has a checked source declaration")
        support = [document.get(key, {}) for key in ["generator", "data_table_source", "framework_diagram_source"]]
        support_records = self.compare_hashes({e["path"]: e["sha256"] for e in support if "path" in e and "sha256" in e})
        self.record("paper.artifact_generators_and_unit_source", "provenance",
                    len(support_records) == 3 and all(r["current_matches"] for r in support_records), support_records)
        entries = document.get("artifacts", [])
        if isinstance(entries, dict):
            entries = [dict(value, path=key) for key, value in entries.items()]
        records, registered = [], set()
        for entry in entries:
            name = entry.get("path") or entry.get("artifact")
            if not name:
                continue
            registered.add(name)
            hashes = self.compare_hashes({name: entry.get("sha256") or entry.get("artifact_sha256")})
            sources = entry.get("sources", [])
            mapping = sources if isinstance(sources, dict) else {s["path"]: s["sha256"] for s in sources}
            source_hashes = self.compare_hashes(mapping)
            records.append(dict(path=name, artifact_hashes=hashes, source_hashes=source_hashes,
                                matches=all(r["current_matches"] for r in hashes) and bool(source_hashes) and
                                all(r["matches"] for r in source_hashes)))
        numeric_assets = [a for a in assets if Path(a).stem not in ["fig0_framework", "fig_method_detail"]]
        tables = [str(p.relative_to(self.root)) for p in self.paper_files if p.parent.name == "tables"]
        absent = sorted(set(numeric_assets + tables) - registered)
        self.record("paper.generated_artifact_provenance", "provenance",
                    bool(records) and all(r["matches"] for r in records) and not absent,
                    dict(artifacts=records, unregistered=absent))

    def tests(self) -> None:
        log = self.path("reports/reproducibility/nov29_pytest.log")
        manifest = self.path("reports/reproducibility/nov29_pytest_manifest.json")
        if not log.exists() or not manifest.exists():
            self.record("tests.current_executed_regression", "code", False, "Current pytest log and source manifest required")
            return
        document = read_json(manifest)
        text = log.read_text()
        passed = re.findall(r"(\d+) passed(?:, ([^\n]*))? in ([\d.]+)s", text)
        failures = re.findall(r"\d+ (?:failed|error|errors)", text)
        self.record("tests.current_executed_regression", "code",
                    bool(passed) and not failures and document.get("returncode") == 0 and
                    document.get("log_sha256") == sha256(log) and document.get("source_unchanged_during_tests") is True,
                    dict(summary=passed[-1] if passed else None, failures=failures,
                         command=document.get("command"), started_at_utc=document.get("started_at_utc"),
                         completed_at_utc=document.get("completed_at_utc")),
                    "Real current tests from tests and code/tests; no historical test count substitution")
        current = test_source_hashes(self.root)
        recorded = document.get("source_sha256", {})
        records = self.compare_hashes(recorded)
        self.record("tests.current_source_binding", "code", bool(records) and current == recorded and
                    all(r["current_matches"] for r in records),
                    dict(source_files=len(current), recorded_files=len(recorded),
                         differences=[r for r in records if not r["current_matches"]],
                         added=sorted(set(current) - set(recorded)), removed=sorted(set(recorded) - set(current))))

    def run(self) -> dict:
        for name, operation in [("exp33", self.exp33), ("exp34", self.exp34), ("exp35", self.exp35),
                                ("exp36", self.exp36), ("exp37", self.exp37), ("exp38", self.exp38),
                                ("exp39", self.exp39), ("exp40", self.exp40),
                                ("paper", self.manuscript), ("tests", self.tests)]:
            try:
                operation()
            except Exception as error:
                self.record(name + ".audit_exception", "manuscript" if name == "paper" else "evidence", False, str(error))
        def category_pass(categories):
            rows = [c for c in self.checks if c["category"] in categories and c["required"]]
            return bool(rows) and all(c["status"] == "pass" for c in rows)
        return json_safe(dict(schema_version="nov29-final-release-v1", created_at_utc=datetime.now(timezone.utc).isoformat(),
                    root=str(self.root), scope="Retained Exp33--36 and current Exp37--40; native-quadratic economics, lossless storage, every current manifest-declared manuscript row and freshly executed regression log.",
                    read_only_actions="No training, experiment solves, pytest execution, LaTeX compilation, or source mutation.",
                    evidence_code_integrity_pass=category_pass({"evidence", "code"}),
                    manuscript_integrity_pass=category_pass({"manuscript", "provenance"}),
                    scientific_performance_targets_met=category_pass({"science"}), publication_acceptance_assessed=False,
                    checks=self.checks, checked_file_sha256=self.sources,
                    auditor_sha256=sha256(Path(__file__)), legacy_auditor_sha256=sha256(Path(__file__).with_name("revision_release.py")),
                    warning="Integrity, scientific performance, and prospective generalization are assessed separately. Scientific shortfalls remain recorded."))


def run_audit(root: Path | str, output_dir: Path | str | None = None) -> dict:
    root = Path(root).resolve()
    if not (root / "paper").exists() and (root / "ai_dc_dr_verification_tsg_complete/paper").exists():
        root /= "ai_dc_dr_verification_tsg_complete"
    result = Nov29ReleaseAudit(root).run()
    output = Path(output_dir) if output_dir else root / "reports/reproducibility"
    output.mkdir(parents=True, exist_ok=True)
    (output / "nov29_revision_audit.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    lines = ["# November 29 final release audit", "", f"Evidence/code integrity: **{result['evidence_code_integrity_pass']}**.",
             f"Manuscript/source integrity: **{result['manuscript_integrity_pass']}**.",
             f"Scientific performance targets met: **{result['scientific_performance_targets_met']}**.", "", result["scope"], "",
             "| Check | Domain | Status |", "|---|---|---|"]
    lines.extend(f"| {c['id']} | {c['category']} | {c['status']} |" for c in result["checks"])
    lines.extend(["", "## Findings requiring attention", ""])
    for check in result["checks"]:
        if check["status"] != "pass":
            lines.extend([f"### {check['id']} ({check['status']})", "", json.dumps(check["observed"], indent=2, ensure_ascii=False), ""])
    (output / "nov29_revision_audit.md").write_text("\n".join(lines).rstrip() + "\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--require-scientific-targets", action="store_true")
    args = parser.parse_args(argv)
    result = run_audit(args.root, args.output_dir)
    print(json.dumps({key: result[key] for key in ["evidence_code_integrity_pass", "manuscript_integrity_pass", "scientific_performance_targets_met"]}, indent=2))
    if args.strict and not (result["evidence_code_integrity_pass"] and result["manuscript_integrity_pass"]):
        return 1
    if args.require_scientific_targets and not result["scientific_performance_targets_met"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
