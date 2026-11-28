"""Independent cost-envelope and economic quotation certificates."""
import numpy as np

from aicdr.nov29_value_contract import quadratic_envelope, compile_schedule, solve_value_quote


def test_quadratic_cost_bounds_and_error_are_uniform():
    x = np.linspace(0, 3.7, 10001)
    a = .03446032342986085
    lower_m, lower_c, error = quadratic_envelope(a, 3.7, 24, False)
    upper_m, upper_c, _ = quadratic_envelope(a, 3.7, 24, True)
    lower = (lower_m[:, None]*x + lower_c[:, None]).max(axis=0)
    upper = (upper_m[:, None]*x + upper_c[:, None]).max(axis=0)
    truth = a*x*x
    assert np.min(truth-lower) >= -1e-12
    assert np.min(upper-truth) >= -1e-12
    assert np.max(truth-lower) <= error+1e-12
    assert np.max(upper-truth) <= error+1e-12


def test_joint_quote_recovers_hand_derived_profit_limited_volume():
    # Immediate execution saves zero. Delaying one task saves $0.25,
    # consumes $0.20 waiting cost, and supports exactly q=$0.05/$1.
    references = np.array([[[1., 0.]]])
    program = compile_schedule([0], [2], [[1]], [0], [1.], [[1.]], np.zeros((1, 2)), [1.],
        baseline_scenarios_mw=references, estimated_baseline_mw=references[0], event_mask=[True, False],
        mean_false_credit_budget_mwh=0., tail_false_credit_budget_mwh=0., waiting_cost_per_gpu_slot=.2)
    results = []
    for bound in ["feasible", "upper"]:
        result, data = solve_value_quote(program, curvature=.1, marginal_cost=[2., 1.],
            reference_increment_bounds=np.array([[.525, .525]]), price=1., segments=4, bound=bound)
        assert result["optimal"] and result["feasible"]
        assert data["starts"].tolist() == [1]
        results.append(result["quantity_mwh"])
    assert np.allclose(results, .05, atol=1e-8)
