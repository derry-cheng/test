"""The procurement cap is independent of held-out counterfactual labels."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "experiments/exp33_spatial_contract")]
from settlement_admission import capped_credit


def test_capped_award_uses_only_frozen_references_and_meter():
    estimate = np.array([[3., 4.]])
    reference = np.array([[2., 4.]])
    meter = np.array([[1., 2.]])
    event = np.ones(2, bool)
    weak_truth = np.array([[1.2, 2.4]])
    high_truth = np.array([[10., 10.]])
    first = capped_credit(estimate, reference, meter, event, .3, weak_truth)
    second = capped_credit(estimate, reference, meter, event, .3, high_truth)
    assert np.isclose(first["closed_credit_mwh"], .75)
    assert np.isclose(first["paid_quantity_mwh"], .3)
    assert first["paid_quantity_mwh"] == second["paid_quantity_mwh"]
    assert first["credit_scaling_factor"] == second["credit_scaling_factor"]
    assert np.isclose(first["paid_false_credit_mwh"], .15)
    assert second["paid_false_credit_mwh"] == 0.
    assert first["purchased_quantity_certified"]


def test_award_shortfall_is_not_hidden_by_the_quantity_cap():
    out = capped_credit(np.array([[3., 4.]]), np.array([[2., 4.]]),
                        np.array([[1., 2.]]), np.ones(2, bool), 2.)
    assert np.isclose(out["paid_quantity_mwh"], .75)
    assert not out["purchased_quantity_certified"]


def test_zero_closed_meter_credit_never_creates_a_positive_award():
    out = capped_credit(np.ones((2, 2)), np.zeros((2, 2)), np.ones((2, 2)),
                        np.ones(2, bool), 1.)
    assert out["paid_quantity_mwh"] == 0.
    assert out["credit_scaling_factor"] == 0.
    assert not out["purchased_quantity_certified"]
