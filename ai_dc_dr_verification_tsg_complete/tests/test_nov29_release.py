"""Release integrity rejects unbound snapshots and changed numerical evidence."""
import json
from pathlib import Path

import pandas as pd

from aicdr.nov29_release import (Nov29ReleaseAudit, verification_table_checks,
                                 declared_numeric_table_checks, tex_cells, native_value_checks, result_labels)
from aicdr.revision_release import sha256


def frozen_fixture(root: Path):
    current = root / "code/src/aicdr/spatial_contract.py"
    current.parent.mkdir(parents=True)
    current.write_text("current optional capacity solver\n")
    frozen = root / "reports/reproducibility/source_snapshots/nov27/spatial_contract.py"
    frozen.parent.mkdir(parents=True)
    frozen.write_text("historical solver\n")
    expected = sha256(frozen)
    manifest = frozen.parent.parent / "manifest.json"
    manifest.write_text(json.dumps({"files": [{"original_path": str(current.relative_to(root)),
        "frozen_path": str(frozen.relative_to(root)), "sha256": expected, "source_commit": "historical"}]}))
    return current, frozen, expected


def test_exact_snapshot_is_explicit_historical_source(tmp_path):
    current, frozen, expected = frozen_fixture(tmp_path)
    row = Nov29ReleaseAudit(tmp_path).compare_hashes({str(current.relative_to(tmp_path)): expected})[0]
    assert row["matches"] is True
    assert row["current_matches"] is False
    assert row["actual"] == sha256(current)
    assert row["source_kind"] == "frozen_snapshot"
    assert row["frozen_actual"] == expected


def test_snapshot_never_substitutes_for_other_path_or_expected_hash(tmp_path):
    current, frozen, expected = frozen_fixture(tmp_path)
    other = tmp_path / "code/src/aicdr/other.py"
    other.write_text(current.read_text())
    audit = Nov29ReleaseAudit(tmp_path)
    assert not audit.compare_hashes({str(other.relative_to(tmp_path)): expected})[0]["matches"]
    assert not audit.compare_hashes({str(current.relative_to(tmp_path)): "0" * 64})[0]["matches"]


def test_snapshot_tampering_fails_historical_reproduction(tmp_path):
    current, frozen, expected = frozen_fixture(tmp_path)
    frozen.write_text("changed bytes\n")
    row = Nov29ReleaseAudit(tmp_path).compare_hashes({str(current.relative_to(tmp_path)): expected})[0]
    assert not row["matches"]
    assert not row["current_matches"]


def test_current_source_keeps_current_identity(tmp_path):
    current, _, _ = frozen_fixture(tmp_path)
    row = Nov29ReleaseAudit(tmp_path).compare_hashes({str(current.relative_to(tmp_path)): sha256(current)})[0]
    assert row["matches"] and row["current_matches"]
    assert row["source_kind"] == "current"


def numerical_fixture(root):
    source = root / "metrics.csv"
    pd.DataFrame([{"method": "A", "split": "evaluation_retrospective", "nrmse": .12345,
                   "false_mwh": .00056789}, {"method": "B", "split": "evaluation_retrospective",
                   "nrmse": .23456, "false_mwh": .00123456}]).to_csv(source, index=False)
    rows = [{"label": label, "csv": "metrics.csv", "method": method,
             "split": "evaluation_retrospective", "columns": ["nrmse", "false_mwh"],
             "factors": [1, 1000], "decimals": 3}
            for label, method in [("Method A", "A"), (r"\textbf{Method B}", "B")]]
    table = "Method & Error & Credit \\\\\nMethod A & 0.123 & 0.568 \\\\\n" + r"\textbf{Method B} & \textbf{0.235} & 1.235 \\"
    return table, rows


def test_dynamic_table_checks_units_labels_and_all_declared_rows(tmp_path):
    table, rows = numerical_fixture(tmp_path)
    checks = verification_table_checks(tmp_path, table, rows)
    assert len(checks) == 3
    assert all(row["matches"] for row in checks)


def test_table_detects_changed_value_and_omitted_published_row(tmp_path):
    table, rows = numerical_fixture(tmp_path)
    wrong = verification_table_checks(tmp_path, table.replace("0.568", "0.569"), rows)
    assert not all(row["matches"] for row in wrong)
    incomplete = verification_table_checks(tmp_path, table, rows[:1])
    assert incomplete[0]["matches"] is False


