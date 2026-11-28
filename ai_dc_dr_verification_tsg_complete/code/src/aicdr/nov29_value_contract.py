"""Certified native-quadratic value constraints for discrete task quotations.

The original spatial MILP supplies every workload/risk/network row unchanged.
Convex generation cost is bounded by tangent and secant envelopes. The lower
quote uses a feasible economic-dispatch policy; the upper quote relaxes that
policy's network constraints and uses the unconstrained economic cost bound.
"""
from __future__ import annotations

from dataclasses import dataclass
import time
from types import SimpleNamespace
import warnings

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from . import spatial_contract as original


@dataclass
class ScheduleProgram:
    matrix: object
    lower: np.ndarray
    upper: np.ndarray
    variable_lower: np.ndarray
    variable_upper: np.ndarray
    integer: np.ndarray
    owners: np.ndarray
    destinations: np.ndarray
    starts: np.ndarray
    blocks: list
    aggregate: list
    resource: np.ndarray
    references: np.ndarray
    estimate: np.ndarray
    runtime: np.ndarray
    power: np.ndarray
    event: np.ndarray
    n_sites: int
    n_slots: int
    n_jobs: int
    slot_hours: float


def compile_schedule(*args, **kwargs):
    """Capture the frozen builder's solver interface without changing its rows.

    A single-process caller temporarily replaces only the final solver call;
    no source file, data or prior result is changed. Compilation performs no
    optimization and restores the original solver immediately.
    """
    release, deadline, runtime, origin, gpus, power, cost, capacity = map(np.asarray, args)
    runtime, origin = runtime.astype(int), origin.astype(int)
    ns, nj = runtime.shape
    nr, nt = cost.shape
    reserve = np.asarray(kwargs.get("reservation_runtime_slots", runtime.max(axis=0)), int)
    allowed = np.asarray(kwargs.get("allowed_sites", np.ones((nj, nr), bool)), bool)
    delay = np.asarray(kwargs.get("transfer_delay_slots", np.zeros((nr, nr))), int)
    volume = np.asarray(kwargs.get("transfer_size_mib", np.zeros(nj)), float)
    if np.any(np.asarray(kwargs.get("fixed_profile_scenarios_mw", 0)) != 0):
        raise ValueError("This quotation domain contains pending jobs only")
    captured = {}
    real_solver = original.milp
    def capture(objective, *, integrality, bounds, constraints, options):
        captured.update(matrix=constraints.A, lower=constraints.lb.copy(), upper=constraints.ub.copy(),
                        variable_lower=bounds.lb.copy(), variable_upper=bounds.ub.copy(), integer=integrality.copy())
        return SimpleNamespace(status=4, message="model compiled without optimization", x=None, mip_gap=None, mip_dual_bound=None)
    original.milp = capture
    try:
        original.solve_spatial_contract(*args, **{**kwargs, "maximize_response": True})
    finally:
        original.milp = real_solver
    owner, dest, start = [], [], []
    for j in range(nj):
        for d in np.flatnonzero(allowed[j]):
            for t in range(max(0, int(release[j])) + delay[origin[j], d], int(deadline[j] - reserve[j]) + 1):
                owner.append(j); dest.append(d); start.append(t)
    owner, dest, start = map(lambda x: np.asarray(x, int), (owner, dest, start))
    nx = len(start)
    blocks = []
    for s in range(ns):
        rows = np.concatenate([d * nt + np.arange(t, t + runtime[s, j]) for j, d, t in zip(owner, dest, start)])
        cols = np.repeat(np.arange(nx), runtime[s, owner])
        vals = np.repeat(power[s, owner], runtime[s, owner])
        blocks.append(sparse.csc_matrix((vals, (rows, cols)), shape=(nr * nt, nx)))
    aggregation = sparse.hstack([sparse.eye(nt)] * nr, format="csc")
    resource = (kwargs.get("waiting_cost_per_gpu_slot", 0.) * gpus[owner] * (start - release[owner]) +
                kwargs.get("migration_cost_per_mib", 0.) * volume[owner] * (dest != origin[owner]))
    return ScheduleProgram(**captured, owners=owner, destinations=dest, starts=start, blocks=blocks,
        aggregate=[aggregation @ block for block in blocks], resource=resource,
        references=np.asarray(kwargs["baseline_scenarios_mw"]), estimate=np.asarray(kwargs["estimated_baseline_mw"]),
        runtime=runtime, power=power, event=np.asarray(kwargs["event_mask"], bool),
        n_sites=nr, n_slots=nt, n_jobs=nj, slot_hours=float(kwargs.get("dt_h", .25)))


