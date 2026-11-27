"""Independent paired replay and transparent credit-risk calibration.

Inputs to the replay scorer are reconstructed source outcomes. They are separate
from every forecasting interface. This module creates a semi-synthetic control
experiment, not a claim of observed utility-event counterfactuals.
"""
from __future__ import annotations
from dataclasses import dataclass
import heapq
import math
from typing import Any
import numpy as np
import pandas as pd
from scipy.optimize import minimize


def fcfs_schedule(release_seconds: np.ndarray, duration_seconds: np.ndarray,
                  requested_gpus: np.ndarray, job_ids: np.ndarray, capacity: int,
                  blocked_window: tuple[float, float] | None = None) -> np.ndarray:
    """Exact event-driven, nonpreemptive FCFS reference policy.

    This fixed reference scheduler is shared by the two potential outcomes. A
    dispatch pause changes admission times; it does not change work, GPU count,
    duration, power, or job ordering. No model prediction enters this function.
    """
    release = np.asarray(release_seconds, dtype=float)
    duration = np.asarray(duration_seconds, dtype=float)
    gpus = np.asarray(requested_gpus, dtype=int)
    if np.any(duration <= 0) or np.any(gpus <= 0) or np.any(gpus > capacity):
        raise ValueError("Each job requires a positive duration and fits the resource capacity")
    order = np.lexsort((np.asarray(job_ids), release))
    starts = np.empty(len(order), dtype=float)
    running: list[tuple[float, int, int]] = []
    used = 0
    now = 0.0
    for index in order:
        now = max(now, float(release[index]))
        while True:
            while running and running[0][0] <= now + 1e-9:
                _, _, freed = heapq.heappop(running)
                used -= freed
            if blocked_window is not None and blocked_window[0] <= now < blocked_window[1]:
                now = blocked_window[1]
                continue
            if used + int(gpus[index]) <= capacity:
                break
            if not running:
                raise RuntimeError("Resource accounting became inconsistent")
            now = max(now, running[0][0])
        starts[index] = now
        used += int(gpus[index])
        heapq.heappush(running, (now + float(duration[index]), int(index), int(gpus[index])))
    return starts


