#!/usr/bin/env python3
"""Match strictly admitted Exp37 offers to existing full-horizon AC witnesses.

This read-only bridge performs no optimization or AC solve and changes no
frozen experiment. Repeated commercial offers retain their own records while
byte-identical physical trajectories share an existing certificate domain.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor"))
from pypower.case9 import case9
from pypower.idx_bus import PD, QD
from pypower.idx_gen import PG, QG
from pypower.idx_brch import RATE_A, BR_STATUS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def electrical_hash(case, pg):
    digest = hashlib.sha256(np.asarray([case["baseMVA"]], dtype=np.float64).tobytes())
    for key in ("bus", "gen", "branch", "gencost"):
        digest.update(np.asarray(case[key], dtype=np.float64).tobytes())
    digest.update(np.asarray(pg, dtype=np.float64).tobytes())
    return digest.hexdigest()


def main():
    out = ROOT / "reports/reproducibility/nov29_exp37_exp39_bridge"
    out.mkdir(parents=True, exist_ok=True)
    inputs = {}

    def track(path, expected=None):
        path = Path(path)
        actual = sha(path)
        relative = str(path.relative_to(ROOT))
        if expected is not None and actual != expected:
            raise ValueError(f"Frozen input hash mismatch: {relative}")
        previous = inputs.get(relative, {})
        inputs[relative] = dict(sha256=actual, expected_sha256=expected or previous.get("expected_sha256"),
                                matches=True, captured_at_audit=expected is None and not previous.get("expected_sha256"))
        return actual

    base_path = ROOT / "experiments/exp39_full_horizon_ac/results"
    freeze_path = base_path / "input_freeze.json"
    freeze = json.loads(freeze_path.read_text())
    summary = json.loads((base_path / "summary.json").read_text())
    track(freeze_path, summary["input_freeze_sha256"])
    track(base_path / "summary.json")
    for name, expected in freeze["input_hashes"].items():
        track(base_path / name, expected)
    for name, expected in summary["output_sha256"].items():
        track(base_path / name, expected)
    track(ROOT / "vendor/pypower/case9.py")
    parents = pd.read_csv(base_path / "parent_manifest.csv")
    domain = pd.read_csv(base_path / "ac_cell_results.csv")
    frozen_arrays = np.load(base_path / "frozen_electrical_inputs.npz", allow_pickle=False)
    witness_arrays = np.load(base_path / "ac_witnesses.npz", allow_pickle=False)
    base = case9()
    for key in ("bus", "gen", "branch", "gencost"):
        base[key] = np.asarray(base[key], dtype=np.float64)

    canonical_domains, mapped_offers = {}, []
    exact_profiles, unique_days, used_case_hashes = set(), set(), set()
    errors = []
    for extension, folder, expected_count in [
            ("primary", ROOT / "experiments/exp37_capacity_quotation/results", 8),
            ("conditional_interface", ROOT / "experiments/exp37_capacity_quotation/queue_interface/results", 8)]:
        release_path = ROOT / "experiments/exp37_capacity_quotation/retrospective_finalization.json"
        release = json.loads(release_path.read_text())
        release_hashes = {r["path"]: r["sha256"] for group in ["input_records", "protocol_records", "output_records"] for r in release[group]}
        track(release_path)
        ledger_path = folder / "all_offer_results.csv"
        track(ledger_path, release_hashes[str(ledger_path.relative_to(ROOT))])
        ledger = pd.read_csv(ledger_path)
        admitted = ledger[ledger.strict_complete_contract_admitted.eq(True)]
        if len(admitted) != expected_count:
            errors.append(f"{extension}: expected {expected_count} strict offers, found {len(admitted)}")
        for offer in admitted.itertuples():
            suite = folder / offer.suite
            plan_path = suite / "trajectories" / f"{offer.cell}.npz"
            meter_path = plan_path.with_name(f"{offer.cell}_realized.npz")
            config_path = suite / "protocol_freeze.json"
            decision_path = suite / "decisions_frozen.json"
            decision = json.loads(decision_path.read_text())
            track(decision_path, release_hashes[str(decision_path.relative_to(ROOT))])
            track(config_path, decision["protocol_freeze_sha256"])
            plan_hash = track(plan_path, decision["trajectory_hashes"][plan_path.name])
            meter_hash = track(meter_path, release_hashes[str(meter_path.relative_to(ROOT))])
            cfg = json.loads(config_path.read_text())["protocol"]
            meter = np.load(meter_path, allow_pickle=False)
            assert str(meter["source_decision_sha256"]) == plan_hash
            profiles = {"no_event": meter["true_reference_mw"], "event": meter["returned_meter_mw"]}
            event_mask = meter["event_mask"].astype(bool)
            nt = len(event_mask)
            assert all(profile.shape == (4, nt) for profile in profiles.values())
            signature = hashlib.sha256(profiles["no_event"].tobytes() + profiles["event"].tobytes() + event_mask.tobytes()).hexdigest()
            exact_profiles.add(signature)
            unique_days.add((int(offer.day), str(offer.regime)))
            matches = []
            eligible = parents[(parents.day == offer.day) & (parents.regime == offer.regime) & parents.trajectory_available.eq(True)]
            for parent in eligible.sort_values("parent_id").itertuples():
                old_suite = ROOT / "experiments/exp33_spatial_contract/results" / freeze["protocol"]["source_directories"][parent.estimator]
                old_meter_path = old_suite / "trajectories" / f"{parent.source_cell}_realized.npz"
                old_plan_path = old_suite / "trajectories" / f"{parent.source_cell}.npz"
                old_cfg_path = old_suite / "protocol_freeze.json"
                for path in (old_meter_path, old_plan_path, old_cfg_path):
                    track(path, freeze["source_sha256"][str(path.relative_to(ROOT))])
                old = np.load(old_meter_path, allow_pickle=False)
                assert str(old["source_decision_sha256"]) == sha(old_plan_path)
                old_cfg = json.loads(old_cfg_path.read_text())["protocol"]
                parameters = ["network_site_bus_internal_indices", "network_background_load_event_factor", "network_background_load_recovery_factor"]
                old_regime = next(r for r in old_cfg["regimes"] if r["name"] == offer.regime)
                new_regime = next(r for r in cfg["regimes"] if r["name"] == offer.regime)
                same = all(cfg[k] == old_cfg[k] for k in parameters) and old_regime["branch_rating_factor"] == new_regime["branch_rating_factor"]
                same &= all(np.array_equal(meter[k], old[k]) for k in ["true_reference_mw", "returned_meter_mw", "event_mask"])
                if same:
                    matches.append(parent.parent_id)
            if not matches:
                errors.append(f"{extension}/{offer.suite}/{offer.cell}: no exact certified parent")
                continue
            # Canonical matching controls repeated quotation counts explicitly.
            parent_id = sorted(matches)[0]
            mapped = domain[domain.parent_id == parent_id].copy()
            expected_domain = {(role, slot, outage) for role in profiles for slot in range(nt) for outage in freeze["connected_outages"]}
            observed_domain = set(zip(mapped.role, mapped.slot, mapped.outage))
            if observed_domain != expected_domain or len(mapped) != len(expected_domain):
                errors.append(f"{parent_id}: incomplete slot/outage domain")
            if not mapped.certificate_success.eq(1).all():
                errors.append(f"{parent_id}: an existing electrical certificate is not successful")
            background = np.where(event_mask, cfg["network_background_load_event_factor"], cfg["network_background_load_recovery_factor"])
            sites = np.asarray(cfg["network_site_bus_internal_indices"], int)
            factor = next(r["branch_rating_factor"] for r in cfg["regimes"] if r["name"] == offer.regime)
            residuals = []
            for record in mapped.itertuples():
                digest = record.ac_case_sha256
                profile = profiles[record.role][:, record.slot]
                case = {key: base[key].copy() for key in ("bus", "gen", "branch", "gencost")}
                case["baseMVA"] = float(base["baseMVA"])
                case["bus"][:, PD] *= background[record.slot]
                case["bus"][:, QD] *= background[record.slot]
                np.add.at(case["bus"][:, PD], sites, profile)
                np.add.at(case["bus"][:, QD], sites, profile * np.tan(np.arccos(freeze["physical_protocol"]["data_center_power_factor"])))
                case["branch"][:, RATE_A] *= factor
                if record.outage >= 0:
                    case["branch"][record.outage, BR_STATUS] = 0
                pg = frozen_arrays[f"{digest}_shared_pg"]
                case["gen"][:, PG] = pg
                case["gen"][:, QG] = 0.
                p_error = float(np.max(np.abs(case["bus"][:, PD] - frozen_arrays[f"{digest}_bus"][:, PD])))
                q_error = float(np.max(np.abs(case["bus"][:, QD] - frozen_arrays[f"{digest}_bus"][:, QD])))
                full_error = max(float(np.max(np.abs(case[k] - frozen_arrays[f"{digest}_{k}"]))) for k in ("bus", "gen", "branch", "gencost"))
                same_hash = electrical_hash(case, pg) == digest
                witness_exists = all(f"{digest}_{key}" in witness_arrays for key in ("bus", "gen", "branch"))
                if not same_hash or not witness_exists:
                    errors.append(f"{parent_id}/{record.role}/{record.slot}/{record.outage}: input/witness mismatch")
                residuals.append((p_error, q_error, full_error))
                used_case_hashes.add(digest)
                canonical_domains[(parent_id, record.role, int(record.slot), int(record.outage))] = dict(
                    parent_id=parent_id, role=record.role, slot=int(record.slot), interval="event" if event_mask[record.slot] else "recovery",
                    outage=int(record.outage), ac_case_sha256=digest, active_load_residual_mw=p_error,
                    reactive_load_residual_mvar=q_error, complete_input_residual=full_error,
                    electrical_hash_identical=same_hash, certificate_success=int(record.certificate_success),
                    witness_present=witness_exists, maximum_loading=float(record.maximum_apparent_line_loading),
                    nodal_residual_mva=float(record.maximum_nodal_balance_residual_mva))
            maxima = np.max(residuals, axis=0)
            mapped_offers.append(dict(extension=extension, suite=offer.suite, cell=offer.cell,
                day=int(offer.day), regime=offer.regime, service_quantity_mwh=float(offer.service_commitment_mwh),
                planned_trajectory_sha256=plan_hash, realized_trajectory_sha256=meter_hash,
                physical_profile_pair_sha256=signature, matching_exp39_parents=json.dumps(matches), canonical_parent=parent_id,
                roles=2, horizon_slots=nt, event_slots=int(event_mask.sum()), recovery_slots=int((~event_mask).sum()),
                connected_outages=len(freeze["connected_outages"])-1, intact_cases=1,
                covered_role_slot_outage_rows=len(mapped), active_load_residual_mw=float(maxima[0]),
                reactive_load_residual_mvar=float(maxima[1]), complete_input_residual=float(maxima[2]),
                all_electrical_inputs_bitwise_identical=all(r[2] == 0 for r in residuals)))
    mappings = pd.DataFrame(mapped_offers)
    coverage = pd.DataFrame(list(canonical_domains.values()))
    mappings.to_csv(out / "candidate_mappings.csv", index=False)
    coverage.to_csv(out / "canonical_ac_domain.csv", index=False)
    result = dict(created_at_utc=datetime.now(timezone.utc).isoformat(),
        scope="Retrospective exact-array bridge from strict Exp37 quotations to already certified Exp39 realized full-horizon electrical inputs.",
        no_new_ac_solve=True, no_frozen_experiment_modified=True,
        admitted_offers=len(mappings), primary_offers=int((mappings.extension == "primary").sum()),
        conditional_interface_offers=int((mappings.extension == "conditional_interface").sum()),
        independent_day_regimes=[dict(day=d, regime=g) for d, g in sorted(unique_days)],
        unique_physical_profile_pairs=len(exact_profiles), unique_canonical_parents=int(mappings.canonical_parent.nunique()),
        role_slot_outage_exposures=int(mappings.covered_role_slot_outage_rows.sum()),
        distinct_canonical_role_slot_outage_rows=len(coverage), unique_electrical_cases=len(used_case_hashes),
        maximum_active_load_residual_mw=float(coverage.active_load_residual_mw.max()),
        maximum_reactive_load_residual_mvar=float(coverage.reactive_load_residual_mvar.max()),
        maximum_complete_input_residual=float(coverage.complete_input_residual.max()),
        maximum_certified_loading=float(coverage.maximum_loading.max()),
        maximum_nodal_balance_residual_mva=float(coverage.nodal_residual_mva.max()),
        source_sha256={name: row["sha256"] for name, row in sorted(inputs.items())}, input_binding=inputs,
        script_sha256=sha(Path(__file__)), errors=errors,
        passed=not errors and len(mappings) == 16 and coverage.electrical_hash_identical.all() and coverage.certificate_success.eq(1).all(),
        counting_rule="Commercial quantity and estimator variants retain 16 rows; identical paired loads form one independent physical day/regime and one canonical AC domain.",
        certificate_scope="Realized no-event and event trajectories across their complete 108-slot horizon; the conditional forecast remains distinct from the realized physical meter.")
    result["passed"] = bool(result["passed"])
    result["output_sha256"] = {name: sha(out / name) for name in ["candidate_mappings.csv", "canonical_ac_domain.csv"]}
    (out / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key not in ["source_sha256", "input_binding"]}, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