def quadratic_envelope(curvature, maximum, segments, upper):
    grid = np.linspace(0., float(maximum), int(segments) + 1)
    if upper:
        slopes = curvature * (grid[:-1] + grid[1:])
        intercepts = -curvature * grid[:-1] * grid[1:]
    else:
        slopes = 2 * curvature * grid
        intercepts = -curvature * grid**2
    error = curvature * (float(maximum) / segments)**2 / 4
    return slopes, intercepts, error


def solve_value_quote(program: ScheduleProgram, *, curvature, marginal_cost, reference_increment_bounds,
                      price=10., segments=24, bound="feasible", ed_network_matrix=None,
                      ed_network_limits=None, fixed_quantity=None, maximize_margin=False,
                      time_limit=60., minimum_margin=0.):
    """Solve one tangent upper bound or secant feasible quotation frontier.

    reference_increment_bounds contains certified lower/upper native reference
    costs relative to the same background-only constant. Feasible quotations
    use the lower reference bound and upper event-cost envelope. Global quote
    bounds use the upper reference cost and lower unconstrained event cost.
    """
    began = time.monotonic()
    if bound not in {"feasible", "upper"}:
        raise ValueError("bound must be feasible or upper")
    if maximize_margin and bound != "feasible":
        raise ValueError("Margin maximization requires a feasible policy")
    nx = len(program.starts)
    nbase = len(program.variable_lower)
    quote = nbase - 1
    ns, nt, nr = len(program.blocks), program.n_slots, program.n_sites
    event_cells = np.flatnonzero(np.tile(program.event, nr))
    closed_baseline = np.minimum(program.estimate, program.references.mean(axis=0)).reshape(-1)
    active = [int(cell) for cell in event_cells if closed_baseline[cell] > 1e-12]
    nclosed = ns * len(active)
    theta_start = nbase
    closed_start = theta_start + ns * nt
    margin_index = closed_start + 2 * nclosed
    nv = margin_index + int(maximize_margin)
    extra = nv - nbase
    lower = np.r_[program.variable_lower, np.zeros(extra)]
    upper = np.r_[program.variable_upper, np.full(extra, np.inf)]
    integers = np.r_[program.integer, np.zeros(extra, dtype=np.uint8)]
    if fixed_quantity is not None:
        lower[quote] = upper[quote] = float(fixed_quantity)
    matrix = sparse.hstack([program.matrix, sparse.csc_matrix((program.matrix.shape[0], extra))], format="csc")
    matrices, lows, ups = [matrix], [program.lower], [program.upper]
    new_rows, new_cols, new_vals, new_lower, new_upper = [], [], [], [], []
    def row(coefficients, lo=-np.inf, hi=np.inf):
        idx = len(new_lower)
        for col, value in coefficients.items():
            if value:
                new_rows.append(idx); new_cols.append(int(col)); new_vals.append(float(value))
        new_lower.append(lo); new_upper.append(hi)
    def coefficients(block, scale=1.):
        block = block.tocsr()
        return {int(c): float(v * scale) for c, v in zip(block.indices, block.data)}
    # Exact metered overlap guarantees the quoted volume is payable under
    # the unchanged frozen closed-meter rule for every planning scenario.
    for s in range(ns):
        closed_indices = []
        for k, cell in enumerate(active):
            positive = closed_start + 2 * (s * len(active) + k)
            binary = positive + 1
            integers[binary] = 1; upper[binary] = 1
            target = float(closed_baseline[cell])
            big = max(target, float(program.power[s].sum()) - target) + 1e-9
            profile = coefficients(program.blocks[s].getrow(cell))
            row({**profile, positive: 1.}, lo=target)
            row({**profile, positive: 1., binary: big}, hi=target + big)
            row({positive: 1., binary: -big}, hi=0.)
            closed_indices.append(positive)
        row({quote: 1., **{k: -program.slot_hours for k in closed_indices}}, hi=0.)
    approximation_errors = []
    for s in range(ns):
        maximum = float(program.power[s].sum())
        slopes, intercepts, error = quadratic_envelope(curvature, maximum, segments, upper=bound == "feasible")
        approximation_errors.append(float(error * nt * program.slot_hours))
        for t in range(nt):
            theta = theta_start + s * nt + t
            power_row = program.aggregate[s].getrow(t)
            for slope, intercept in zip(slopes, intercepts):
                row({**coefficients(power_row, slope), theta: -1.}, hi=-float(intercept))
        linear = np.asarray(np.asarray(marginal_cost) @ program.aggregate[s]).reshape(-1) * program.slot_hours
        cost_row = {int(i): float(v) for i, v in enumerate(linear + program.resource) if v}
        cost_row.update({theta_start + s * nt + t: program.slot_hours for t in range(nt)})
        cost_row[quote] = price
        if maximize_margin:
            cost_row[margin_index] = 1.
        reference = reference_increment_bounds[s, 0 if bound == "feasible" else 1]
        row(cost_row, hi=float(reference) - minimum_margin)
        if bound == "feasible" and ed_network_matrix is not None:
            network = sparse.csc_matrix(ed_network_matrix) @ program.blocks[s]
            padded = sparse.hstack([network, sparse.csc_matrix((network.shape[0], nv - nx))], format="csc")
            matrices.append(padded); lows.append(np.full(network.shape[0], -np.inf)); ups.append(np.asarray(ed_network_limits))
    appended = sparse.csc_matrix((new_vals, (new_rows, new_cols)), shape=(len(new_lower), nv))
    matrices.append(appended); lows.append(np.asarray(new_lower)); ups.append(np.asarray(new_upper))
    matrix = sparse.vstack(matrices, format="csc")
    lb, ub = np.concatenate(lows), np.concatenate(ups)
    objective = np.zeros(nv)
    objective[margin_index if maximize_margin else quote] = -1.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Unrecognized options detected.*")
        result = milp(objective, integrality=integers, bounds=Bounds(lower, upper),
                      constraints=LinearConstraint(matrix, lb, ub),
                      options={"threads": 1, "mip_rel_gap": 1e-7, "time_limit": time_limit})
    info = dict(status=int(result.status), message=result.message, optimal=result.status == 0,
        elapsed_seconds=time.monotonic() - began, feasible=False, bound=bound, segments=segments,
        original_rows=program.matrix.shape[0], total_rows=matrix.shape[0], candidate_blocks=nx,
        binary_variables=int(integers.sum()), native_cost_envelope_error_usd=max(approximation_errors),
        objective_upper_bound=-float(result.mip_dual_bound) if getattr(result, "mip_dual_bound", None) is not None else None)
    if result.x is None:
        return info, None
    weights = result.x[:nx]
    product = matrix @ result.x
    violation = float(max(np.maximum(lb - product, 0).max(), np.maximum(product - ub, 0).max()))
    selected = np.flatnonzero(weights > .5)
    if len(selected) != program.n_jobs or np.max(abs(weights - np.rint(weights))) > 1e-6:
        info.update(constraint_violation=violation, assignment_valid=False)
        return info, None
    starts, destinations = np.zeros(program.n_jobs, int), np.zeros(program.n_jobs, int)
    starts[program.owners[selected]] = program.starts[selected]
    destinations[program.owners[selected]] = program.destinations[selected]
    profiles = np.stack([original.replay_schedule(starts, destinations, program.runtime[s], program.power[s],
                            n_sites=nr, n_slots=nt) for s in range(ns)])
    resource = float(program.resource @ np.rint(weights))
    aggregate = profiles.sum(axis=1)
    native_event_increment = program.slot_hours * (curvature * aggregate**2 + np.asarray(marginal_cost)[None] * aggregate).sum(axis=1)
    q = float(result.x[quote])
    native_margins_lower = reference_increment_bounds[:, 0] - native_event_increment - resource - price * q
    info.update(feasible=violation <= 1e-6, constraint_violation=violation, quantity_mwh=q,
                resource_cost_usd=resource, minimum_native_margin_lower_usd=float(native_margins_lower.min()),
                margin_objective_usd=float(result.x[margin_index]) if maximize_margin else None,
                mip_gap=float(result.mip_gap), starts=starts.tolist(), destinations=destinations.tolist())
    arrays = dict(starts=starts, destinations=destinations, returned_profiles_mw=profiles,
                  native_margin_lower_usd=native_margins_lower, native_event_increment_usd=native_event_increment,
                  quantity_mwh=np.asarray(q), resource_cost_usd=np.asarray(resource))
    return info, arrays
