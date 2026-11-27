"""Frozen affine-policy admission rows and independent all-outage SCED replay."""
from contextlib import contextmanager
import warnings

import numpy as np
from scipy import sparse

from aicdr import optimization
from aicdr.optimization import (
    build_n1_security_factors, power_system_from_ppc, solve_n1_sced,
)
from pypower.case9 import case9


@contextmanager
def single_thread_dispatch():
    original = optimization.linprog
    def bounded(*args, **kwargs):
        kwargs["options"] = {**kwargs.get("options", {}), "threads": 1}
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Unrecognized options detected.*")
            return original(*args, **kwargs)
    optimization.linprog = bounded
    try:
        yield
    finally:
        optimization.linprog = original


class FrozenNetwork:
    """One public benchmark and a complete frozen load-profile valuation cache.

    The workload power supplied here is already in benchmark MW. No additional
    conversion, fitting or workload projection occurs in this class.
    """
    def __init__(self, event_mask, *, branch_rating_factor=1., background_event=.8,
                 background_recovery=.5, site_buses=(4, 5, 7, 8)):
        ppc = case9()
        ppc["branch"][:, 5] *= branch_rating_factor
        self.system = power_system_from_ppc(ppc)
        self.security = build_n1_security_factors(self.system)
        self.event = np.asarray(event_mask, bool)
        self.site_buses = np.asarray(site_buses, int)
        self.base_load = self.system.bus[:, 2, None] * np.where(
            self.event, background_event, background_recovery)[None, :]
        self.cache = {}
        self.n_slots = len(self.event)
        self.n_sites = len(self.site_buses)
        self.credible_outages = int(self.security[3])
        self.excluded_islanding_outages = int(len(self.system.branch) - self.credible_outages)
        self.full_value_scope = "all event and recovery slots through latest declared deadline"

    def dispatch(self, load):
        key = np.round(np.asarray(load), 10).tobytes()
        if key not in self.cache:
            try:
                with single_thread_dispatch():
                    self.cache[key] = solve_n1_sced(self.system, np.asarray(load), security_factors=self.security)
            except RuntimeError as error:
                self.cache[key] = str(error)
        return self.cache[key]

    def affine_rows(self):
        """Exact rows for a headroom-proportional, fixed participation policy.

        The base and all finite non-islanding N-1 PTDF rows are imposed at
        every time step, together with generator headroom. They certify this
        affine dispatch policy; a separate optimal redispatch values the plan.
        """
        system = self.system
        factors = np.vstack([system.ptdf, self.security[0]])
        rating = np.r_[system.branch[:, 5], self.security[1]]
        cg = np.zeros((len(system.bus), len(system.gen)))
        cg[system.gen_bus, np.arange(len(system.gen))] = 1.
        site_map = np.zeros((len(system.bus), self.n_sites))
        site_map[self.site_buses, np.arange(self.n_sites)] = 1.
        matrices, limits = [], []
        slot_cost = np.zeros((self.n_sites, self.n_slots))
        for t in range(self.n_slots):
            dispatch = self.dispatch(self.base_load[:, t])
            if isinstance(dispatch, str):
                raise RuntimeError("the predeclared background network is infeasible: " + dispatch)
            headroom = np.maximum(system.gen[:, 8] - dispatch.generation_mw, 0)
            if headroom.sum() <= 1e-10:
                raise RuntimeError("the frozen dispatch has no positive generation headroom")
            participation = headroom / headroom.sum()
            affine = cg @ participation[:, None] @ np.ones((1, self.n_sites)) - site_map
            coefficients = factors @ affine
            initial_flow = factors @ (cg @ dispatch.generation_mw - self.base_load[:, t])
            local = np.vstack([coefficients, -coefficients, np.ones((1, self.n_sites))])
            ub = np.r_[rating - initial_flow, rating + initial_flow, headroom.sum()]
            if ub.min() < -1e-6:
                raise RuntimeError("the frozen background dispatch violates its security rows")
            # Multiplication by an exact sparse site/time selector adds no
            # approximation and makes flattening conventions explicit.
            selector = sparse.csc_matrix((np.ones(self.n_sites),
                         (np.arange(self.n_sites), np.arange(self.n_sites) * self.n_slots + t)),
                         shape=(self.n_sites, self.n_sites * self.n_slots))
            matrices.append(sparse.csc_matrix(local) @ selector)
            limits.append(np.maximum(ub, 0.))  # only removes LP roundoff at a binding row
            slot_cost[:, t] = dispatch.lmp_per_mwh[self.site_buses]
        return sparse.vstack(matrices, format="csc"), np.concatenate(limits), slot_cost

    def value(self, baseline, event_profile, *, operator_cost=0., payment_rate=0.,
              claimed_credit_mwh=0.):
        b = np.asarray(baseline, float)
        x = np.asarray(event_profile, float)
        if b.shape != (self.n_sites, self.n_slots) or x.shape != b.shape:
            raise ValueError("the complete frozen schedule horizon is required")
        costs = [[], []]
        maximum_loading = 0.
        failures = []
        for role, profile in enumerate((b, x)):
            for t in range(self.n_slots):
                load = self.base_load[:, t].copy()
                np.add.at(load, self.site_buses, profile[:, t])
                dispatch = self.dispatch(load)
                if isinstance(dispatch, str):
                    failures.append({"role": "baseline" if role == 0 else "event", "slot": t,
                                     "message": dispatch})
                    costs[role].append(np.nan)
                else:
                    costs[role].append(dispatch.objective)
                    maximum_loading = max(maximum_loading, dispatch.max_loading,
                                          dispatch.max_post_contingency_loading)
        cost0, cost1 = (np.asarray(v) for v in costs)
        full_saving = float(np.sum(cost0 - cost1) * .25)
        event_saving = float(np.sum((cost0 - cost1)[self.event]) * .25)
        payment = float(payment_rate * claimed_credit_mwh)
        net = full_saving - operator_cost - payment
        return dict(n1_feasible=not failures, n1_failed_slots=len(failures),
                    n1_maximum_loading=maximum_loading,
                    n1_full_horizon_saving_usd=full_saving,
                    n1_event_only_saving_usd=event_saving,
                    n1_recovery_cost_usd=event_saving - full_saving,
                    payment_usd=payment, operator_cost_usd=float(operator_cost),
                    n1_net_value_usd=net,
                    social_surplus_usd=full_saving - operator_cost,
                    payer_net_usd=full_saving - payment,
                    n1_positive_value_admitted=bool(not failures and net > 1e-8),
                    n1_failures=failures)