def test_table_rejects_duplicate_source_method_split(tmp_path):
    table, rows = numerical_fixture(tmp_path)
    source = pd.read_csv(tmp_path / "metrics.csv")
    pd.concat([source, source.iloc[:1]]).to_csv(tmp_path / "metrics.csv", index=False)
    checks = verification_table_checks(tmp_path, table, rows)
    assert checks[1]["matches"] is False
    assert "Expected one" in checks[1]["error"]


def test_historical_performance_and_test_counts_are_not_current_tests(tmp_path):
    audit = Nov29ReleaseAudit(tmp_path)
    audit.record("science.f1_target", "science", False, .3)
    audit.record("exp34.saved_dedicated_tests", "code", True, 15)
    assert all(row["category"] == "historical" and row["required"] is False for row in audit.checks)
    audit.tests()
    assert audit.checks[-1]["id"] == "tests.current_executed_regression"
    assert audit.checks[-1]["status"] == "fail"


def test_new_contract_table_checks_admission_status_and_native_cost(tmp_path):
    pd.DataFrame([dict(suite="queue14", offer="half", q=.7863340767, margin=1.6342016459, admitted=True)]).to_csv(tmp_path / "contract.csv", index=False)
    table = r"\textbf{Capacity 50\%} & 0.786 & 1.634 & Yes\\"
    rows = [dict(label=r"\\textbf{Capacity 50\\%}", csv="contract.csv", filters=dict(suite="queue14", offer="half"),
                 columns=["q", "margin", "admitted"], factors=[1, 1, 1], decimals=3,
                 value_maps={"admitted": {"true": "Yes", "false": "No"}})]
    assert declared_numeric_table_checks(tmp_path, table, rows)[0]["matches"]
    assert not declared_numeric_table_checks(tmp_path, table.replace("Yes", "No"), rows)[0]["matches"]
    assert not declared_numeric_table_checks(tmp_path, table.replace("1.634", "0.369"), rows)[0]["matches"]


def test_execution_count_row_preserves_denominators_and_multicolumn_number():
    table = r"Fixed site & 4/6 & 4/6 & \multicolumn{2}{r}{0.23}\\"
    assert tex_cells(table, "Fixed site") == ["4/6", "4/6", "0.23"]
    assert result_labels(table) == ["Fixedsite"]
    assert result_labels(table + "\n" + r"\textbf{Native} & 0.786 & 1.634 & Yes\\") == ["Fixedsite", r"\textbf{Native}"]


def native_value_fixture():
    ledger = pd.DataFrame([dict(suite="queue14", cell="half", method="joint", resource_cost_usd=9.8,
        service_commitment_mwh=.8, realized_closed_credit_mwh=1.6, realized_paid_quantity_mwh=.8,
        price_per_mwh_usd=10., realized_payment_usd=8., planned_complete_admission=True,
        planned_native_minimum_margin_usd=1., realized_resources_pass=True, realized_verification_pass=True,
        realized_delivery_pass=True, realized_operator_net_usd=2., realized_native_dc_margin_usd=.5,
        realized_ac_minimum_saving_usd=19.3, realized_ac_minimum_margin_usd=1.5,
        planned_native_dc_complete_admission=True, planned_ac_complete_admission=True,
        strict_native_dc_admitted=True, strict_native_ac_admitted=True)])
    values = pd.DataFrame([dict(quotation_key="queue14__joint", outage=outage, scenario=0,
        horizon_slots=108, all_slots_certified=True, native_ac_saving_usd=19.3+i)
        for i, outage in enumerate([-1, 1, 2, 4, 5, 7, 8])])
    return ledger, values


def test_native_margin_rejects_missing_outage_and_incorrect_payment():
    ledger, values = native_value_fixture()
    assert native_value_checks(ledger, values)[0]["matches"]
    assert not native_value_checks(ledger, values.iloc[1:])[0]["matches"]
    ledger.loc[0, "realized_payment_usd"] = 7.5
    assert not native_value_checks(ledger, values)[0]["matches"]


def test_native_margin_retains_negative_economics_and_rejects_false_admission():
    ledger, values = native_value_fixture()
    values.loc[0, "native_ac_saving_usd"] = 17.
    ledger.loc[0, ["realized_ac_minimum_saving_usd", "realized_ac_minimum_margin_usd"]] = [17., -.8]
    ledger.loc[0, "strict_native_ac_admitted"] = False
    assert native_value_checks(ledger, values)[0]["matches"]
    ledger.loc[0, "strict_native_ac_admitted"] = True
    result = native_value_checks(ledger, values)[0]
    assert not result["matches"] and result["strict_native_ac"] is False
