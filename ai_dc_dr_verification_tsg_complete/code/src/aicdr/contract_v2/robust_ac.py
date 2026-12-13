"""Continuous task-box AC certificates using a quadratic fixed-point enclosure.

The operating policy fixes generator voltage magnitudes and non-slack active
setpoints at a precomputed nominal trajectory. The physical power-flow solution
provides causal voltage, reactive-power and slack response to the current load.
Every accepted enclosure checks nonlinear solvability and all engineering rows.
A shared task perturbation is retained in cost and chronological ramp bounds.
"""
from __future__ import annotations
from copy import deepcopy
import numpy as np
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.idx_bus import BUS_TYPE, REF, VMIN, VMAX
from pypower.idx_gen import GEN_BUS, PMIN, PMAX, QMIN, QMAX
from pypower.idx_brch import F_BUS, T_BUS, RATE_A


def _quad(Q,x):
    return np.einsum('...ij,i,j->...',Q,x,x)

class TaskBoxAC:
    def __init__(self,case):
        self.case=ext2int(deepcopy(case));c=self.case;self.base=float(c['baseMVA']);self.nb=len(c['bus'])
        refs=np.flatnonzero(c['bus'][:,BUS_TYPE]==REF)
        if len(refs)!=1:raise ValueError('One reference bus required')
        self.ref=int(refs[0]);self.nonref=np.setdiff1d(np.arange(self.nb),refs)
        self.gb=c['gen'][:,GEN_BUS].astype(int);self.pq=np.setdiff1d(np.arange(self.nb),self.gb)
        if len(set(self.gb))!=len(self.gb) or self.ref not in self.gb:raise ValueError('Unique generator per generator bus required')
        self.slack=int(np.flatnonzero(self.gb==self.ref)[0])
        T=np.c_[np.eye(self.nb),1j*np.eye(self.nb)[:,self.nonref]];self.T=T;self.nx=T.shape[1]
        y,yf,yt=makeYbus(self.base,c['bus'],c['branch']);y=y.toarray();yf=yf.toarray();yt=yt.toarray()
        def forms(left,right):
            q=np.einsum('ki,kj->kij',left,right.conj())*self.base
            return (q+q.transpose(0,2,1))/2
        self.S=forms(T,y@T)
        f=c['branch'][:,F_BUS].astype(int);t=c['branch'][:,T_BUS].astype(int)
        self.branchS=np.r_[forms(T[f],yf@T),forms(T[t],yt@T)]
        self.V=(np.einsum('ki,kj->kij',T,T.conj())).real
        self.F=np.r_[self.S.real[self.nonref],self.S.imag[self.pq],self.V[self.gb]]
        if len(self.F)!=self.nx:raise ValueError('Square PV power-flow domain required')
        self.ratings=np.tile(c['branch'][:,RATE_A],2)

    def enclose(self,voltage,pg,load,task_load,radius):
        """Return an independently replayable certificate for every |dw|<=radius."""
        v=np.asarray(voltage,complex);pg=np.asarray(pg,float);load=np.asarray(load,float)
        A=np.asarray(task_load,float);rho=np.asarray(radius,float)
        if A.shape!=(2*self.nb,len(rho)) or np.any(rho<0) or not np.isfinite(A).all():raise ValueError('Aligned task-load map and finite nonnegative radius required')
        # Rotate the nominal voltage so the reference imaginary coordinate is zero.
        v=v*np.exp(-1j*np.angle(v[self.ref]));x=np.r_[v.real,v.imag[self.nonref]]
        scheduled=np.zeros(self.nb);scheduled[self.gb]=pg
        target=np.r_[scheduled[self.nonref]-load[:self.nb][self.nonref],-load[self.nb:][self.pq],abs(v[self.gb])**2]
        B=np.r_[A[self.nonref],A[self.nb+self.pq],np.zeros((len(self.gb),len(rho))) ]
        J=2*np.einsum('kij,j->ki',self.F,x)
        C=np.linalg.inv(J)
        residual=_quad(self.F.astype(np.longdouble),x.astype(np.longdouble))-target.astype(np.longdouble)
        K=np.einsum('ik,kab->iab',C,self.F)
        linear=-C@B
        inverse_residual=np.eye(self.nx)-C@J
        eta=np.abs(C.astype(np.longdouble)@residual).astype(float)+2e-12
        drive=np.abs(linear)@rho+eta
        rad=np.maximum(1.15*drive,1e-10)
        for _ in range(80):
            rem=eta+abs(inverse_residual)@rad+_quad(np.abs(K),rad)
            image=np.abs(linear)@rho+rem+2e-12
            if np.all(image<rad):break
            rad=np.maximum(rad,image*1.025+2e-12)
            if not np.isfinite(rad).all() or rad.max()>.25:return {'solvable':False,'accepted':False,'reason':'no_local_enclosure'}
        else:return {'solvable':False,'accepted':False,'reason':'no_self_map'}
        lipschitz=abs(inverse_residual)+2*np.einsum('ijk,k->ij',abs(K),rad)
        weights=rad.copy()
        contraction=float(np.max((lipschitz@weights)/weights))
        if contraction>=1:
            weights=np.linalg.solve(np.eye(self.nx)-lipschitz,np.ones(self.nx))
            if np.all(weights>0):contraction=float(np.max((lipschitz@weights)/weights))
        if contraction>=1:return {'solvable':False,'accepted':False,'reason':'contraction'}
        # Quadratic output = nominal + exact task-linear response + bounded remainder.
        def output(Q,offset,loadmap):
            nominal=_quad(Q,x)+offset
            gradient=2*np.einsum('kij,j->ki',Q,x)
            affine=gradient@linear+loadmap
            remainder=abs(gradient)@rem+_quad(abs(Q),rad)+2e-8
            spread=abs(affine)@rho+remainder
            return nominal,affine,remainder,nominal-spread,nominal+spread
        zp=np.zeros((len(self.gb),len(rho)))
        P=output(self.S.real[self.gb],load[:self.nb][self.gb],A[self.gb])
        Q=output(self.S.imag[self.gb],load[self.nb:][self.gb],A[self.nb+self.gb])
        pn,pa,pr,pl,pu=[a.copy() for a in P]
        for g in range(len(self.gb)):
            if g!=self.slack:pn[g]=pg[g];pa[g]=0.;pr[g]=0.;pl[g]=pg[g];pu[g]=pg[g]
        V=output(self.V,np.zeros(self.nb),np.zeros((self.nb,len(rho))))
        vl,vu=V[3].copy(),V[4].copy();vl[self.gb]=abs(v[self.gb])**2;vu[self.gb]=vl[self.gb]
        FR=output(self.branchS.real,np.zeros(len(self.branchS)),np.zeros((len(self.branchS),len(rho))))
        FI=output(self.branchS.imag,np.zeros(len(self.branchS)),np.zeros((len(self.branchS),len(rho))))
        flow_upper=np.hypot(np.maximum(abs(FR[3]),abs(FR[4])),np.maximum(abs(FI[3]),abs(FI[4])))
        c=self.case
        margins={'active_mw':float(min(np.min(pl-c['gen'][:,PMIN]),np.min(c['gen'][:,PMAX]-pu))),
                 'reactive_mvar':float(min(np.min(Q[3]-c['gen'][:,QMIN]),np.min(c['gen'][:,QMAX]-Q[4]))),
                 'voltage_sq':float(min(np.min(vl-c['bus'][:,VMIN]**2),np.min(c['bus'][:,VMAX]**2-vu))),
                 'branch_mva':float(np.min(self.ratings-flow_upper))}
        costs=c['gencost'][:,4:7];d=2*costs[:,0]*pn+costs[:,1]
        nominal_cost=float(np.sum(costs[:,0]*pn**2+costs[:,1]*pn+costs[:,2]))
        cost_affine=d@pa
        cost_remainder=float(abs(d)@pr+np.sum(costs[:,0]*(abs(pa)@rho+pr)**2)+1e-7)
        return dict(solvable=True,accepted=all(a>=-2e-9 for a in margins.values()),contraction=contraction,
                    margins=margins,contraction_weights=weights,x0=x,state_radius=rad,inverse_jacobian=C,quadratic=self.F,task_equation=B,
                    target=target,rho=rho,load=load,task_load=A,scheduled_pg=pg,state_linear=linear,state_remainder=rem,
                    pg_nominal=pn,pg_affine=pa,pg_remainder=pr,cost_nominal=nominal_cost,
                    cost_affine=cost_affine,cost_remainder=cost_remainder,flow_upper=flow_upper,
                    pg_radius=abs(pa)@rho+pr,qg_radius=(Q[4]-Q[3])/2,
                    voltage_sq_radius=np.maximum(V[0]-vl,vu-V[0]),
                    branch_radius=flow_upper-abs(_quad(self.branchS,x)),
                    minimum_inclusion_slack=float(np.min(rad-image)))


