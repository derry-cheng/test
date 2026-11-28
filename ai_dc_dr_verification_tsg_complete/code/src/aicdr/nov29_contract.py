"""Ex-ante quotation certificates for a fixed workload contract.

These routines use only the declared finite planning scenarios.  They neither
read realized task labels nor relax the original accuracy or credit budgets.
"""
from __future__ import annotations

import numpy as np


def accuracy_domain_certificate(baseline_scenarios_mw, event_mask,
                                accuracy_budget_mw2, estimated_baseline_mw=None):
    """Certify the minimum possible common-baseline scenario MSE.

    For uniformly weighted scenarios B_s and event cells A,
    mean_s,A (b-B_s)^2 = mean_A (b-mean_s B_s)^2
                        + mean_s,A (B_s-mean_s B_s)^2.
    Thus a budget below the second term excludes *every* common baseline,
    independently of the workload schedule, service quantity or solver time.
    The centroid minimizes this statistical loss; it is not an executable
    task profile or a certificate of realized prediction quality.
    """
    scenarios = np.asarray(baseline_scenarios_mw, dtype=float)
    event = np.asarray(event_mask, dtype=bool)
    if scenarios.ndim != 3 or event.shape != (scenarios.shape[-1],) or not event.any():
        raise ValueError("require scenario/site/slot arrays and a nonempty event")
    if not np.isfinite(scenarios).all() or not np.isfinite(accuracy_budget_mw2) or accuracy_budget_mw2 < 0:
        raise ValueError("finite scenarios and a nonnegative accuracy budget are required")
    cells = scenarios[:, :, event]
    center = cells.mean(axis=0)
    floor = float(np.mean((cells-center)**2))
    result = dict(scenario_variance_floor_mw2=floor,
                  accuracy_budget_mw2=float(accuracy_budget_mw2),
                  all_common_baselines_excluded=bool(floor > accuracy_budget_mw2 + 1e-10),
                  variance_budget_ratio=floor / accuracy_budget_mw2 if accuracy_budget_mw2 > 0 else None,
                  scenario_count=len(scenarios), event_cell_count=int(center.size))
    if estimated_baseline_mw is not None:
        estimate = np.asarray(estimated_baseline_mw, dtype=float)
        if estimate.shape != scenarios.shape[1:] or not np.isfinite(estimate).all():
            raise ValueError("the common baseline must have finite site/slot entries")
        bias = float(np.mean((estimate[:, event]-center)**2))
        direct = float(np.mean((estimate[:, event][None]-cells)**2))
        result.update(frozen_baseline_mse_mw2=direct, squared_centroid_distance_mw2=bias,
                      decomposition_error_mw2=abs(direct-floor-bias),
                      frozen_baseline_accuracy_pass=bool(direct <= accuracy_budget_mw2 + 1e-10))
    return result


def unconstrained_service_upper_bound(deadline, reservation_runtime_slots,
                                      runtime_scenarios, power_scenarios_mw,
                                      event_length_slots, dt_h=.25):
    """Latest-start bound for all-site service when reference jobs start at 0.

    Capacity, transfer and network rows are relaxed.  Returns scenario bounds
    and their minimum; they remain upper bounds even if a physical or risk
    constraint makes the actual scheduling domain empty.
    """
    deadline = np.asarray(deadline, dtype=int)
    reserve = np.asarray(reservation_runtime_slots, dtype=int)
    runtime = np.asarray(runtime_scenarios, dtype=int)
    power = np.asarray(power_scenarios_mw, dtype=float)
    if deadline.shape != reserve.shape or runtime.ndim != 2 or runtime.shape != power.shape:
        raise ValueError("misaligned task/scenario arrays")
    if runtime.shape[1] != len(deadline) or np.any(reserve < runtime.max(axis=0)):
        raise ValueError("reservation must contain every scenario runtime")
    latest = deadline-reserve
    if np.any(latest < 0) or event_length_slots <= 0 or dt_h <= 0:
        raise ValueError("each task must permit at least a gate-time start")
    reference_overlap = np.minimum(runtime, event_length_slots)
    delayed_overlap = np.minimum(runtime, np.maximum(event_length_slots-latest, 0)[None])
    values = ((reference_overlap-delayed_overlap)*power).sum(axis=1)*dt_h
    return dict(scenario_upper_bounds_mwh=values.tolist(),
                robust_upper_bound_mwh=float(values.min()))