def slot_profile(start_seconds: np.ndarray, duration_seconds: np.ndarray,
                 energy_mwh: np.ndarray, slots: int = 96, slot_seconds: int = 900) -> np.ndarray:
    """Integrate constant job-average power exactly, including partial slots."""
    result = np.zeros(slots, dtype=float)
    difference = np.zeros(slots + 1, dtype=float)
    horizon = slots * slot_seconds
    for start, duration, energy in zip(start_seconds, duration_seconds, energy_mwh):
        if duration <= 0 or energy < 0:
            raise ValueError("Invalid replay duration or energy")
        end = float(start + duration)
        lo = max(0.0, float(start)); hi = min(float(horizon), end)
        if hi <= lo:
            continue
        power = float(energy) * 3600.0 / float(duration)
        first = min(slots - 1, int(lo // slot_seconds))
        last = min(slots - 1, int(np.nextafter(hi, -np.inf) // slot_seconds))
        if first == last:
            result[first] += power * (hi - lo) / slot_seconds
        else:
            result[first] += power * ((first + 1) * slot_seconds - lo) / slot_seconds
            result[last] += power * (hi - last * slot_seconds) / slot_seconds
            if last > first + 1:
                difference[first + 1] += power
                difference[last] -= power
    return result + np.cumsum(difference[:-1])


def maximum_gpu_use(starts: np.ndarray, duration: np.ndarray, gpus: np.ndarray) -> int:
    events = [(float(t), int(g)) for t, g in zip(starts, gpus)]
    events += [(float(t+d), -int(g)) for t, d, g in zip(starts, duration, gpus)]
    count = maximum = 0
    for _, delta in sorted(events, key=lambda e: (e[0], e[1])):
        count += delta
        maximum = max(maximum, count)
    return maximum


def credit_metrics(estimate: np.ndarray, no_event: np.ndarray, event: np.ndarray,
                   dt_hours: float = .25) -> dict[str, float]:
    """Use the paper's continuous energy-overlap precision, recall, and F1."""
    paid = np.maximum(np.asarray(estimate) - event, 0.0)
    response = np.maximum(np.asarray(no_event) - event, 0.0)
    overlap = np.minimum(paid, response).sum() * dt_hours
    paid_total = paid.sum() * dt_hours
    response_total = response.sum() * dt_hours
    precision = overlap / paid_total if paid_total > 0 else float("nan")
    recall = overlap / response_total if response_total > 0 else float("nan")
    f1 = 2 * overlap / (paid_total + response_total) if paid_total + response_total > 0 else float("nan")
    return {
        "mae_mw": float(np.mean(np.abs(estimate-no_event))),
        "rmse_mw": float(np.sqrt(np.mean((estimate-no_event)**2))),
        "nrmse": float(np.sqrt(np.mean((estimate-no_event)**2)) / max(float(np.mean(no_event)), 1e-12)),
        "false_credit_mwh": float(np.maximum(paid-response, 0).sum() * dt_hours),
        "under_credit_mwh": float(np.maximum(response-paid, 0).sum() * dt_hours),
        "paid_credit_mwh": float(paid_total), "true_response_mwh": float(response_total),
        "overlap_mwh": float(overlap), "precision": float(precision), "recall": float(recall), "f1": float(f1),
        "zero_credit_pair": int(paid_total + response_total == 0),
        "mean_no_event_mw": float(np.mean(no_event)),
    }


def tail_mean(values: np.ndarray, level: float = .9) -> float:
    values = np.asarray(values, dtype=float)
    count = max(1, int(np.ceil((1-level) * len(values))))
    return float(np.mean(np.sort(values)[-count:]))


def fit_reference_weights(candidates: np.ndarray, no_event: np.ndarray, event: np.ndarray,
                          total_budget: float | None = None, tail_budget: float | None = None,
                          level: float = .9) -> dict[str, Any]:
    """Convex finite-sample MSE fit with optional mean/CVaR false-credit bounds.

    candidates has shape (days, region, event-slot, candidates).  The risk is
    max(bhat-max(b0,m),0), so total and empirical CVaR are convex in the simplex
    weights. The supplied budgets are calibration-policy inputs.
    """
    c = np.asarray(candidates, dtype=float)
    truth = np.asarray(no_event, dtype=float)
    threshold = np.maximum(no_event, event)
    n = c.shape[-1]
    scale = max(float(np.mean(truth)), 1e-9)
    matrix = c.reshape(-1, n) / scale
    target = truth.reshape(-1) / scale
    risk_scale = max(scale * .25 * np.prod(c.shape[1:-1]), 1e-12)
    tail_count = max(1, int(np.ceil((1-level)*len(c))))

    def objective(w):
        error = matrix @ w - target
        return float(np.mean(error**2))

    def objective_jac(w):
        return 2 * matrix.T @ (matrix @ w-target) / len(target)

    def losses(w):
        raw = np.tensordot(c, w, axes=([-1],[0])) - threshold
        active = raw > 0
        values = np.maximum(raw, 0).sum(axis=(1,2)) * .25
        grad = (c * active[...,None]).sum(axis=(1,2)) * .25
        return values, grad

    constraints = [{"type": "eq", "fun": lambda w: w.sum()-1, "jac": lambda w: np.ones(n)}]
    if total_budget is not None:
        constraints.append({"type": "ineq", "fun": lambda w: (total_budget-losses(w)[0].mean())/risk_scale,
                            "jac": lambda w: -losses(w)[1].mean(axis=0)/risk_scale})
    if tail_budget is not None:
        def tail_value(w):
            values, grad = losses(w)
            tail = np.argsort(values, kind="stable")[-tail_count:]
            return float(values[tail].mean()), grad[tail].mean(axis=0)
        constraints.append({"type": "ineq", "fun": lambda w: (tail_budget-tail_value(w)[0])/risk_scale,
                            "jac": lambda w: -tail_value(w)[1]/risk_scale})
    result = minimize(objective, np.full(n, 1/n), jac=objective_jac, method="SLSQP",
                      bounds=[(0,1)]*n, constraints=constraints,
                      options={"ftol": 1e-11, "maxiter": 1000})
    w = np.maximum(result.x, 0); w /= w.sum()
    risk, _ = losses(w)
    mean = float(risk.mean()); tail = float(np.mean(np.sort(risk)[-tail_count:]))
    violation = max(0.0, mean-total_budget if total_budget is not None else 0.0,
                    tail-tail_budget if tail_budget is not None else 0.0)
    if not result.success or violation > 1e-8:
        raise RuntimeError(f"Risk calibration failed: {result.message}; violation={violation}")
    return {"weights": w.tolist(), "objective": objective(w), "calibration_mean_false_mwh": mean,
            "calibration_tail_false_mwh": tail, "total_budget": total_budget, "tail_budget": tail_budget,
            "solver_success": bool(result.success), "iterations": int(result.nit), "maximum_violation_mwh": violation,
            "guarantee": "constraints checked on the finite calibration scenarios only"}


def paired_bootstrap_intervals(daily: pd.DataFrame, main: str, comparators: list[str],
                               resamples: int = 2000, seed: int = 34017,
                               block_length: int = 7) -> pd.DataFrame:
    """Paired seven-day moving-block primary CI and iid-day sensitivity.

    The block length is the frozen model-update period. F1 is re-aggregated from
    overlap and credit energy in every bootstrap sample, not averaged by day.
    """
    a=daily[(daily.method==main)&(daily.split=="evaluation_retrospective")].sort_values("day")
    n=len(a);rng=np.random.default_rng(seed)
    blocks=rng.integers(0,n-block_length+1,size=(resamples,int(np.ceil(n/block_length))))
    moving=(blocks[...,None]+np.arange(block_length)).reshape(resamples,-1)[:,:n]
    iid=rng.integers(0,n,size=(resamples,n))
    rows=[]
    for comparator in comparators:
        b=daily[(daily.method==comparator)&(daily.split=="evaluation_retrospective")].sort_values("day")
        if not np.array_equal(a.day,b.day):
            raise ValueError("Paired bootstrap methods must have the same days")
        for scheme,index in [("moving_block_7_primary",moving),("iid_day_sensitivity",iid)]:
            observed_index=np.arange(n)[None,:]
            for metric in ["false_credit_mwh","under_credit_mwh","f1","nrmse","tail90_false_credit_mwh"]:
                def value(frame,ii):
                    if metric=="tail90_false_credit_mwh":
                        count=max(1,int(np.ceil(.1*n)))
                        return np.sort(frame.false_credit_mwh.to_numpy()[ii],axis=1)[:,-count:].mean(axis=1)
                    if metric=="f1":
                        numerator=2*frame.overlap_mwh.to_numpy()[ii].sum(axis=1)
                        denominator=(frame.paid_credit_mwh+frame.true_response_mwh).to_numpy()[ii].sum(axis=1)
                        return np.divide(numerator,denominator,out=np.full_like(numerator,np.nan),where=denominator>0)
                    if metric=="nrmse":
                        mse=(frame.rmse_mw.to_numpy()[ii]**2).mean(axis=1)
                        mean=frame.mean_no_event_mw.to_numpy()[ii].mean(axis=1)
                        return np.sqrt(mse)/np.maximum(mean,1e-12)
                    return frame[metric].to_numpy()[ii].mean(axis=1)
                samples=value(a,index)-value(b,index)
                observed=float((value(a,observed_index)-value(b,observed_index))[0])
                rows.append({"method":main,"comparator":comparator,"metric":metric,"difference":observed,
                             "ci95_low":float(np.nanquantile(samples,.025)),"ci95_high":float(np.nanquantile(samples,.975)),
                             "bootstrap_scheme":scheme,"block_length":block_length if scheme.startswith("moving") else 1,
                             "replicates":resamples,"defined_replicates":int(np.isfinite(samples).sum())})
    return pd.DataFrame(rows)