def verify_self_map(certificate):
    """Recompute polynomial inclusion from stored matrices, without a PF solve."""
    q=np.asarray(certificate['quadratic'],np.longdouble);x=np.asarray(certificate['x0'],np.longdouble)
    C=np.asarray(certificate['inverse_jacobian'],np.longdouble);r=np.asarray(certificate['state_radius'],np.longdouble)
    B=np.asarray(certificate['task_equation'],np.longdouble);rho=np.asarray(certificate['rho'],np.longdouble)
    target=np.asarray(certificate['target'],np.longdouble)
    residual=_quad(q,x)-target;J=2*np.einsum('kij,j->ki',q,x)
    K=np.einsum('ik,kab->iab',C,q)
    # Include inverse residual, even when the stored inverse is inexact.
    inv_res=np.eye(len(x),dtype=np.longdouble)-C@J
    image=abs(C@residual)+abs(C@B)@rho+abs(inv_res)@r+_quad(abs(K),r)+2e-12
    weights=np.asarray(certificate.get('contraction_weights',r),np.longdouble)
    lipschitz=abs(inv_res)+2*np.einsum('ijk,k->ij',abs(K),r)
    contraction=float(np.max((lipschitz@weights)/weights)) if np.all(weights>0) else float('inf')
    return dict(verified=bool(np.all(image<r) and contraction<1),minimum_slack=float(np.min(r-image)),inverse_residual=float(np.max(abs(inv_res))),contraction=contraction)


