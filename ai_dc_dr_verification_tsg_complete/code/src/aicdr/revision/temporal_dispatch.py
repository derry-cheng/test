"""Horizon-wide preventive quadratic dispatch and independently checked dual cuts.

All powers are MW, ramp rates are MW/hour and interval length is hours.
The endpoints are physical, shared initial/terminal generation states, not
independently optimized endpoint values. No power or load is rounded for reuse.
"""
from __future__ import annotations
import numpy as np
from scipy import sparse
import clarabel
from aicdr.certified_dispatch_contract import DispatchOracle


class TemporalDispatchOracle(DispatchOracle):
    def __init__(self, network, *, initial_generation_mw, terminal_generation_mw,
                 ramp_up_mw_per_hour, ramp_down_mw_per_hour, dt=.25):
        super().__init__(network)
        self.dt = float(dt)
        self.initial = np.asarray(initial_generation_mw, float)
        self.terminal = np.asarray(terminal_generation_mw, float)
        self.ramp_up = np.asarray(ramp_up_mw_per_hour, float)*self.dt
        self.ramp_down = np.asarray(ramp_down_mw_per_hour, float)*self.dt
        n = len(self.a)
        for value in (self.initial, self.terminal, self.ramp_up, self.ramp_down):
            if value.shape != (n,) or not np.isfinite(value).all():
                raise ValueError('Finite per-generator endpoints and ramp rates required')
        if self.dt <= 0 or min(self.ramp_up.min(),self.ramp_down.min()) < 0:
            raise ValueError('Positive interval and nonnegative ramp limits required')
        self.temporal_cache = {}
        self._temporal_solver = None
        self._build(network.n_slots)
        # A common constant cancels exactly from every baseline/event comparison.
        # Keeping the original background constant avoids an unnecessary oracle.

    def generation_rows(self, n_slots):
        """Return R g in [lower, upper], g is time-major."""
        ng = len(self.a)
        if n_slots < 1:
            raise ValueError('At least one interval is required')
        eye = sparse.eye(ng, format='csc')
        if n_slots > 1:
            diff = sparse.diags([-np.ones(n_slots-1),np.ones(n_slots-1)],
                                [0,1],shape=(n_slots-1,n_slots),format='csc')
            middle = sparse.kron(diff,eye,format='csc')
        else:
            middle = sparse.csc_matrix((0,ng))
        first = sparse.hstack([eye,sparse.csc_matrix((ng,(n_slots-1)*ng))],format='csc')
        last = sparse.hstack([sparse.csc_matrix((ng,(n_slots-1)*ng)),eye],format='csc')
        matrix = sparse.vstack([first,middle,last],format='csc')
        lower = np.r_[self.initial-self.ramp_down,
                      np.tile(-self.ramp_down,n_slots-1), self.terminal-self.ramp_up]
        upper = np.r_[self.initial+self.ramp_up,
                      np.tile(self.ramp_up,n_slots-1), self.terminal+self.ramp_down]
        return matrix,lower,upper

    def _build(self, nt):
        ng = len(self.a)
        self._nt = nt
        self._balance = sparse.kron(sparse.eye(nt),np.ones((1,ng)),format='csc')
        local = sparse.kron(sparse.eye(nt),self.constraints_a,format='csc')
        r,lo,hi = self.generation_rows(nt)
        self._ineq = sparse.vstack([local,r,-r],format='csc')
        self._temporal_a = sparse.vstack([self._balance,self._ineq],format='csc')
        self._ramp_rhs = np.r_[hi,-lo]
        self._nlocal = local.shape[0]
        self._cost_a = np.tile(self.a,nt)*self.dt
        self._cost_b = np.tile(self.b,nt)*self.dt
        self._cost_c = float(nt*self.c.sum()*self.dt)
        self._temporal_p = sparse.diags(2*self._cost_a,format='csc')
        self._temporal_cones = [clarabel.ZeroConeT(nt),clarabel.NonnegativeConeT(self._ineq.shape[0])]

    def trajectory(self, profile, dt=.25):
        profile = np.asarray(profile,float)
        if profile.shape != (self.source.n_sites,self._nt) or abs(dt-self.dt)>1e-12:
            raise ValueError('The frozen complete horizon and interval must be retained')
        if not np.isfinite(profile).all() or np.any(profile < -1e-10):
            raise ValueError('Finite nonnegative workload power required')
        key = profile.tobytes()
        if key in self.temporal_cache:
            return self.temporal_cache[key]
        pointwise = super().trajectory(profile, dt)
        r,lo,hi = self.generation_rows(self._nt)
        vector = pointwise['generation'].T.ravel()
        ramp_residual = max(float(np.maximum(lo-r@vector,0).max()),
                            float(np.maximum(r@vector-hi,0).max()))
        if ramp_residual <= 1e-7:
            # Separable optimum plus feasible temporal rows satisfies the full
            # convex problem. Its dual remains feasible with zero ramp prices.
            pointwise.update(maximum_ramp_residual_mw=ramp_residual,
                initial_generation_mw=self.initial.copy(),terminal_generation_mw=self.terminal.copy(),
                temporal_method='verified_separable_KKT')
            self.temporal_cache[key]=pointwise
            return pointwise
        loads = self.source.base_load.copy()
        np.add.at(loads,self.source.site_buses,profile)
        demands = loads.sum(axis=0)
        flows = self.factors @ loads
        local_rhs = np.concatenate([self.rating[:,None]+flows,self.rating[:,None]-flows,
                                    np.tile(self.system.gen[:,8,None],(1,self._nt)),
                                    np.tile(-self.system.gen[:,9,None],(1,self._nt))],axis=0).T.ravel()
        rhs = np.r_[local_rhs,self._ramp_rhs]
        bb = np.r_[demands,rhs]
        if self._temporal_solver is None:
            self._temporal_solver = clarabel.DefaultSolver(self._temporal_p,self._cost_b,
                self._temporal_a,bb,self._temporal_cones,self._settings)
        else:
            self._temporal_solver.update(b=bb)
        answer = self._temporal_solver.solve()
        self.qp_calls += 1
        if str(answer.status) not in ('Solved','AlmostSolved'):
            raise RuntimeError('Temporal preventive dispatch: '+str(answer.status))
        generation = np.asarray(answer.x)
        nu = np.asarray(answer.z[:self._nt])
        mu = np.maximum(np.asarray(answer.z[self._nt:]),0.)
        linear = self._cost_b+self._balance.T@nu+self._ineq.T@mu
        dual = self._cost_c-nu@demands-mu@rhs-np.sum(linear**2/(4*self._cost_a))
        primal = float(self._cost_c+np.sum(self._cost_a*generation**2+self._cost_b*generation))
        nf = len(self.rating)
        local_mu = mu[:self._nlocal].reshape(self._nt,-1)
        gradient = -nu[None,:]-self.factors.T@(local_mu[:,:nf]-local_mu[:,nf:2*nf]).T
        residual = max(float(np.maximum(self._ineq@generation-rhs,0).max()),
                       float(abs(self._balance@generation-demands).max()))
        r,lo,hi = self.generation_rows(self._nt)
        ramp_residual = max(float(np.maximum(lo-r@generation,0).max()),
                            float(np.maximum(r@generation-hi,0).max()))
        if residual>2e-6 or dual>primal+2e-6:
            raise ArithmeticError('Temporal primal/dual witness did not pass independent equations')
        constant = float(self.background_cost.sum()*dt)
        item = dict(lower=float(dual-constant-1e-7),upper=float(primal-constant),
                    gradient=gradient[self.source.site_buses],generation=generation.reshape(self._nt,-1).T,
                    max_qp_gap=float(primal-dual+1e-7),max_network_residual=residual,
                    maximum_ramp_residual_mw=ramp_residual,
                    initial_generation_mw=self.initial.copy(),terminal_generation_mw=self.terminal.copy())
        self.temporal_cache[key] = item
        return item
