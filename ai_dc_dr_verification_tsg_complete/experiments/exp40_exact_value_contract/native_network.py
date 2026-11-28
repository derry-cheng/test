"""Native quadratic N-1 dispatch, primal/dual cost bounds and ED policy rows."""
from __future__ import annotations

import numpy as np
from scipy import sparse


class NativeNetwork:
    def __init__(self, frozen_network):
        self.source = frozen_network
        self.system = system = frozen_network.system
        self.factors = np.vstack([system.ptdf, frozen_network.security[0]])
        self.rating = np.r_[system.branch[:, 5], frozen_network.security[1]]
        self.cg = np.zeros((len(system.bus), len(system.gen)))
        self.cg[system.gen_bus, np.arange(len(system.gen))] = 1.
        if not np.all(system.gencost[:, 0] == 2) or not np.all(system.gencost[:, 3] == 3):
            raise ValueError("Native dispatch requires the original convex quadratic generator costs")
        self.a, self.b, self.c = system.gencost[:, 4:7].T
        if np.any(self.a <= 0):
            raise ValueError("The reduced economic dispatch assumes positive quadratic coefficients")
        self.curvature = 1 / np.sum(1 / self.a)
        self.linear = self.curvature * np.sum(self.b / self.a)
        self.participation = self.curvature / self.a
        self.offset = (self.linear - self.b) / (2 * self.a)
        self.marginal = 2 * self.curvature * frozen_network.base_load.sum(axis=0) + self.linear
        background_pg = self.offset[:, None] + self.participation[:, None] * frozen_network.base_load.sum(axis=0)
        self.background_cost = (self.a[:, None] * background_pg**2 + self.b[:, None] * background_pg + self.c[:, None]).sum(axis=0)
        self.cache = {}
        self.constraints_a = np.vstack([self.factors @ self.cg, -self.factors @ self.cg,
                                      np.eye(len(self.a)), -np.eye(len(self.a))])

    def dispatch(self, nodal):
        nodal = np.asarray(nodal, float)
        key = nodal.tobytes()
        if key in self.cache:
            return self.cache[key]
        demand = float(nodal.sum())
        bounds = np.r_[self.rating + self.factors @ nodal, self.rating - self.factors @ nodal,
                       self.system.gen[:, 8], -self.system.gen[:, 9]]
        pg = self.offset + self.participation * demand
        violation = float(np.maximum(self.constraints_a @ pg - bounds, 0).max())
        if violation <= 1e-9:
            primal = float(np.sum(self.a * pg**2 + self.b * pg + self.c))
            result = dict(pg=pg, primal_cost=primal, dual_cost=primal - 1e-9,
                          primal_dual_gap=1e-9, constraint_violation=violation, method="analytic_KKT")
        else:
            import cvxpy as cp
            p = cp.Variable(len(pg))
            constraints = [self.constraints_a @ p <= bounds, cp.sum(p) == demand]
            problem = cp.Problem(cp.Minimize(cp.sum(cp.multiply(self.a, cp.square(p)) + cp.multiply(self.b, p) + self.c)), constraints)
            problem.solve(solver="CLARABEL", tol_gap_abs=1e-8, tol_gap_rel=1e-10, tol_feas=1e-10, max_iter=200)
            if p.value is None or problem.status not in {"optimal", "optimal_inaccurate"}:
                raise RuntimeError("Native N-1 QP dispatch failed: " + str(problem.status))
            pg = np.asarray(p.value)
            mu = np.maximum(np.asarray(constraints[0].dual_value), 0.)
            nu = float(constraints[1].dual_value)
            dual = float(self.c.sum() - mu @ bounds - nu * demand -
                         np.sum((self.b + self.constraints_a.T @ mu + nu)**2 / (4 * self.a)))
            primal = float(np.sum(self.a * pg**2 + self.b * pg + self.c))
            violation = max(float(np.maximum(self.constraints_a @ pg - bounds, 0).max()), abs(pg.sum() - demand))
            if violation > 1e-7 or dual > primal + 1e-7:
                raise RuntimeError("Native QP primal/dual certificate does not reconcile")
            result = dict(pg=pg, primal_cost=primal, dual_cost=dual, primal_dual_gap=primal-dual,
                          constraint_violation=violation, method="convex_QP_primal_dual")
        self.cache[key] = result
        return result

    def reference_bounds(self, references):
        bounds, generation = [], []
        background = float(self.background_cost.sum() * .25)
        max_gap, max_violation = 0., 0.
        for reference in references:
            costs, pgs = [], []
            for t in range(reference.shape[1]):
                nodal = self.source.base_load[:, t].copy()
                np.add.at(nodal, self.source.site_buses, reference[:, t])
                result = self.dispatch(nodal)
                costs.append([result["dual_cost"], result["primal_cost"]]); pgs.append(result["pg"])
                max_gap = max(max_gap, result["primal_dual_gap"])
                max_violation = max(max_violation, result["constraint_violation"])
            bounds.append(np.sum(costs, axis=0) * .25 - background)
            generation.append(np.asarray(pgs).T)
        return np.asarray(bounds), np.asarray(generation), dict(maximum_reference_qp_gap_usd_per_hour=max_gap,
                maximum_reference_network_violation_mw=max_violation, unique_reference_dispatches=len(self.cache))

    def affine_rows(self):
        nt, nr = self.source.n_slots, self.source.n_sites
        site_map = np.zeros((len(self.system.bus), nr))
        site_map[self.source.site_buses, np.arange(nr)] = 1.
        profile_response = self.cg @ self.participation[:, None] @ np.ones((1, nr)) - site_map
        flow_response = self.factors @ profile_response
        matrices, limits = [], []
        for t in range(nt):
            pg = self.offset + self.participation * self.source.base_load[:, t].sum()
            flow = self.factors @ (self.cg @ pg - self.source.base_load[:, t])
            generator_response = self.participation[:, None] @ np.ones((1, nr))
            local = np.vstack([flow_response, -flow_response, generator_response, -generator_response])
            rhs = np.r_[self.rating-flow, self.rating+flow, self.system.gen[:, 8]-pg, pg-self.system.gen[:, 9]]
            selector = sparse.csc_matrix((np.ones(nr), (np.arange(nr), np.arange(nr)*nt+t)), shape=(nr, nr*nt))
            matrices.append(sparse.csc_matrix(local) @ selector); limits.append(rhs)
        return sparse.vstack(matrices, format="csc"), np.concatenate(limits)

    def value(self, reference, profile):
        values, pg_roles = [], []
        for trajectory in [reference, profile]:
            costs, pgs = [], []
            for t in range(trajectory.shape[1]):
                nodal = self.source.base_load[:, t].copy()
                np.add.at(nodal, self.source.site_buses, trajectory[:, t])
                result = self.dispatch(nodal)
                costs.append(result["primal_cost"]); pgs.append(result["pg"])
            values.append(np.asarray(costs)); pg_roles.append(np.asarray(pgs).T)
        delta = (values[0] - values[1]) * .25
        return dict(full_saving_usd=float(delta.sum()), event_saving_usd=float(delta[self.source.event].sum()),
                    recovery_cost_usd=float(-delta[~self.source.event].sum())), np.stack(pg_roles)
