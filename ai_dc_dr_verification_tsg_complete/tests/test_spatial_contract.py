"""Independent small-instance checks of the spatial contract formulation."""
from itertools import product

import numpy as np
import pytest

from aicdr.spatial_contract import credit_metrics, replay_schedule, solve_spatial_contract


def test_spatial_contract_matches_independent_complete_enumeration():
    release = np.array([0, 0, 1])
    deadline = np.array([5, 5, 5])
    runtime = np.array([[2, 2, 1], [2, 2, 1]])
    power = np.array([[.1, .08, .12], [.12, .096, .144]])
    origin = np.array([0, 0, 1])
    cost = np.array([[2, 2, 20, 20, 2], [3, 3, 3, 3, 3]])
    event = np.array([0, 1, 1, 0, 0], bool)
    baseline = np.stack([replay_schedule(release, origin, r, p, n_sites=2, n_slots=5)
                         for r, p in zip(runtime, power)])
    estimate = baseline.mean(axis=0)
    delay = np.array([[0, 1], [1, 0]])
    out = solve_spatial_contract(
        release, deadline, runtime, origin, np.ones(3), power, cost, [3, 3],
        transfer_delay_slots=delay, transfer_size_mib=np.ones(3),
        link_capacity_mib=np.ones((2, 2)) * 4, baseline_scenarios_mw=baseline,
        estimated_baseline_mw=estimate, event_mask=event, minimum_response_mwh=.02,
        mean_false_credit_budget_mwh=.1, tail_false_credit_budget_mwh=.1)
    values = []
    choices = [[(d, t) for d in range(2)
                for t in range(release[j] + delay[origin[j], d], deadline[j] - runtime[:, j].max() + 1)]
               for j in range(3)]
    for assignment in product(*choices):
        dest, start = np.array(assignment).T
        profiles = np.stack([replay_schedule(start, dest, r, p, n_sites=2, n_slots=5)
                             for r, p in zip(runtime, power)])
        gpu = replay_schedule(start, dest, runtime.max(axis=0), np.ones(3), n_sites=2, n_slots=5)
        metrics = [credit_metrics(estimate, b, x, event) for b, x in zip(baseline, profiles)]
        if (gpu.max() <= 3 and np.min((baseline - profiles)[:, :, event].sum(axis=(1, 2)) * .25) >= .02 - 1e-12
                and np.mean([m["false_credit_mwh"] for m in metrics]) <= .1
                and np.max([m["false_credit_mwh"] for m in metrics]) <= .1):
            values.append(float((profiles.mean(axis=0) * cost).sum() * .25))
    assert out.success and out.optimal
    assert np.isclose(out.objective, min(values))
    assert out.migrated_jobs > 0
    assert out.max_gpu_capacity_violation == 0
    assert out.max_transfer_capacity_violation_mib == 0


def test_original_false_credit_constraint_changes_selected_schedule():
    args = ([0], [2], [[1]], [0], [1], [[1.]], [[10., 0.]], [1])
    baseline = np.array([[[.3, 0.]]])
    estimate = np.array([[.8, 0.]])
    kwargs = dict(event_mask=[1, 0], baseline_scenarios_mw=baseline,
                  estimated_baseline_mw=estimate)
    raw = solve_spatial_contract(*args, **kwargs)
    safe = solve_spatial_contract(*args, mean_false_credit_budget_mwh=0.,
                                  tail_false_credit_budget_mwh=0., **kwargs)
    assert raw.starts[0] == 1 and safe.starts[0] == 0
    assert np.isclose(raw.scenario_false_credit_mwh[0], .125)
    assert safe.scenario_false_credit_mwh[0] == 0


@pytest.mark.parametrize("meter", [0., .2, .4, .7, .8, 1.2])
def test_exact_verification_disjunction_covers_both_kinks(meter):
    # A fixed event profile isolates the three pieces of min(.5, [.8-x]+).
    args = ([1], [2], [[1]], [0], [1], [[.1]], [[0., 0.]], [2])
    baseline = np.array([[[.3, .1]]])
    estimate = np.array([[.8, .1]])
    fixed = np.array([[[meter, 0.]]])
    expected = min(.5, max(.8 - meter, 0)) * .25
    common = dict(event_mask=[1, 0], baseline_scenarios_mw=baseline,
                  estimated_baseline_mw=estimate, fixed_profile_scenarios_mw=fixed)
    accepted = solve_spatial_contract(*args, mean_false_credit_budget_mwh=expected + 1e-8, **common)
    assert accepted.success
    assert np.isclose(accepted.scenario_false_credit_mwh[0], expected)
    if expected > 1e-6:
        rejected = solve_spatial_contract(*args, mean_false_credit_budget_mwh=expected - 1e-5, **common)
        assert not rejected.success and rejected.status == 2


def test_transfer_capacity_and_network_rows_act_on_returned_plan():
    args = ([0, 0], [2, 2], [[1, 1]], [0, 0], [1, 1], [[1., 1.]],
            [[10., 10.], [0., 0.]], [2, 2])
    common = dict(transfer_delay_slots=[[0, 1], [1, 0]], transfer_size_mib=[1., 1.],
                  link_capacity_mib=[[0., 1.], [1., 0.]])
    transfer_limited = solve_spatial_contract(*args, **common)
    assert transfer_limited.success and transfer_limited.migrated_jobs == 1
    network_limited = solve_spatial_contract(*args, network_matrix=[[0., 0., 1., 1.]],
                                             network_limits=[0.], **common)
    assert network_limited.success and network_limited.migrated_jobs == 0
    assert network_limited.max_network_violation == 0


def test_scenario_longest_runtime_reserves_capacity_and_completion():
    result = solve_spatial_contract([0, 0], [3, 3], [[1, 1], [2, 2]], [0, 0], [1, 1],
                                    [[1., 1.], [1., 1.]], [[0., 0., 0.]], [1])
    assert not result.success and result.status == 2


def test_declared_reservation_covers_unseen_but_admissible_runtime():
    args = ([0, 0], [4, 4], [[1, 1]], [0, 0], [1, 1], [[1., 1.]],
            [[1., 1., 1., 1.]], [1])
    result = solve_spatial_contract(*args, reservation_runtime_slots=[2, 2])
    assert result.success
    actual_gpu = replay_schedule(result.starts, result.destinations, [2, 2], [1, 1],
                                 n_sites=1, n_slots=4)
    assert actual_gpu.max() == 1
    assert np.all(result.starts + 2 <= 4)
    with pytest.raises(ValueError, match="cover every retained scenario"):
        solve_spatial_contract(*args, reservation_runtime_slots=[0, 0])


def test_fixed_carry_in_occupancy_is_checked_after_event():
    result = solve_spatial_contract([0], [3], [[3]], [0], [1], [[1.]], [[0., 0., 0.]], [1],
                                    fixed_gpu_profile=[[0., 0., 1.]], event_mask=[1, 0, 0])
    assert not result.success and result.status == 2


def test_positive_service_is_infeasible_when_full_horizon_energy_conserved():
    # Every slot participates: temporal shifting cannot manufacture service.
    result = solve_spatial_contract([0], [3], [[1]], [0], [1], [[1.]], [[0., 0., 0.]], [1],
                                    baseline_scenarios_mw=[[[1., 0., 0.]]], event_mask=[1, 1, 1],
                                    minimum_response_mwh=.01)
    assert not result.success and result.status == 2
