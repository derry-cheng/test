"""Globally bounded task procurement with unrestricted preventive DC redispatch.

The master retains exact task/risk/payment constraints. A convex quadratic
network oracle supplies dual-feasible Benders cuts and primal feasible costs.
No participation-factor restriction or quadratic-cost interpolation is used.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import time
import warnings
import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp
import clarabel


class DispatchOracle:
    """Native quadratic N-1 dispatch with globally valid affine dual bounds."""
    def __init__(self, network):
        self.source = network
        self.system = system = network.system
        self.factors = np.vstack((system.ptdf, network.security[0]))
        self.rating = np.r_[system.branch[:, 5], network.security[1]]
        self.cg = np.zeros((len(system.bus), len(system.gen)))
        self.cg[system.gen_bus, np.arange(len(system.gen))] = 1.
        if np.any(system.gencost[:, 0] != 2) or np.any(system.gencost[:, 3] != 3):
            raise ValueError('Only the declared quadratic generator costs are supported')
        self.a, self.b, self.c = system.gencost[:, 4:7].T
        if np.any(self.a <= 0):
            raise ValueError('Strictly positive cost curvature is required')
        self.curvature = 1. / np.sum(1. / self.a)
        self.linear = self.curvature * np.sum(self.b / self.a)
        self.participation = self.curvature / self.a
        self.offset = (self.linear - self.b) / (2 * self.a)
        ng = len(self.a)
        self.constraints_a = np.vstack((self.factors @ self.cg, -self.factors @ self.cg,
                                       np.eye(ng), -np.eye(ng)))
        self._A = sparse.csc_matrix(np.vstack((np.ones(ng), self.constraints_a)))
        self._P = sparse.diags(2 * self.a, format='csc')
        self._cones = [clarabel.ZeroConeT(1), clarabel.NonnegativeConeT(len(self.constraints_a))]
        self._settings = clarabel.DefaultSettings()
        self._settings.verbose = False
        self._settings.max_iter = 200
        self._settings.max_threads = 1
        self._settings.tol_gap_abs = 1e-9
        self._settings.tol_gap_rel = 1e-11
        self._settings.tol_feas = 1e-10
        self._solver = None
        self.cache = {}
        self.qp_calls = 0
        self.analytic_calls = 0
        self.background_cost = np.asarray([self.dispatch(network.base_load[:, t])['primal_cost']
                                           for t in range(network.n_slots)])

    def dispatch(self, nodal):
        nodal = np.asarray(nodal, dtype=float)
        key = nodal.tobytes()
        if key in self.cache:
            return self.cache[key]
        demand = float(nodal.sum())
        rhs = np.r_[self.rating + self.factors @ nodal, self.rating - self.factors @ nodal,
                    self.system.gen[:, 8], -self.system.gen[:, 9]]
        pg = self.offset + self.participation * demand
        violation = float(np.maximum(self.constraints_a @ pg - rhs, 0).max())
        if violation <= 1e-9:
            nu = -float(2 * self.curvature * demand + self.linear)
            mu = np.zeros(len(rhs))
            self.analytic_calls += 1
            method = 'analytic_KKT'
        else:
            bb = np.r_[demand, rhs]
            if self._solver is None:
                self._solver = clarabel.DefaultSolver(self._P, self.b, self._A, bb,
                                                      self._cones, self._settings)
            else:
                self._solver.update(b=bb)
            answer = self._solver.solve()
            self.qp_calls += 1
            if str(answer.status) not in ('Solved', 'AlmostSolved'):
                raise RuntimeError('Preventive dispatch oracle: ' + str(answer.status))
            pg = np.asarray(answer.x)
            nu = float(answer.z[0])
            # Any nonnegative inequality duals and any equality dual are feasible
            # for the unconstrained Lagrangian quadratic minimization below.
            mu = np.maximum(np.asarray(answer.z[1:]), 0.)
            method = 'quadratic_dual'
        primal = float(np.sum(self.a * pg**2 + self.b * pg + self.c))
        dual = float(self.c.sum() - mu @ rhs - nu * demand -
                     np.sum((self.b + self.constraints_a.T @ mu + nu)**2 / (4 * self.a)))
        nf = len(self.rating)
        gradient = -nu * np.ones(len(nodal)) - self.factors.T @ (mu[:nf] - mu[nf:2*nf])
        violation = max(float(np.maximum(self.constraints_a @ pg-rhs, 0).max()),
                        abs(float(pg.sum())-demand))
        if violation > 2e-7 or dual > primal + 2e-7:
            raise ArithmeticError('Network oracle failed independent primal/dual checks')
        result = dict(pg=pg, primal_cost=primal, dual_cost=dual-1e-8,
                      nodal_gradient=gradient, primal_dual_gap=primal-dual+1e-8,
                      constraint_violation=violation, method=method)
        self.cache[key] = result
        return result

    def trajectory(self, profile, dt=.25):
        profile = np.asarray(profile, float)
        costs, gradients, generation = [], [], []
        gap = residual = 0.
        for t in range(profile.shape[1]):
            load = self.source.base_load[:, t].copy()
            np.add.at(load, self.source.site_buses, profile[:, t])
            item = self.dispatch(load)
            costs.append([item['dual_cost'], item['primal_cost']])
            gradients.append(item['nodal_gradient'][self.source.site_buses])
            generation.append(item['pg'])
            gap = max(gap, item['primal_dual_gap'])
            residual = max(residual, item['constraint_violation'])
        background = float(self.background_cost.sum() * dt)
        bounds = np.asarray(costs).sum(axis=0) * dt-background
        return dict(lower=float(bounds[0]), upper=float(bounds[1]),
                    gradient=np.asarray(gradients).T * dt,
                    generation=np.asarray(generation).T,
                    max_qp_gap=gap, max_network_residual=residual)


def solve_redispatch_quote(program, oracle, *, price=10., time_limit=30.,
                           absolute_gap=1e-4, relative_gap=1e-4,
                           max_iterations=30, fixed_quantity=None,
                           maximize_margin=False, minimum_margin=0., incumbent_witness=None):
    """Return certified incumbent/upper bound and the complete frozen witness.

    Every iteration solves a mixed-integer linear outer approximation.
    Exact convex dispatch supplies a feasible quantity and dual cost cuts.
    A timeout retains its bound and is never promoted to an optimal result.
    """
    start_clock = time.monotonic()
    if price <= 0 or time_limit <= 0:
        raise ValueError('Positive price and solve limit are required')
    if maximize_margin and fixed_quantity is None:
        raise ValueError('Margin optimization requires a fixed quantity')
    nx = len(program.starts)
    nbase = len(program.variable_lower)
    quote = nbase-1
    ns, nt, nr = len(program.blocks), program.n_slots, program.n_sites
    ng = len(oracle.a)
    event_cells = np.flatnonzero(program.service_mask.ravel())
    ceiling = np.minimum(program.estimate, program.references.mean(axis=0)).ravel()
    active = event_cells[ceiling[event_cells] > 1e-12]
    close0 = nbase
    gen0 = close0 + 2 * ns * len(active)
    theta0 = gen0 + ns * nt * ng
    margin_index = theta0 + ns
    nv = margin_index + int(maximize_margin)
    vlo = np.r_[program.variable_lower, np.zeros(nv-nbase)]
    vhi = np.r_[program.variable_upper, np.full(nv-nbase, np.inf)]
    integer = np.r_[program.integer, np.zeros(nv-nbase, dtype=np.uint8)]
    vlo[gen0:theta0] = np.tile(oracle.system.gen[:, 9], ns*nt)
    vhi[gen0:theta0] = np.tile(oracle.system.gen[:, 8], ns*nt)
    vlo[theta0:theta0+ns] = getattr(oracle,'master_cost_lower_bound',-float(oracle.background_cost.sum()*program.slot_hours))
    if fixed_quantity is not None:
        vlo[quote] = vhi[quote] = float(fixed_quantity)
    if maximize_margin:
        vlo[margin_index] = minimum_margin
    matrices = [sparse.hstack((program.matrix, sparse.csc_matrix((program.matrix.shape[0], nv-nbase))), format='csc')]
    lows, highs = [program.lower], [program.upper]
    rr, cc, vv, lb, ub = [], [], [], [], []
    def addrow(coeff, lower=-np.inf, upper=np.inf):
        rid = len(lb)
        for col, value in coeff.items():
            if value:
                rr.append(rid); cc.append(int(col)); vv.append(float(value))
        lb.append(lower); ub.append(upper)
    def spdict(row):
        row = sparse.csr_matrix(row)
        return {int(k): float(v) for k, v in zip(row.indices, row.data)}
    # Exact positive-part equality for the committed intersection ceiling.
    for s in range(ns):
        positions = []
        for i, cell in enumerate(active):
            pos = close0+2*(s*len(active)+i); bit = pos+1
            integer[bit] = 1; vhi[bit] = 1
            target = float(ceiling[cell])
            big = max(target, float(program.power[s].sum())-target)+1e-9
            row = spdict(program.blocks[s].getrow(cell))
            addrow({**row, pos: 1.}, lower=target)
            addrow({**row, pos: 1., bit: big}, upper=target+big)
            addrow({pos: 1., bit: -big}, upper=0.)
            positions.append(pos)
        addrow({quote: 1., **{k: -program.slot_hours for k in positions}}, upper=0.)
    def evaluate(profile, scenario):
        if hasattr(oracle,'scenario_trajectory'):
            return oracle.scenario_trajectory(profile,scenario)
        return oracle.trajectory(profile,program.slot_hours)
    reference = [oracle.reference_trajectory(p,s) if hasattr(oracle,'reference_trajectory') else evaluate(p,s) for s,p in enumerate(program.references)]
    for s in range(ns):
        row = {i: float(v) for i, v in enumerate(program.resource) if v}
        row.update({quote: price, theta0+s: 1.})
        if maximize_margin:
            row[margin_index] = 1.
        addrow(row, upper=reference[s]['upper']-(0. if maximize_margin else minimum_margin))
    matrices.append(sparse.csc_matrix((vv,(rr,cc)),shape=(len(lb),nv)))
    lows.append(np.asarray(lb));highs.append(np.asarray(ub))
    # Preventive generation is free to redispatch, subject to every finite outage.
    # Explicit row mapping: output t*nr+d reads input d*nt+t.
    permutation = sparse.csc_matrix((np.ones(nr*nt),
        (np.asarray([t*nr+d for d in range(nr) for t in range(nt)]),np.arange(nr*nt))),shape=(nr*nt,nr*nt))
    site_map = np.zeros((len(oracle.system.bus),nr))
    site_map[oracle.source.site_buses,np.arange(nr)] = 1.
    gflow = sparse.kron(sparse.eye(nt),oracle.factors@oracle.cg,format='csc')
    pflow = sparse.kron(sparse.eye(nt),oracle.factors@site_map,format='csc')@permutation
    gbalance = sparse.kron(sparse.eye(nt),np.ones((1,ng)),format='csc')
    baseflow = (oracle.factors@oracle.source.base_load).T.ravel()
    ratings = np.tile(oracle.rating,nt)
    for s in range(ns):
        p = program.blocks[s]
        def fullrow(x,g):
            return sparse.hstack((x,sparse.csc_matrix((x.shape[0],gen0-nx+s*nt*ng)),
                g,sparse.csc_matrix((x.shape[0],nv-(gen0+(s+1)*nt*ng)))),format='csc')
        matrices.extend([fullrow(-program.aggregate[s],gbalance),
                         fullrow(-pflow@p,gflow),fullrow(pflow@p,-gflow)])
        total = oracle.source.base_load.sum(axis=0)
        lows.extend([total,np.full(nt*len(ratings)//nt,-np.inf),np.full(nt*len(ratings)//nt,-np.inf)])
        highs.extend([total,ratings+baseflow,ratings-baseflow])
        if hasattr(oracle,'generation_rows'):
            transitions,tl,tu=oracle.generation_rows(nt)
            matrices.append(fullrow(sparse.csc_matrix((transitions.shape[0],nx)),transitions))
            lows.append(tl);highs.append(tu)
    static = sparse.vstack(matrices,format='csc')
    static_lo, static_hi = np.concatenate(lows),np.concatenate(highs)
    cut_rows, cut_rhs = [], []
    policy_cut_keys=set();policy_nogoods=set();policy_value_cut_count=0
    def add_cut(s, profile, value):
        coefficients = np.asarray(value['gradient'].ravel()@program.blocks[s]).ravel()
        row = sparse.lil_matrix((1,nv));row[0,:nx]=coefficients;row[0,theta0+s]=-1.
        rhs = float(np.sum(value['gradient']*profile)-value['lower'])
        cut_rows.append(row.tocsc());cut_rhs.append(rhs)
    def add_policy_value_cuts(selected,values):
        # Exact finite-domain cuts concern the declared deterministic AC policy,
        # not globally optimal AC dispatch. They close the relaxation gap at a
        # visited assignment while preserving every other assignment's floor.
        nonlocal policy_value_cut_count
        if not getattr(oracle,'exact_policy_value_cuts',False):return
        selected=tuple(sorted(int(v) for v in selected))
        if any(not v.get('ac_policy_feasible',False) for v in values):
            if selected not in policy_nogoods:
                row=sparse.lil_matrix((1,nv));row[0,list(selected)]=1.
                cut_rows.append(row.tocsc());cut_rhs.append(float(program.n_jobs-1));policy_nogoods.add(selected)
            return
        floor=float(oracle.master_cost_lower_bound)
        for scenario,value in enumerate(values):
            key=(scenario,selected)
            if key in policy_cut_keys:continue
            at=float(value['policy_value_lower'])
            if at<floor-1e-6:raise ArithmeticError('Policy value below declared global floor')
            M=max(0.,at-floor)
            row=sparse.lil_matrix((1,nv));row[0,list(selected)]=M;row[0,theta0+scenario]=-1.
            cut_rows.append(row.tocsc());cut_rhs.append(M*program.n_jobs-at)
            policy_cut_keys.add(key);policy_value_cut_count+=1

    for s in range(ns):
        add_cut(s,program.references[s],evaluate(program.references[s],s))
        zero = np.zeros_like(program.references[s])
        add_cut(s,zero,evaluate(zero,s))
    objective = np.zeros(nv)
    objective[margin_index if maximize_margin else quote] = -1.
    incumbent_value = -np.inf
    best = None
    upper_bound = np.inf
    history=[]
    last_status=4
    seed_accepted=False
    seed_validation_seconds=0.
    if incumbent_witness is not None:
        seed_started=time.monotonic()
        lookup={(int(j),int(d),int(t)):i for i,(j,d,t) in enumerate(zip(program.owners,program.destinations,program.starts))}
        selected=[]
        for j,(d,t) in enumerate(zip(incumbent_witness['destinations'],incumbent_witness['starts'])):
            key=(j,int(d),int(t))
            if key not in lookup:raise ValueError('Incumbent assignment is outside this program')
            selected.append(lookup[key])
        w=np.zeros(nx);w[selected]=1.
        profiles=np.stack([np.asarray(a@w).reshape(nr,nt) for a in program.blocks])
        values=[evaluate(p,s) for s,p in enumerate(profiles)]
        resource=float(program.resource@w)
        service=float(((program.references-profiles)[:,program.service_mask].sum(axis=1)*program.slot_hours).min())
        payable=float((np.maximum(ceiling.reshape(nr,nt)[None]-profiles,0)[:,program.service_mask].sum(axis=1)*program.slot_hours).min())
        margins=np.asarray([r['lower']-v['upper']-resource for r,v in zip(reference,values)])
        seed_q=min(float(incumbent_witness['quantity_mwh']),service,payable,float((margins.min()-minimum_margin)/price))
        seed_score=float(margins.min()-price*fixed_quantity) if maximize_margin else seed_q
        if seed_q>=-1e-9 and (fixed_quantity is None or seed_q>=fixed_quantity-1e-8):
            if fixed_quantity is not None:seed_q=float(fixed_quantity)
            # Complete auxiliaries algebraically; validation cannot time out.
            base_x,_,base_residual=program.complete_assignment(incumbent_witness['starts'],incumbent_witness['destinations'],max(0.,seed_q))
            check_x=np.zeros(nv);check_x[:nbase]=base_x
            for ss in range(ns):
                for ii,cell in enumerate(active):
                    pos=close0+2*(ss*len(active)+ii)
                    val=max(0.,ceiling[cell]-profiles[ss].ravel()[cell])
                    check_x[pos]=val;check_x[pos+1]=float(val>0.)
                check_x[gen0+ss*nt*ng:gen0+(ss+1)*nt*ng]=values[ss]['generation'].T.ravel()
                check_x[theta0+ss]=values[ss]['upper']
            if maximize_margin:check_x[margin_index]=max(minimum_margin,seed_score-1e-7)
            smat=sparse.vstack([static,*cut_rows],format='csc')
            slow=np.r_[static_lo,np.full(len(cut_rows),-np.inf)]
            shigh=np.r_[static_hi,cut_rhs]
            residual=max(base_residual,float(np.maximum(slow-smat@check_x,0).max()),float(np.maximum(smat@check_x-shigh,0).max()),float(np.maximum(vlo-check_x,0).max()),float(np.maximum(check_x-vhi,0).max()))
            if residual<=2e-6:
                seed_accepted=True;incumbent_value=seed_score
                best=dict(starts=np.asarray(incumbent_witness['starts']).copy(),destinations=np.asarray(incumbent_witness['destinations']).copy(),returned_profiles_mw=profiles,
                    reference_generation_mw=np.stack([v['generation'] for v in reference]),event_generation_mw=np.stack([v['generation'] for v in values]),
                    quantity_mwh=max(0.,seed_q),resource_cost_usd=resource,minimum_native_margin_usd=float(margins.min()-price*seed_q),
                    scenario_service_mwh=(program.references-profiles)[:,program.service_mask].sum(axis=1)*program.slot_hours,
                    scenario_cost_saving_usd=np.asarray([r['lower']-v['upper'] for r,v in zip(reference,values)]),maximum_master_residual=residual,
                    maximum_qp_gap=max(v['max_qp_gap'] for v in values),maximum_network_residual=max(v['max_network_residual'] for v in values))
                if maximize_margin:vlo[margin_index]=max(vlo[margin_index],seed_score-1e-7)
                elif fixed_quantity is None:vlo[quote]=max(vlo[quote],seed_q-1e-8)
                for ss,v in enumerate(values):add_cut(ss,profiles[ss],v)
                add_policy_value_cuts(selected,values)
        seed_validation_seconds=time.monotonic()-seed_started
    for iteration in range(max_iterations):
        remaining = time_limit-(time.monotonic()-start_clock)
        if remaining <= .05:
            break
        matrix = sparse.vstack([static,*cut_rows],format='csc')
        lo = np.r_[static_lo,np.full(len(cut_rows),-np.inf)]
        hi = np.r_[static_hi,cut_rhs]
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options detected.*')
            answer=milp(objective,integrality=integer,bounds=Bounds(vlo,vhi),
                constraints=LinearConstraint(matrix,lo,hi),
                options={'threads':1,'time_limit':remaining,'mip_rel_gap':1e-7})
        last_status=int(answer.status)
        dual=getattr(answer,'mip_dual_bound',None)
        if dual is not None and np.isfinite(dual):upper_bound=min(upper_bound,-float(dual))
        if answer.x is None:
            history.append(dict(iteration=iteration+1,status=last_status,incumbent=False))
            break
        raw_assignment=answer.x[:nx]
        selected=np.flatnonzero(raw_assignment>.5)
        residual=float(max(np.maximum(lo-matrix@answer.x,0).max(),np.maximum(matrix@answer.x-hi,0).max()))
        if len(selected)!=program.n_jobs or np.max(abs(raw_assignment-np.rint(raw_assignment)))>1e-6 or residual>2e-6:
            raise ArithmeticError('Master witness violates assignment or linear constraints')
        # Read the certified discrete assignment as integers, then independently
        # rebuild and check every task/risk auxiliary. Solver tolerances are not
        # physical fractional tasks and must never create negative load inputs.
        w=np.zeros(nx);w[selected]=1.
        exact_starts=np.zeros(program.n_jobs,int);exact_destinations=np.zeros(program.n_jobs,int)
        exact_starts[program.owners[selected]]=program.starts[selected]
        exact_destinations[program.owners[selected]]=program.destinations[selected]
        _,_,discrete_residual=program.complete_assignment(exact_starts,exact_destinations,float(answer.x[quote]))
        if discrete_residual>2e-6:raise ArithmeticError('Exact discrete reconstruction violates task or risk rows')
        residual=max(residual,discrete_residual)
        profiles=np.stack([np.asarray(a@w).reshape(nr,nt) for a in program.blocks])
        values=[evaluate(p,s) for s,p in enumerate(profiles)]
        resource=float(program.resource@w)
        service=float(((program.references-profiles)[:,program.service_mask].sum(axis=1)*program.slot_hours).min())
        payable=float((np.maximum(ceiling.reshape(nr,nt)[None,:,:]-profiles,0)[:,program.service_mask].sum(axis=1)*program.slot_hours).min())
        margins=np.asarray([r['lower']-v['upper']-resource for r,v in zip(reference,values)])
        q=min(service,payable,float((margins.min()-minimum_margin)/price))
        score=float(margins.min()-price*fixed_quantity) if maximize_margin else q
        feasible=(service>=-1e-8 and payable>=-1e-8 and q>=-1e-8)
        if fixed_quantity is not None:
            feasible=feasible and q>=fixed_quantity-2e-7
        if feasible and score>incumbent_value:
            incumbent_value=score
            starts=np.zeros(program.n_jobs,int);destinations=starts.copy()
            starts[program.owners[selected]]=program.starts[selected]
            destinations[program.owners[selected]]=program.destinations[selected]
            best=dict(starts=starts,destinations=destinations,returned_profiles_mw=profiles,
                reference_generation_mw=np.stack([v['generation'] for v in reference]),
                event_generation_mw=np.stack([v['generation'] for v in values]),
                quantity_mwh=max(0.,float(fixed_quantity if fixed_quantity is not None else q)),
                resource_cost_usd=resource,minimum_native_margin_usd=float(margins.min()-price*(fixed_quantity if fixed_quantity is not None else max(0.,q))),
                scenario_service_mwh=(program.references-profiles)[:,program.service_mask].sum(axis=1)*program.slot_hours,
                scenario_cost_saving_usd=np.asarray([r['lower']-v['upper'] for r,v in zip(reference,values)]),
                maximum_master_residual=residual,
                maximum_qp_gap=max(v['max_qp_gap'] for v in values),
                maximum_network_residual=max(v['max_network_residual'] for v in values))
        history.append(dict(iteration=iteration+1,status=last_status,master_objective=float(-answer.fun),
            lower=None if not np.isfinite(incumbent_value) else float(incumbent_value),
            upper=None if not np.isfinite(upper_bound) else float(upper_bound),
            rows=matrix.shape[0],columns=nv,master_residual=residual))
        if best is not None and upper_bound-incumbent_value<=absolute_gap+relative_gap*max(1.,abs(upper_bound)):
            break
        for s,value in enumerate(values):add_cut(s,profiles[s],value)
        add_policy_value_cuts(selected,values)
    gap=None if best is None or not np.isfinite(upper_bound) else max(0.,float(upper_bound-incumbent_value))
    info=dict(feasible=best is not None,quantity_mwh=None if best is None else best['quantity_mwh'],
        objective_lower=None if best is None else float(incumbent_value),
        objective_upper=None if not np.isfinite(upper_bound) else float(upper_bound),
        absolute_gap=gap,optimal=gap is not None and gap<=absolute_gap+relative_gap*max(1.,abs(upper_bound)),
        iterations=len(history),policy_value_cuts=policy_value_cut_count,policy_unavailable_assignments=len(policy_nogoods),status=last_status,elapsed_seconds=time.monotonic()-start_clock,
        solver_threads=1,seed_accepted=seed_accepted,seed_validation_seconds=seed_validation_seconds,master_variables=nv,task_blocks=nx,unique_dispatches=len(oracle.cache),
        analytic_dispatches=oracle.analytic_calls,qp_dispatches=oracle.qp_calls,history=history,
        guarantee=getattr(oracle,'guarantee','Native quadratic preventive DC economic quantity; finite declared scenarios'))
    return info,best