def synthesize_robust_path(box, nominal_path, task_maps, rho, *, max_passes=12):
    """Causal constraint tightening driven exclusively by certified tube radii.

    Each accepted step independently proves the original AC constraints. The
    tightening iteration is a means to construct controls, not a proof of
    optimality. Lack of convergence returns an unresolved certificate.
    """
    from aicdr.revision.native_ac import NativeACPolicy
    loads=nominal_path['loads'];nt=len(loads);case=box.case
    # NativeACPolicy takes external bus numbers; preserve its constructor input.
    external=deepcopy(nominal_path['case'])
    nominal_prev=np.asarray(nominal_path['initial'],float);prev_radius=np.zeros(len(box.gb))
    terminal=np.asarray(nominal_path['terminal'],float);rates=np.asarray(nominal_path['ramp_rates'],float)*.25
    certificates=[];witnesses=[];iterations=0
    for t,load in enumerate(loads):
        nominal={'voltage':nominal_path['witness']['voltage'][t], 'pg':nominal_path['witness']['pg'][t], 'qg':nominal_path['witness']['qg'][t]}
        policy=NativeACPolicy(external,load);original={k:policy.c[k].copy() for k in ['bus','gen','branch']}
        reserves={'p':np.zeros(len(box.gb)),'q':np.zeros(len(box.gb)),'v':np.zeros(box.nb),'f':np.zeros(len(policy.c['branch']))}
        for repeat in range(max_passes):
            iterations+=1
            cert=box.enclose(nominal['voltage'],nominal['pg'],load,task_maps[t],rho)
            if not cert['solvable']:
                return {'accepted':False,'reason':cert['reason'],'slot':t,'iterations':iterations}
            replay=verify_self_map(cert)
            pr=cert['pg_radius'];change=abs(cert['pg_nominal']-nominal_prev)+pr+prev_radius
            ramp_margin=float(np.min(rates-change))
            if t==nt-1:ramp_margin=min(ramp_margin,float(np.min(rates-abs(cert['pg_nominal']-terminal)-pr)))
            if cert['accepted'] and replay['verified'] and ramp_margin>=-2e-9:
                cert['ramp_margin']=ramp_margin;certificates.append(cert);witnesses.append(nominal)
                nominal_prev=cert['pg_nominal'];prev_radius=pr;break
            # All reserves are obtained from the same shared-task enclosure.
            reserves['p']=np.maximum(reserves['p'],pr+2e-7)
            reserves['q']=np.maximum(reserves['q'],cert['qg_radius']+2e-7)
            vr=cert['voltage_sq_radius'].copy();vr[box.gb]=0.
            reserves['v']=np.maximum(reserves['v'],vr+2e-8)
            nr=len(policy.c['branch']);fr=np.maximum(cert['branch_radius'][:nr],cert['branch_radius'][nr:])
            reserves['f']=np.maximum(reserves['f'],fr+2e-7)
            pmin=np.maximum(original['gen'][:,PMIN]+reserves['p'],nominal_prev-rates+prev_radius+reserves['p'])
            pmax=np.minimum(original['gen'][:,PMAX]-reserves['p'],nominal_prev+rates-prev_radius-reserves['p'])
            if t==nt-1:
                pmin=np.maximum(pmin,terminal-rates+reserves['p']);pmax=np.minimum(pmax,terminal+rates-reserves['p'])
            if np.any(pmin>pmax):return {'accepted':False,'reason':'empty_robust_ramp_interval','slot':t,'iterations':iterations}
            policy.c['gen'][:,PMIN]=pmin;policy.c['gen'][:,PMAX]=pmax
            policy.c['gen'][:,QMIN]=original['gen'][:,QMIN]+reserves['q'];policy.c['gen'][:,QMAX]=original['gen'][:,QMAX]-reserves['q']
            policy.c['bus'][:,VMIN]=np.sqrt(original['bus'][:,VMIN]**2+reserves['v'])
            policy.c['bus'][:,VMAX]=np.sqrt(original['bus'][:,VMAX]**2-reserves['v'])
            policy.ratings=original['branch'][:,RATE_A]-reserves['f']
            policy._last=None
            metrics,nominal=policy.solve(initial=nominal,max_iterations=150)
            if not metrics['certificate_success']:
                return {'accepted':False,'reason':'nominal_controls_unresolved','slot':t,'iterations':iterations}
        else:return {'accepted':False,'reason':'reserve_fixed_point_budget','slot':t,'iterations':iterations}
    return {'accepted':True,'certificates':certificates,'witnesses':witnesses,'iterations':iterations,
            'minimum_ramp_margin':min(c['ramp_margin'] for c in certificates)}
