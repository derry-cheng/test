"""Shared-task support functions for physically certified response.

The same uncertain task power appears in reference and response. Its incidence
is subtracted BEFORE applying the support function. This preserves cancellation
of common work. Inputs are bounds, not fitted probabilities: empirical coverage
and external measurement validity must be established separately.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy import sparse

@dataclass(frozen=True)
class CreditEnvelope:
    cell_lower_mw: np.ndarray
    cell_safe_mw: np.ndarray
    independent_safe_mw: np.ndarray
    signed_lower_mwh: float
    signed_nominal_mwh: float
    common_error_saved_mwh: float
    slot_hours: float
    measurement_scope: str


def _finite_vector(x, name, length=None):
    v = np.asarray(x, dtype=float)
    if v.ndim != 1 or not np.isfinite(v).all() or (length is not None and len(v) != length):
        raise ValueError(f"{name} must be an aligned finite vector")
    return v


def task_maps(reference_starts, reference_sites, event_starts, event_sites,
              runtime_slots, *, n_sites: int, n_slots: int, service_mask=None):
    """Return nonnegative slot-by-task occupancy maps on participating cells.

    No fractional tasks, clipping of incomplete jobs, or hidden horizon extension
    is permitted. Duration and schedule are closed observations when this map is
    used for final settlement; planning must use its own declared trajectories.
    """
    vectors = [np.asarray(x) for x in (reference_starts, reference_sites, event_starts,
                                     event_sites, runtime_slots)]
    n = len(vectors[0])
    for v in vectors:
        if v.shape != (n,) or not np.isfinite(v).all() or np.any(v != np.rint(v)):
            raise ValueError("Task maps require aligned integer-valued vectors")
    rs, rd, es, ed, rt = [v.astype(np.int64) for v in vectors]
    if n_sites < 1 or n_slots < 1 or np.any(rt < 1):
        raise ValueError("Positive sites, horizon, and runtimes are required")
    if any(np.any(v < 0) for v in (rs, rd, es, ed)) or np.any(rd >= n_sites) or np.any(ed >= n_sites):
        raise ValueError("Invalid start or destination")
    if np.any(rs + rt > n_slots) or np.any(es + rt > n_slots):
        raise ValueError("The complete execution and recovery horizon is required")
    mask = np.ones(n_sites*n_slots, bool) if service_mask is None else np.asarray(service_mask, bool).ravel()
    if mask.size != n_sites*n_slots:
        raise ValueError("Service mask must cover every site/slot")
    def build(starts, sites):
        rows = np.concatenate([sites[j]*n_slots + np.arange(starts[j], starts[j]+rt[j]) for j in range(n)]) if n else np.array([], int)
        cols = np.repeat(np.arange(n), rt)
        m = sparse.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n_sites*n_slots, n))
        return m[mask]
    return build(rs, rd), build(es, ed)


def certify_box(reference_map, event_map, nominal_power_mw, radius_power_mw,
                *, slot_hours=.25, boundary_deficit_mw=None,
                measurement_scope="task-replay") -> CreditEnvelope:
    """Exact cellwise safe-credit maxima over a shared task-power box.

    For D=A0-A1, min D_i p = D_i p_bar - |D_i| r.  A nonnegative
    boundary deficit covers missing components and differential metering error.
    The signed-energy lower bound applies the support function AFTER summing
    the participating rows; this is exact for the same rectangular task box.
    """
    a, b = sparse.csr_matrix(reference_map, dtype=float), sparse.csr_matrix(event_map, dtype=float)
    if a.shape != b.shape or not np.isfinite(a.data).all() or not np.isfinite(b.data).all():
        raise ValueError("Aligned finite reference/event maps are required")
    if np.any(a.data < 0) or np.any(b.data < 0) or slot_hours <= 0:
        raise ValueError("Incidence maps are nonnegative and interval length is positive")
    p = _finite_vector(nominal_power_mw, "nominal_power_mw", a.shape[1])
    r = _finite_vector(radius_power_mw, "radius_power_mw", len(p))
    if np.any(p < 0) or np.any(r < 0) or np.any(r > p + 1e-14):
        raise ValueError("The task-power box must be nonnegative")
    d = np.zeros(a.shape[0]) if boundary_deficit_mw is None else _finite_vector(boundary_deficit_mw, "boundary_deficit_mw", a.shape[0])
    if np.any(d < 0):
        raise ValueError("Boundary deficit must be nonnegative")
    diff = (a-b).tocsr(); diff.eliminate_zeros()
    center = np.asarray(diff @ p).ravel()
    coupled_radius = np.asarray(abs(diff) @ r).ravel()
    independent_radius = np.asarray((a+b) @ r).ravel()
    lower = center - coupled_radius - d
    signed_row = np.asarray(diff.sum(axis=0)).ravel()
    signed = float((signed_row @ p - np.abs(signed_row) @ r - d.sum()) * slot_hours)
    return CreditEnvelope(lower, np.maximum(lower, 0.),
        np.maximum(center-independent_radius-d, 0.), signed,
        float(center.sum()*slot_hours),
        float((independent_radius-coupled_radius).sum()*slot_hours),
        float(slot_hours), str(measurement_scope))


def largest_quote(envelope: CreditEnvelope, invoice_ceiling_mw, margin_before_payment_usd,
                  energy_price_usd_mwh, *, offered_limit_mwh=np.inf,
                  minimum_margin_usd=0.) -> float:
    """Maximum fully certified quantity of this fixed physical witness.

    Feasibility is exactly the intersection of signed delivery, cellwise safe
    payable credit, the full-cycle margin, and the offered quantity ceiling.
    """
    cap = _finite_vector(invoice_ceiling_mw, "invoice_ceiling_mw", len(envelope.cell_safe_mw))
    if np.any(cap < 0) or not np.isfinite(margin_before_payment_usd) or energy_price_usd_mwh <= 0:
        raise ValueError("Finite nonnegative credit and positive price required")
    if offered_limit_mwh < 0 or minimum_margin_usd < 0:
        raise ValueError("Nonnegative quotation and margin limits required")
    payable = float(np.minimum(cap, envelope.cell_safe_mw).sum()*envelope.slot_hours)
    economic = (margin_before_payment_usd-minimum_margin_usd)/energy_price_usd_mwh
    return max(0., min(envelope.signed_lower_mwh, payable, float(economic), float(offered_limit_mwh)))


def task_age_maps(reference_starts, reference_sites, event_starts, event_sites,
                  runtime_slots, *, n_sites, n_slots, service_mask=None):
    """Map measured task-age power coordinates into reference and response.

    One coordinate is retained for every occupied task-age slot, so interval
    peaks and ramps are preserved. The same age coordinate is shared across
    reference/response, conditional on the declared site-transfer power model.
    """
    # Reuse the strict horizon, integer, and domain validation of task_maps.
    task_maps(reference_starts,reference_sites,event_starts,event_sites,runtime_slots,
              n_sites=n_sites,n_slots=n_slots,service_mask=service_mask)
    rs,rd,es,ed,rt=[np.asarray(x,int) for x in (reference_starts,reference_sites,event_starts,event_sites,runtime_slots)]
    n=int(rt.sum());mask=np.ones(n_sites*n_slots,bool) if service_mask is None else np.asarray(service_mask,bool).ravel()
    offsets=np.r_[0,np.cumsum(rt)]
    def build(starts,sites):
        rows=np.concatenate([sites[j]*n_slots+starts[j]+np.arange(rt[j]) for j in range(len(rt))]) if len(rt) else np.array([],int)
        return sparse.csr_matrix((np.ones(n),(rows,np.arange(n))),shape=(n_sites*n_slots,n))[mask]
    return build(rs,rd),build(es,ed),offsets
