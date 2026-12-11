"""AC-policy value cuts coupled to exact workload and preventive DC decisions.

The declared contract includes preventive DC feasibility and a causal AC
operating policy. For each fixed topology, the baseline policy cost is fixed.
The maximum topology-wise incremental AC cost is upper bounded by independently
verified event trajectories minus conic reference-cost lower bounds. An edge-
voltage conic relaxation also lower-bounds each event cost.
These bounds are passed to the same integer task master. No nonlinear solve is
asserted globally optimal, and no rejected candidate is declared infeasible
without a relaxation certificate.
"""
from __future__ import annotations
from copy import deepcopy
import time
import numpy as np
from pypower.case9 import case9
from pypower.idx_brch import BR_STATUS,RATE_A
from pypower.idx_gen import PMAX
from aicdr.certified_dispatch_contract import DispatchOracle
from .temporal_dispatch import TemporalDispatchOracle
from .native_ac import NativeACPolicy
from .ac_relaxation import ACRelaxation
from .causal_ac import transition_residuals,verify_trajectory


class CertifiedACContractOracle(TemporalDispatchOracle):
    """Worst-fixed-topology policy cost, with valid convex cost cuts.

    Every cache key uses the unrounded physical input. Cached steady-state
    controls are reused only if the current chronological constraints pass.
    Otherwise the same fixed-start numerical policy includes the previous
    generation state and, in the final slot, the common terminal obligation.
    """
    guarantee=('Economic quotation for the intersection of exact task/risk/payment, '
        'preventive temporal DC feasibility and the declared causal AC policy; '
        'finite workload scenarios and fixed-topology contingencies; '
        'reference AC cost lower bounds and feasible event policy costs')

    def __init__(self,network,references,*,topologies=(-1,),power_factor=.95,
                 ramp_fraction_per_slot=.12,dt=.25,energy_cost_floor=False,voltage_relaxation="soc"):
        reference=np.asarray(references,float)
        if reference.ndim!=3 or reference.shape[1:]!=(network.n_sites,network.n_slots):
            raise ValueError('Frozen scenario-by-site-by-time references required')
        point=DispatchOracle(network)
        initial=point.dispatch(network.base_load[:,0])['pg']
        terminal=point.dispatch(network.base_load[:,-1])['pg']
        rates=network.system.gen[:,PMAX]*ramp_fraction_per_slot/dt
        super().__init__(network,initial_generation_mw=initial,terminal_generation_mw=terminal,
                         ramp_up_mw_per_hour=rates,ramp_down_mw_per_hour=rates,dt=dt)
        self.exact_policy_value_cuts=True
        self.references=reference.copy();self.topologies=tuple(int(x) for x in topologies)
        self.rates=rates;self.power_factor=float(power_factor)
        if not 0<self.power_factor<=1:raise ValueError('Power factor in (0,1] required')
        self.reactive_ratio=float(np.tan(np.arccos(self.power_factor)))
        self.cases={};self.relaxations={};self.fallback_relaxations={};self.policies={};self.boundaries={}
        self.voltage_relaxation=voltage_relaxation
        self.steady_cache={};self.path_cache={};self.increment_cache={}
        self.ac_calls=0;self.soc_calls=0;self.exact_path_reuses=0
        self.ac_seconds=0.;self.soc_seconds=0.
        for topology in self.topologies:
            case=case9()
            case['branch'][:,RATE_A]=network.system.branch[:,RATE_A]
            if topology>=0:case['branch'][topology,BR_STATUS]=0
            self.cases[topology]=case
            self.relaxations[topology]=ACRelaxation(case,1,dt_hours=dt,voltage_relaxation=voltage_relaxation if topology==-1 else "soc")
            if topology==-1 and voltage_relaxation!="soc":self.fallback_relaxations[topology]=ACRelaxation(case,1,dt_hours=dt)
            self.policies[topology]=NativeACPolicy(case,np.zeros(18))
            bloads=self.nodal(np.zeros_like(reference[0]))
            first=self._steady(topology,bloads[0]);last=self._steady(topology,bloads[-1])
            if not first['feasible'] or not last['feasible']:
                raise RuntimeError('Common AC boundary state lacks a feasible policy witness')
            self.boundaries[topology]=dict(initial_generation_mw=first['witness']['pg'],terminal_generation_mw=last['witness']['pg'],ramp_up_mw_per_hour=rates,ramp_down_mw_per_hour=rates,dt_hours=dt)
        self.reference_paths=[]
        for profile in reference:
            paths={topology:self._path(topology,self.nodal(profile)) for topology in self.topologies}
            if not all(v['feasible'] for v in paths.values()):
                raise RuntimeError('Frozen reference lacks a complete chronological AC-policy witness: '+str({k:v['metrics'] for k,v in paths.items() if not v['feasible']}))
            self.reference_paths.append(paths)
        # Native generation costs are nonnegative in this benchmark. Incremental
        # event cost is therefore no less than minus the largest reference cost.
        if np.any(self.system.gencost[:,4:7]<0):raise ValueError('A nonnegative global generation cost floor is required')
        self.master_cost_lower_bound=-max(v['lower'] for p in self.reference_paths for v in p.values())
        self.energy_cost_floor_enabled=bool(energy_cost_floor)
        if energy_cost_floor:
            from aicdr.contract_v2.energy_floor import conserved_energy_cost_floor
            # Nonnegative resistance and bus conductance imply nonnegative AC
            # real-power losses. The energy relaxation remains valid under all
            # declared connected topologies and chronological restrictions.
            if np.any(self.system.branch[:,2]<0) or np.any(self.system.bus[:,4]<0):
                raise ValueError('Energy cost floor requires a passive network')
            self.energy_floor_certificates=[conserved_energy_cost_floor(network.base_load.sum(axis=0),float(p.sum()*dt),self.system.gencost[:,4:7],slot_hours=dt) for p in reference]
            self.scenario_cost_floors=np.asarray([cert['lower_cost_usd']-min(paths[k]['lower'] for k in self.topologies) for cert,paths in zip(self.energy_floor_certificates,self.reference_paths)])
            self.master_cost_lower_bound=float(self.scenario_cost_floors.min())


    def nodal(self,profile):
        profile=np.asarray(profile,float)
        if profile.shape!=(self.source.n_sites,self.source.n_slots):raise ValueError('Original horizon required')
        p=self.source.base_load.copy();q=np.zeros_like(p)
        native=case9()['bus'];basep=native[:,2]
        factors=np.divide(self.source.base_load.sum(axis=0),basep.sum())
        q[:]=native[:,3,None]*factors[None]
        np.add.at(p,self.source.site_buses,profile)
        np.add.at(q,self.source.site_buses,profile*self.reactive_ratio)
        return np.c_[p.T,q.T]

    def _steady(self,topology,load):
        key=(topology,np.ascontiguousarray(load).tobytes())
        if key in self.steady_cache:return self.steady_cache[key]
        started=time.monotonic();certificate=self.relaxations[topology].solve(load[None]);self.soc_calls+=1
        if topology in self.fallback_relaxations:
            fallback=self.fallback_relaxations[topology].solve(load[None]);self.soc_calls+=1
            if fallback.lower_cost_usd>certificate.lower_cost_usd:certificate=fallback
        self.soc_seconds+=time.monotonic()-started
        policy=self.policies[topology];policy.load=np.asarray(load,float).copy();policy._last=None
        started=time.monotonic();metrics,witness=policy.solve();self.ac_calls+=1;self.ac_seconds+=time.monotonic()-started
        item=dict(lower=certificate.lower_cost_usd,gradient=certificate.gradient_usd_per_mw[0],relaxed_generation=certificate.relaxed_generation_mw[0],feasible=bool(metrics['certificate_success']),witness=witness,metrics=metrics,dual_residual_correction=certificate.residual_correction_usd)
        self.steady_cache[key]=item
        return item

    def _path(self,topology,loads):
        key=(topology,np.ascontiguousarray(loads).tobytes())
        if key in self.path_cache:self.exact_path_reuses+=1;return self.path_cache[key]
        obligation=self.boundaries[topology];previous=obligation['initial_generation_mw']
        voltage=[];pg=[];qg=[];low=[];grad=[];constrained_calls=0
        physical=True
        previous_witness=self._steady(topology,self.nodal(np.zeros_like(self.references[0]))[0])['witness']
        for t,load in enumerate(loads):
            item=self._steady(topology,load);witness=item['witness']
            lo=previous-self.rates*self.dt;hi=previous+self.rates*self.dt
            if t==len(loads)-1:
                lo=np.maximum(lo,obligation['terminal_generation_mw']-self.rates*self.dt)
                hi=np.minimum(hi,obligation['terminal_generation_mw']+self.rates*self.dt)
            compatible=bool(item['feasible'] and np.all(witness['pg']>=lo-1e-7) and np.all(witness['pg']<=hi+1e-7))
            if not compatible:
                policy=self.policies[topology];policy.load=load.copy();policy._last=None
                started=time.monotonic()
                try:
                    metrics,witness=policy.solve(initial=previous_witness,previous_generation_mw=previous,ramp_up_mw_per_hour=self.rates,ramp_down_mw_per_hour=self.rates,dt_hours=self.dt,terminal_generation_mw=obligation['terminal_generation_mw'] if t==len(loads)-1 else None)
                    physical=physical and bool(metrics['certificate_success'])
                except ValueError:
                    physical=False
                self.ac_calls+=1;constrained_calls+=1;self.ac_seconds+=time.monotonic()-started
            previous=witness['pg'];previous_witness=witness
            voltage.append(witness['voltage']);pg.append(previous);qg.append(witness['qg'])
            low.append(item['lower']);grad.append(item['gradient'])
        witness=dict(voltage=np.asarray(voltage),pg=np.asarray(pg),qg=np.asarray(qg))
        metrics=verify_trajectory(self.cases[topology],loads,**witness,**obligation)
        physical=physical and bool(metrics['certificate_success'])
        bound=float(np.sum(low));cost=float(metrics['generation_cost_usd'])
        if physical and bound>cost+1e-5:raise ArithmeticError('AC cost lower bound exceeds feasible policy cost')
        out=dict(lower=bound,cost_upper=cost if physical else np.inf,gradient=np.asarray(grad),feasible=physical,witness=witness,metrics=metrics,loads=loads.copy(),constrained_policy_calls=constrained_calls,initial=obligation['initial_generation_mw'],terminal=obligation['terminal_generation_mw'],ramp_rates=self.rates.copy())
        self.path_cache[key]=out;return out

    def interval_cost_support(self, profile, scenario):
        """Return independently certified affine supports for each fixed topology.

        A topology uses its original full-horizon reference lower cost. The
        interval supports are summed BEFORE maximizing over topologies.
        The exact-load steady cache is reused; no rounded load key is permitted.
        """
        profile=np.asarray(profile,float)
        loads=self.nodal(profile)
        supports={}
        for topology in self.topologies:
            lower=[];gradient=[]
            for load in loads:
                item=self._steady(topology,load)
                dualgrad=np.asarray(item['gradient'],float)
                lower.append(float(item['lower']))
                gradient.append(dualgrad[self.source.site_buses]+self.reactive_ratio*dualgrad[9+self.source.site_buses])
            supports[topology]=(np.asarray(lower),np.asarray(gradient))
        return supports

    def reference_trajectory(self,profile,scenario):
        if not np.array_equal(profile,self.references[scenario]):raise ValueError('Reference changed after commitment')
        dc=super().trajectory(profile,self.dt)
        return {**dc,'lower':0.,'upper':0.}

    def scenario_trajectory(self,profile,scenario):
        key=(int(scenario),np.ascontiguousarray(profile).tobytes())
        if key in self.increment_cache:return self.increment_cache[key]
        dc=super().trajectory(profile,self.dt)
        loads=self.nodal(profile)
        paths={};unavailable=[]
        for topology in self.topologies:
            try:paths[topology]=self._path(topology,loads)
            except RuntimeError as error:unavailable.append(dict(topology=topology,reason=str(error)))
        if unavailable:
            # A numerical policy may return no admissible control at one point.
            # Preserve all earlier feasible incumbents and exclude only this
            # assignment from this explicitly declared policy's contract domain.
            result={**dc,'lower':float(self.master_cost_lower_bound),'upper':np.inf,
                    'gradient':np.zeros_like(profile),'max_qp_gap':np.inf,
                    'ac_paths':paths,'ac_policy_feasible':False,'policy_value_lower':None,
                    'policy_unavailable':unavailable}
            self.increment_cache[key]=result;return result
        lower=[];upper=[]
        for topology in self.topologies:
            base=self.reference_paths[scenario][topology]['lower'];event=paths[topology]
            lower.append(event['lower']-base-1e-6)
            upper.append(event['cost_upper']-base+1e-6)
        at=int(np.argmax(lower));active=paths[self.topologies[at]]
        nodal_gradient=active['gradient']
        site_gradient=(nodal_gradient[:,self.source.site_buses]+self.reactive_ratio*nodal_gradient[:,9+self.source.site_buses]).T
        worst_upper=max(upper);worst_lower=max(lower)
        result={**dc,'lower':float(worst_lower),'upper':float(worst_upper),'gradient':site_gradient,
                'max_qp_gap':float(worst_upper-worst_lower),'max_network_residual':max(p['metrics']['maximum_nodal_residual_mva'] for p in paths.values()),'ac_paths':paths,
                'ac_policy_feasible':all(p['feasible'] for p in paths.values()),'active_lower_topology':self.topologies[at],
                'policy_value_lower':float(worst_upper-2e-6) if np.isfinite(worst_upper) else None}
        self.increment_cache[key]=result
        return result
