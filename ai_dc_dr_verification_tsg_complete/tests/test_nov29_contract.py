"""Independent enumeration and algebra tests for ex-ante quantity admission."""
from itertools import product
import numpy as np

from aicdr.nov29_contract import accuracy_domain_certificate, unconstrained_service_upper_bound
from aicdr.spatial_contract import replay_schedule, solve_spatial_contract


def test_all_baseline_accuracy_floor_and_decomposition():
    scenarios = np.asarray([[[1., 3., 9.]], [[3., 7., 11.]]])
    event = np.asarray([True, True, False])
    center = scenarios.mean(axis=0)
    certificate = accuracy_domain_certificate(scenarios, event, 2., center)
    assert certificate['scenario_variance_floor_mw2'] == 2.5
    assert certificate['all_common_baselines_excluded']
    assert certificate['squared_centroid_distance_mw2'] == 0.
    for shift in [-2., -.5, 0., .75, 2.]:
        c = accuracy_domain_certificate(scenarios, event, 3., center+shift)
        assert abs(c['frozen_baseline_mse_mw2']-(2.5+shift**2)) < 1e-12
        assert c['decomposition_error_mw2'] < 1e-12


def test_exact_capacity_matches_independent_discrete_enumeration():
    runtime = np.asarray([[1, 2], [2, 1]])
    power = np.asarray([[2., 1.], [1., 3.]])
    deadline = np.asarray([4, 4]); reserve = np.asarray([2, 2])
    origin = np.asarray([0, 1]); event = np.asarray([True, True, True, False])
    refs = np.stack([replay_schedule([0, 0], origin, r, p, n_sites=2, n_slots=4)
                     for r, p in zip(runtime, power)])
    best = -np.inf
    for starts in product(range(3), repeat=2):
        for dest in product(range(2), repeat=2):
            gpu = replay_schedule(starts, dest, reserve, [1., 1.], n_sites=2, n_slots=4)
            if gpu.max() > 1.:
                continue
            profiles = np.stack([replay_schedule(starts, dest, r, p, n_sites=2, n_slots=4)
                                 for r, p in zip(runtime, power)])
            q = ((refs-profiles)[:, :, event].sum(axis=(1, 2))*.25).min()
            best = max(best, q)
    result = solve_spatial_contract([0, 0], deadline, runtime, origin, [1, 1], power,
                np.ones((2, 4)), [1., 1.], reservation_runtime_slots=reserve,
                baseline_scenarios_mw=refs, event_mask=event, maximize_response=True)
    assert result.success and result.optimal
    assert abs(result.robust_response_mwh-best) < 1e-8
    assert abs(result.response_upper_bound_mwh-best) < 1e-8
    assert abs(result.scenario_response_mwh.min()-best) < 1e-8
    bound = unconstrained_service_upper_bound(deadline, reserve, runtime, power, 3)
    assert best <= bound['robust_upper_bound_mwh']+1e-8


def test_zero_capacity_is_not_positive_admission():
    refs = np.ones((1, 1, 2))
    result = solve_spatial_contract([0], [2], [[2]], [0], [1], [[1.]],
              np.ones((1, 2)), [1.], baseline_scenarios_mw=refs,
              event_mask=[True, True], maximize_response=True)
    assert result.success and result.optimal
    assert abs(result.robust_response_mwh) < 1e-10
