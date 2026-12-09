"""Exact spatial task contracts with one execution plan and explicit credit risk.

The decision is one (destination, start) pair per pending task.  Every retained
scenario replays that same decision using its frozen runtime and power inputs.
The module never reads observed test-job runtimes or energy.  They can be passed
to :func:`replay_schedule` by an independent scoring program after decisions
have been saved.  Network rows, when supplied, constrain the returned profile;
an external SCED check must value that profile without a second workload solve.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import math
import time
import warnings
from typing import Any

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp


@dataclass
class SpatialContractResult:
    success: bool
    optimal: bool
    status: int
    message: str
    elapsed_seconds: float
    objective: float | None
    mip_gap: float | None
    candidate_blocks: int
    binary_variables: int
    constraints: int
    starts: np.ndarray | None = None
    destinations: np.ndarray | None = None
    profile_scenarios_mw: np.ndarray | None = None
    max_gpu_capacity_violation: float | None = None
    max_power_capacity_violation_mw: float | None = None
    max_transfer_capacity_violation_mib: float | None = None
    max_network_violation: float | None = None
    max_constraint_violation: float | None = None
    scenario_response_mwh: np.ndarray | None = None
    scenario_false_credit_mwh: np.ndarray | None = None
    scenario_under_credit_mwh: np.ndarray | None = None
    scenario_f1: np.ndarray | None = None
    scenario_claimed_credit_mwh: np.ndarray | None = None
    scenario_true_credit_mwh: np.ndarray | None = None
    maximum_deadline_violation_slots: int | None = None
    migrated_jobs: int | None = None
    migrated_task_energy_mwh: float | None = None
    exact_risk_rows: bool = False
    relaxed: bool = False
    maximizes_response: bool = False
    robust_response_mwh: float | None = None
    response_upper_bound_mwh: float | None = None
    schedule_cost: float | None = None

    def scalar_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if not isinstance(v, np.ndarray)}


def replay_schedule(starts, destinations, runtimes, power_mw, *, n_sites, n_slots,
                    fixed_profile_mw=None):
    """Independently reconstruct a profile from selected discrete task blocks."""
    starts = np.asarray(starts, dtype=int)
    destinations = np.asarray(destinations, dtype=int)
    runtimes = np.asarray(runtimes, dtype=int)
    power = np.asarray(power_mw, dtype=float)
    result = (np.zeros((n_sites, n_slots), dtype=float) if fixed_profile_mw is None
              else np.asarray(fixed_profile_mw, dtype=float).copy())
    for start, destination, runtime, rate in zip(starts, destinations, runtimes, power):
        low, high = max(0, int(start)), min(n_slots, int(start + runtime))
        if high > low:
            result[int(destination), low:high] += rate
    return result


def credit_metrics(estimated_baseline, true_baseline, meter, event_mask, dt_h=.25):
    """Original nested-positive-part verification metrics, with explicit roles."""
    mask = np.asarray(event_mask, dtype=bool)
    if mask.ndim == 1:
        mask = np.broadcast_to(mask, np.asarray(meter).shape)
    estimate = np.maximum(np.asarray(estimated_baseline)[mask] - np.asarray(meter)[mask], 0)
    truth = np.maximum(np.asarray(true_baseline)[mask] - np.asarray(meter)[mask], 0)
    overlap = np.minimum(estimate, truth).sum()
    total = estimate.sum() + truth.sum()
    return dict(false_credit_mwh=float(np.maximum(estimate - truth, 0).sum() * dt_h),
                under_credit_mwh=float(np.maximum(truth - estimate, 0).sum() * dt_h),
                claimed_credit_mwh=float(estimate.sum() * dt_h),
                true_credit_mwh=float(truth.sum() * dt_h),
                f1=float(2 * overlap / total) if total > 1e-12 else np.nan)


def tail_mean(values, level=.75):
    values = np.asarray(values, dtype=float)
    count = max(1, int(math.ceil((1 - level) * len(values) - 1e-12)))
    return float(np.sort(values)[-count:].mean())


def _int_vector(value, name, shape=None):
    value = np.asarray(value, dtype=float)
    if not np.isfinite(value).all() or np.any(value != np.rint(value)):
        raise ValueError(f"{name} must consist of finite integer values")
    if shape is not None and value.shape != shape:
        raise ValueError(f"{name} must have shape {shape}")
    return value.astype(np.int64)


def solve_spatial_contract(
    release, deadline, runtime_scenarios, origin, requested_gpus, power_scenarios_mw,
    slot_cost, gpu_capacity, *, allowed_sites=None, transfer_delay_slots=None,
    transfer_size_mib=None, link_capacity_mib=None, power_capacity_mw=None,
    fixed_profile_scenarios_mw=None, fixed_gpu_profile=None,
    baseline_scenarios_mw=None, estimated_baseline_mw=None,
    event_mask=None, participating_sites=None, minimum_response_mwh=0.,
    mean_false_credit_budget_mwh=None, tail_false_credit_budget_mwh=None,
    tail_level=.75, waiting_cost_per_gpu_slot=0., migration_cost_per_mib=0.,
    network_matrix=None, network_limits=None, dt_h=.25, time_limit=60.,
    continuous_relaxation=False, tracking_target_mw=None,
    tracking_weight_per_mw=0.,
    reservation_runtime_slots=None,
    maximize_response=False,
) -> SpatialContractResult:
    """Solve a finite-scenario, nonpreemptive spatial contract MILP exactly.

    Required scenario arrays have shape (scenario, job).  Every scenario shares
    one integer destination/start decision, including migration transmission
    before execution. GPU capacity reserves the longest specified runtime.
    ``minimum_response_mwh`` is a signed reduction against the independently
    frozen no-event schedule, enforced in each scenario at participating sites.
    ``mean/tail_false_credit_budget_mwh`` concern the original verification
    loss, not delivery shortfall. The nested positive part is represented by
    exact binary disjunctions; positive service is never replaced by zero pay.

    ``network_matrix`` maps flattened site/slot power into linear network rows.
    These optional rows support a fixed, documented affine dispatch policy.
    General redispatch and AC validation remain separate from those rows.

    ``maximize_response`` replaces the cost objective by the largest common
    signed service quantity over all frozen scenarios.  The task set, risk
    budgets, and all physical rows are unchanged.  Its solver dual bound is
    reported as an upper bound on that quantity.  A separate cost solve at a
    frozen fraction of this capacity can then form an ex-ante offer frontier.
    """
    began = time.monotonic()
    release = _int_vector(release, "release")
    nj = len(release)
    deadline = _int_vector(deadline, "deadline", (nj,))
    origin = _int_vector(origin, "origin", (nj,))
    gpus = np.asarray(requested_gpus, dtype=float)
    runtime = _int_vector(runtime_scenarios, "runtime_scenarios")
    power = np.asarray(power_scenarios_mw, dtype=float)
    cost = np.asarray(slot_cost, dtype=float)
    if cost.ndim != 2 or runtime.ndim != 2 or power.shape != runtime.shape:
        raise ValueError("cost must be site-by-slot; runtime/power must be scenario-by-job")
    ns, nj_s = runtime.shape
    nr, nt = cost.shape
    if nj_s != nj or not nj or gpus.shape != (nj,):
        raise ValueError("aligned nonempty job vectors are required")
    if (np.any(runtime < 1) or np.any(power <= 0) or np.any(gpus <= 0)
            or np.any(origin < 0) or np.any(origin >= nr)
            or not np.isfinite(power).all() or not np.isfinite(cost).all()):
        raise ValueError("invalid runtime, power, GPU requirement, region or costs")
    if minimum_response_mwh < 0 or not 0 <= tail_level < 1 or dt_h <= 0:
        raise ValueError("invalid service, tail level or interval length")
    for budget in [mean_false_credit_budget_mwh, tail_false_credit_budget_mwh]:
        if budget is not None and (not np.isfinite(budget) or budget < 0):
            raise ValueError("risk budgets must be finite and nonnegative")
    allowed = np.ones((nj, nr), bool) if allowed_sites is None else np.asarray(allowed_sites, bool)
    delay = np.zeros((nr, nr), int) if transfer_delay_slots is None else _int_vector(transfer_delay_slots, "transfer delay")
    volume = np.zeros(nj) if transfer_size_mib is None else np.asarray(transfer_size_mib, float)
    if allowed.shape != (nj, nr) or delay.shape != (nr, nr) or np.any(delay < 0) or volume.shape != (nj,):
        raise ValueError("invalid destination/transfer dimensions")
    if np.any(np.diag(delay)) or np.any(volume < 0):
        raise ValueError("local tasks have zero transfer delay and nonnegative volumes")
    max_runtime = runtime.max(axis=0)
    if reservation_runtime_slots is not None:
        reservation = _int_vector(reservation_runtime_slots, "reservation_runtime_slots", (nj,))
        if np.any(reservation < max_runtime):
            raise ValueError("reservation runtimes must cover every retained scenario")
        max_runtime = reservation
    if np.any(deadline > nt):
        raise ValueError("horizon must contain every deadline")
    fixed = np.zeros((ns, nr, nt)) if fixed_profile_scenarios_mw is None else np.asarray(fixed_profile_scenarios_mw, float)
    fixed_gpu = np.zeros((nr, nt)) if fixed_gpu_profile is None else np.asarray(fixed_gpu_profile, float)
    gpu_cap = np.asarray(gpu_capacity, float)
    if gpu_cap.ndim == 1:
        gpu_cap = gpu_cap[:, None]
    gpu_cap = np.broadcast_to(gpu_cap, (nr, nt))
    if fixed.shape != (ns, nr, nt) or fixed_gpu.shape != (nr, nt):
        raise ValueError("carry-in scenario dimensions differ")
    if np.any(fixed < 0) or np.any(fixed_gpu < 0) or np.any(gpu_cap <= 0):
        raise ValueError("invalid fixed profiles or GPU capacities")
    event = np.zeros(nt, bool) if event_mask is None else np.asarray(event_mask, bool)
    participants = np.ones(nr, bool) if participating_sites is None else np.asarray(participating_sites, bool)
    if event.shape != (nt,) or participants.shape != (nr,):
        raise ValueError("event mask/participating site dimensions differ")
    participant_cells = (participants[:, None] & event[None, :]).reshape(-1)
    event_cells = np.flatnonzero(participant_cells)
    references = None if baseline_scenarios_mw is None else np.asarray(baseline_scenarios_mw, float)
    estimate = None if estimated_baseline_mw is None else np.asarray(estimated_baseline_mw, float)
    risk_on = mean_false_credit_budget_mwh is not None or tail_false_credit_budget_mwh is not None
    if minimum_response_mwh > 0 or risk_on or maximize_response:
        if references is None or references.shape != (ns, nr, nt) or not event.any():
            raise ValueError("service/risk requires frozen no-event scenario profiles and event mask")
    if risk_on and (estimate is None or estimate.shape != (nr, nt)):
        raise ValueError("verification risk requires a frozen estimated baseline")

    owners, destinations, starts = [], [], []
    for j in range(nj):
        for d in np.flatnonzero(allowed[j]):
            low = max(0, int(release[j])) + int(delay[origin[j], d])
            high = int(deadline[j] - max_runtime[j])
            for theta in range(low, high + 1):
                owners.append(j); destinations.append(d); starts.append(theta)
    owners, destinations, starts = (np.asarray(a, dtype=int) for a in (owners, destinations, starts))
    nx = len(starts)
    if np.any(np.bincount(owners, minlength=nj) == 0):
        raise ValueError("at least one task has no admissible destination/start")

    def make_block(runs, rate):
        rows = np.concatenate([d * nt + np.arange(s, s + runs[j]) for j, d, s in zip(owners, destinations, starts)])
        cols = np.repeat(np.arange(nx), runs[owners])
        vals = np.repeat(rate[owners], runs[owners])
        return sparse.csc_matrix((vals, (rows, cols)), shape=(nr * nt, nx))

    blocks = [make_block(runtime[s], power[s]) for s in range(ns)]
    gpu_block = make_block(max_runtime, gpus)
    assignment = sparse.csc_matrix((np.ones(nx), (owners, np.arange(nx))), shape=(nj, nx))
    expected_block = sum(blocks) / ns
    c = np.asarray(expected_block.T @ cost.reshape(-1)).reshape(-1) * dt_h
    c += waiting_cost_per_gpu_slot * gpus[owners] * (starts - release[owners])
    c += migration_cost_per_mib * volume[owners] * (destinations != origin[owners])
    mats = [assignment, gpu_block]
    lower = [np.ones(nj), np.full(nr * nt, -np.inf)]
    upper = [np.ones(nj), (gpu_cap - fixed_gpu).reshape(-1)]
    if power_capacity_mw is not None:
        power_cap = np.asarray(power_capacity_mw, float)
        if power_cap.ndim == 1:
            power_cap = power_cap[:, None]
        power_cap = np.broadcast_to(power_cap, (nr, nt))
        for s in range(ns):
            mats.append(blocks[s]); lower.append(np.full(nr * nt, -np.inf)); upper.append((power_cap - fixed[s]).reshape(-1))
    else:
        power_cap = None
    transfer_rows, transfer_cols, transfer_vals = [], [], []
    if link_capacity_mib is not None:
        link_cap = np.asarray(link_capacity_mib, float)
        if link_cap.shape == (nr, nr):
            link_cap = np.broadcast_to(link_cap[:, :, None], (nr, nr, nt))
        if link_cap.shape != (nr, nr, nt):
            raise ValueError("link capacities must be origin-by-destination[-by-slot]")
        for col, (j, d, theta) in enumerate(zip(owners, destinations, starts)):
            source = origin[j]
            if d == source or volume[j] == 0:
                continue
            travel = int(delay[source, d])
            if travel <= 0:
                raise ValueError("positive-volume migration requires positive transfer delay")
            for tick in range(theta - travel, theta):
                transfer_rows.append((source * nr + d) * nt + tick)
                transfer_cols.append(col); transfer_vals.append(volume[j] / travel)
        transfer_block = sparse.csc_matrix((transfer_vals, (transfer_rows, transfer_cols)), shape=(nr * nr * nt, nx))
        mats.append(transfer_block); lower.append(np.full(nr * nr * nt, -np.inf)); upper.append(link_cap.reshape(-1))
    else:
        transfer_block = link_cap = None
    if minimum_response_mwh > 0:
        for s in range(ns):
            row = sparse.csc_matrix(np.asarray(blocks[s][participant_cells].sum(axis=0)) * dt_h)
            budget = float((references[s] - fixed[s]).reshape(-1)[participant_cells].sum() * dt_h - minimum_response_mwh)
            mats.append(row); lower.append(np.asarray([-np.inf])); upper.append(np.asarray([budget]))
    network = None
    if network_matrix is not None:
        network = sparse.csc_matrix(network_matrix)
        limits = np.asarray(network_limits, float)
        if network.shape[1] != nr * nt or limits.shape != (network.shape[0],):
            raise ValueError("invalid affine network row dimensions")
        for s in range(ns):
            mats.append(network @ blocks[s]); lower.append(np.full(network.shape[0], -np.inf))
            upper.append(limits - np.asarray(network @ fixed[s].reshape(-1)).reshape(-1))

    # Build exact nested-positive-part verification loss. For A=bhat-b0>0,
    # F=min(A,max(bhat-x,0)); otherwise F=0. Four variables per active cell
    # (positive part, capped loss, positive-part binary, cap binary) enforce
    # equality independently of the objective or whether a budget binds.
    risk_entries = []
    if risk_on:
        for s in range(ns):
            for cell in event_cells:
                a = float(estimate.reshape(-1)[cell] - references[s].reshape(-1)[cell])
                if a > 1e-12:
                    risk_entries.append((s, int(cell), a))
    nf = len(risk_entries)
    ntail = 1 + ns if tail_false_credit_budget_mwh is not None else 0
    ntrack = nr * nt if tracking_target_mw is not None and tracking_weight_per_mw > 0 else 0
    nquote = int(bool(maximize_response))
    extra = 4 * nf + ntail + ntrack + nquote
    nv = nx + extra
    mats = [sparse.hstack([a, sparse.csc_matrix((a.shape[0], extra))], format="csc") for a in mats]
    var_lower = np.zeros(nv)
    var_upper = np.full(nv, np.inf); var_upper[:nx] = 1
    integer = np.zeros(nv, dtype=np.uint8); integer[:nx] = 0 if continuous_relaxation else 1
    risk_rows, risk_lows, risk_ups = [], [], []
    loss_by_scenario = sparse.lil_matrix((ns, nv))
    for idx, (s, cell, ceiling) in enumerate(risk_entries):
        t, f, h, w = (nx + 4 * idx + k for k in range(4))
        integer[h] = integer[w] = 1
        var_upper[h] = var_upper[w] = 1
        var_upper[f] = ceiling
        target = float(estimate.reshape(-1)[cell] - fixed[s].reshape(-1)[cell])
        absolute_max = float(fixed[s].reshape(-1)[cell] + power[s].sum())
        if power_cap is not None:
            absolute_max = min(absolute_max, float(power_cap.reshape(-1)[cell]))
        big = max(abs(target), abs(absolute_max - float(estimate.reshape(-1)[cell])), ceiling, 1e-9) + 1e-9
        prow = blocks[s].getrow(cell)
        def risk_row(profile_factor, coefficients, low=-np.inf, high=np.inf):
            row = sparse.lil_matrix((1, nv))
            if profile_factor:
                row[0, :nx] = prow * profile_factor
            for k, value in coefficients.items():
                row[0, k] = value
            risk_rows.append(row.tocsc()); risk_lows.append(low); risk_ups.append(high)
        risk_row(1, {t: 1}, low=target)             # t >= bhat-x
        risk_row(1, {t: 1, h: big}, high=target + big)
        risk_row(0, {t: 1, h: -big}, high=0)
        risk_row(0, {f: 1, t: -1}, high=0)
        risk_row(0, {f: 1, t: -1, w: -big}, low=-big)
        risk_row(0, {f: 1, w: big}, low=ceiling)
        loss_by_scenario[s, f] = dt_h
    if risk_rows:
        mats.append(sparse.vstack(risk_rows, format="csc")); lower.append(np.asarray(risk_lows)); upper.append(np.asarray(risk_ups))
    losses = loss_by_scenario.tocsc()
    if mean_false_credit_budget_mwh is not None:
        mats.append(sparse.csc_matrix(losses.mean(axis=0))); lower.append(np.asarray([-np.inf])); upper.append(np.asarray([mean_false_credit_budget_mwh]))
    if tail_false_credit_budget_mwh is not None:
        nu = nx + 4 * nf
        for s in range(ns):
            row = losses.getrow(s).tolil(); row[0, nu] = -1; row[0, nu + 1 + s] = -1
            mats.append(row.tocsc()); lower.append(np.asarray([-np.inf])); upper.append(np.asarray([0.]))
        count = max(1, int(math.ceil((1 - tail_level) * ns - 1e-12)))
        row = sparse.lil_matrix((1, nv)); row[0, nu] = 1; row[0, nu+1:nu+1+ns] = 1 / count
        mats.append(row.tocsc()); lower.append(np.asarray([-np.inf])); upper.append(np.asarray([tail_false_credit_budget_mwh]))
    objective = np.r_[c, np.zeros(extra)]
    if maximize_response:
        quote = nv - 1
        var_lower[quote] = minimum_response_mwh
        # Nonnegative event demand bounds service by the reference energy.
        var_upper[quote] = max(0., min(float(references[s].reshape(-1)[participant_cells].sum() * dt_h)
                                      for s in range(ns)))
        objective[:] = 0.
        objective[quote] = -1.
        for s in range(ns):
            row = sparse.lil_matrix((1, nv))
            row[0, :nx] = np.asarray(blocks[s][participant_cells].sum(axis=0)) * dt_h
            row[0, quote] = 1.
            available = float((references[s] - fixed[s]).reshape(-1)[participant_cells].sum() * dt_h)
            mats.append(row.tocsc()); lower.append(np.asarray([-np.inf])); upper.append(np.asarray([available]))
    if ntrack:
        if maximize_response:
            raise ValueError("capacity quotation and tracking have distinct objectives")
        target = np.asarray(tracking_target_mw, float)
        if target.shape != (nr, nt):
            raise ValueError("tracking target must be site-by-slot")
        at = nv - ntrack
        auxiliary = sparse.hstack([sparse.csc_matrix((ntrack, at)), -sparse.eye(ntrack)], format="csc")
        profile_columns = sparse.hstack([expected_block, sparse.csc_matrix((ntrack, extra))], format="csc")
        mats.extend([profile_columns + auxiliary, -profile_columns + auxiliary])
        lower.extend([np.full(ntrack, -np.inf), np.full(ntrack, -np.inf)])
        rhs = (target - fixed.mean(axis=0)).reshape(-1)
        upper.extend([rhs, -rhs]); objective[at:] = tracking_weight_per_mw
    matrix = sparse.vstack(mats, format="csc")
    lb, ub = np.concatenate(lower), np.concatenate(upper)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Unrecognized options detected.*")
        result = milp(objective, integrality=integer, bounds=Bounds(var_lower, var_upper),
                      constraints=LinearConstraint(matrix, lb, ub),
                      options={"time_limit": float(time_limit), "mip_rel_gap": 1e-8, "threads": 1})
    info = dict(success=False, optimal=False, status=int(result.status), message=str(result.message),
                elapsed_seconds=time.monotonic() - began, objective=None,
                mip_gap=float(result.mip_gap) if getattr(result, "mip_gap", None) is not None else None,
                candidate_blocks=nx, binary_variables=int(integer.sum()), constraints=matrix.shape[0],
                exact_risk_rows=bool(risk_on), relaxed=bool(continuous_relaxation),
                maximizes_response=bool(maximize_response),
                response_upper_bound_mwh=(-float(result.mip_dual_bound) if maximize_response
                    and getattr(result, "mip_dual_bound", None) is not None else None))
    if result.x is None or not np.isfinite(result.x).all():
        return SpatialContractResult(**info)
    weights = result.x[:nx]
    product = np.asarray(matrix @ result.x).reshape(-1)
    residual = float(max(np.max(np.maximum(lb - product, 0)), np.max(np.maximum(product - ub, 0))))
    info.update(objective=float(objective @ result.x), max_constraint_violation=residual,
                schedule_cost=float(c @ weights),
                robust_response_mwh=float(result.x[-1]) if maximize_response else None)
    if continuous_relaxation:
        profiles = np.stack([fixed[s] + np.asarray(blocks[s] @ weights).reshape(nr, nt) for s in range(ns)])
        info.update(success=residual < 1e-6, optimal=result.status == 0 and residual < 1e-6,
                    profile_scenarios_mw=profiles)
        return SpatialContractResult(**info)
    selected = np.flatnonzero(weights > .5)
    if (len(selected) != nj or np.max(np.abs(weights - np.rint(weights))) > 1e-6
            or not np.array_equal(np.sort(owners[selected]), np.arange(nj))):
        info["message"] += "; invalid assignment/integrality"
        return SpatialContractResult(**info)
    chosen_starts = np.zeros(nj, int); chosen_destinations = np.zeros(nj, int)
    chosen_starts[owners[selected]] = starts[selected]
    chosen_destinations[owners[selected]] = destinations[selected]
    profiles = np.stack([replay_schedule(chosen_starts, chosen_destinations, runtime[s], power[s],
                        n_sites=nr, n_slots=nt, fixed_profile_mw=fixed[s]) for s in range(ns)])
    resource_profile = replay_schedule(chosen_starts, chosen_destinations, max_runtime, gpus,
                                      n_sites=nr, n_slots=nt, fixed_profile_mw=fixed_gpu)
    gpu_violation = float(np.maximum(resource_profile - gpu_cap, 0).max())
    power_violation = 0. if power_cap is None else float(np.maximum(profiles - power_cap[None], 0).max())
    transfer_violation = 0. if transfer_block is None else float(np.maximum(transfer_block @ np.rint(weights) - link_cap.reshape(-1), 0).max())
    network_violation = 0. if network is None else max(float(np.maximum(network @ p.reshape(-1) - limits, 0).max()) for p in profiles)
    deadline_violation = int(np.maximum(chosen_starts + max_runtime - deadline, 0).max())
    minimum_starts = np.maximum(release, 0) + delay[origin, chosen_destinations]
    supports = bool(np.all(chosen_starts >= minimum_starts) and np.all(allowed[np.arange(nj), chosen_destinations]))
    responses = (None if references is None else np.asarray([float((references[s] - profiles[s]).reshape(-1)[participant_cells].sum() * dt_h) for s in range(ns)]))
    metrics = None
    if references is not None and estimate is not None:
        metrics = [credit_metrics(estimate, references[s], profiles[s], participant_cells.reshape(nr,nt), dt_h) for s in range(ns)]
    accepted = bool(supports and max(residual, gpu_violation, power_violation, transfer_violation, network_violation) < 1e-6 and deadline_violation == 0)
    if minimum_response_mwh > 0:
        accepted &= bool(responses.min() >= minimum_response_mwh - 1e-7)
    if metrics is not None:
        losses_actual = np.asarray([m["false_credit_mwh"] for m in metrics])
        if mean_false_credit_budget_mwh is not None:
            accepted &= bool(losses_actual.mean() <= mean_false_credit_budget_mwh + 1e-7)
        if tail_false_credit_budget_mwh is not None:
            accepted &= bool(tail_mean(losses_actual, tail_level) <= tail_false_credit_budget_mwh + 1e-7)
        info.update(scenario_false_credit_mwh=losses_actual,
                    scenario_under_credit_mwh=np.asarray([m["under_credit_mwh"] for m in metrics]),
                    scenario_f1=np.asarray([m["f1"] for m in metrics]),
                    scenario_claimed_credit_mwh=np.asarray([m["claimed_credit_mwh"] for m in metrics]),
                    scenario_true_credit_mwh=np.asarray([m["true_credit_mwh"] for m in metrics]))
    info.update(success=bool(accepted), optimal=bool(accepted and result.status == 0),
                starts=chosen_starts, destinations=chosen_destinations, profile_scenarios_mw=profiles,
                max_gpu_capacity_violation=gpu_violation, max_power_capacity_violation_mw=power_violation,
                max_transfer_capacity_violation_mib=transfer_violation, max_network_violation=network_violation,
                scenario_response_mwh=responses, maximum_deadline_violation_slots=deadline_violation,
                migrated_jobs=int((chosen_destinations != origin).sum()),
                migrated_task_energy_mwh=float((np.mean(power * runtime, axis=0) * (chosen_destinations != origin)).sum() * dt_h))
    return SpatialContractResult(**info)
