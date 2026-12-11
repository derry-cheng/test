"""Horizon-wide AC SOCP lower costs with residual-corrected affine dual cuts.

The lifted edge-voltage relaxation contains every AC-feasible voltage. All
native generator, voltage, both-end MVA, ramp and endpoint limits are retained.
A feasible nonlinear operating trajectory supplies the separate upper cost.
The dual certificate minimizes its stationarity residual over a physical box;
a solver's success flag alone is never used as a global AC certificate.
"""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
import numpy as np
from scipy import sparse
import clarabel
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.idx_bus import VMIN, VMAX
from pypower.idx_gen import GEN_BUS, PMIN, PMAX, QMIN, QMAX
from pypower.idx_brch import F_BUS, T_BUS, RATE_A


def project_soc(z: np.ndarray) -> np.ndarray:
    z=np.asarray(z,float);t=z[0];r=float(np.linalg.norm(z[1:]))
    if r<=t:return z.copy()
    if r<=-t:return np.zeros_like(z)
    out=z.copy();out[0]=(r+t)/2;out[1:]*=out[0]/r
    # Directed inflation protects cone membership against rounded norm evaluation.
    out[0]=np.nextafter(max(out[0],np.linalg.norm(out[1:])),np.inf)
    return out


def smat_upper(v: np.ndarray) -> np.ndarray:
    """Inverse isometric column-major upper-triangle vectorization."""
    v=np.asarray(v,float)
    n=int((np.sqrt(1+8*len(v))-1)/2)
    if n*(n+1)//2!=len(v):raise ValueError('Triangular vector required')
    out=np.zeros((n,n));k=0
    for j in range(n):
        for i in range(j+1):
            out[i,j]=out[j,i]=v[k] if i==j else v[k]/np.sqrt(2.)
            k+=1
    return out


def svec_upper(a: np.ndarray) -> np.ndarray:
    a=np.asarray(a,float)
    if a.ndim!=2 or a.shape[0]!=a.shape[1]:raise ValueError('Square matrix required')
    return np.array([a[i,j] if i==j else np.sqrt(2.)*a[i,j] for j in range(len(a)) for i in range(j+1)])


def project_psd_triangle(v: np.ndarray) -> np.ndarray:
    """Project a numerical dual onto the PSD cone with explicit roundoff reserve."""
    a=smat_upper(v);eig,vec=np.linalg.eigh(a)
    a=(vec*np.maximum(eig,0.))@vec.T;a=(a+a.T)/2
    reserve=1e-13*(1+np.linalg.norm(a,ord=2))
    a+=np.eye(len(a))*(max(0.,-float(np.linalg.eigvalsh(a)[0]))+reserve)
    return svec_upper(a)


@dataclass
class ACCostCertificate:
    lower_cost_usd: float
    relaxed_primal_cost_usd: float
    gradient_usd_per_mw: np.ndarray
    anchor_load_mw: np.ndarray
    dual: np.ndarray
    residual_correction_usd: float
    maximum_primal_residual: float
    maximum_dual_cone_violation: float
    solver_status: str
    iterations: int
    relaxed_generation_mw: np.ndarray
    relaxed_primal_vector: np.ndarray | None = None

    def cut(self, load_mw):
        x=np.asarray(load_mw,float)
        if x.shape!=self.anchor_load_mw.shape or not np.isfinite(x).all():
            raise ValueError('The complete original horizon is required')
        return float(self.lower_cost_usd+np.sum(self.gradient_usd_per_mw*(x-self.anchor_load_mw)))


class ACRelaxation:
    """Sparse, fixed-topology edge-voltage SOCP in per-unit coordinates."""
    def __init__(self, case: dict, n_slots: int, *, dt_hours=.25,
                 initial_generation_mw=None, terminal_generation_mw=None,
                 ramp_up_mw_per_hour=None, ramp_down_mw_per_hour=None, voltage_relaxation="soc"):
        if n_slots<1 or dt_hours<=0:raise ValueError('Positive horizon and interval required')
        source=deepcopy(case)
        for name in ('bus','gen','branch','gencost'):source[name]=np.asarray(source[name],dtype=float)
        self.source_case=deepcopy(source)
        self.case=ext2int(source);c=self.case
        self.nt=int(n_slots);self.dt=float(dt_hours);self.base=float(c['baseMVA'])
        self.nb=len(c['bus']);self.ng=len(c['gen']);self.cost_scale=10000.
        if np.any(c['gencost'][:,0]!=2) or np.any(c['gencost'][:,3]!=3) or np.any(c['gencost'][:,4]<0):
            raise ValueError('Convex native quadratic generation costs required')
        y,yf,yt=makeYbus(self.base,c['bus'],c['branch'])
        self.y=y.toarray();self.yf=yf.toarray();self.yt=yt.toarray()
        f=c['branch'][:,F_BUS].astype(int);t=c['branch'][:,T_BUS].astype(int)
        self.physical_edges=sorted(set(tuple(sorted((int(i),int(j)))) for i,j in zip(f,t)))
        if voltage_relaxation not in ('soc','sdp','chordal'):raise ValueError('Unknown voltage relaxation')
        self.voltage_relaxation=voltage_relaxation
        self.psd_cliques=[]
        if voltage_relaxation=='chordal':
            # Fixed lexicographic elimination is only an exact sparsity ordering.
            # Fill edges and shared clique entries preserve PSD completion.
            adj={i:set() for i in range(self.nb)}
            for i,j in self.physical_edges:adj[i].add(j);adj[j].add(i)
            fills=set(self.physical_edges);cliques=[]
            for i in range(self.nb):
                neighbors=sorted(j for j in adj[i] if j>i)
                cliques.append(tuple([i]+neighbors))
                for j in neighbors:
                    for k in neighbors:
                        if j<k:adj[j].add(k);adj[k].add(j);fills.add((j,k))
            self.psd_cliques=[c for c in cliques if len(c)>2 and not any(set(c)<set(d) for d in cliques)]
            self.edges=sorted(fills)
        elif voltage_relaxation=='sdp':
            self.edges=[(i,j) for i in range(self.nb) for j in range(i+1,self.nb)]
            self.psd_cliques=[tuple(range(self.nb))]
        else:self.edges=self.physical_edges
        self.edge_index={e:k for k,e in enumerate(self.edges)};ne=len(self.edges)
        ng,nb=self.ng,self.nb
        self.pg0=0;self.qg0=ng;self.ep0=2*ng;self.w0=3*ng
        self.re0=self.w0+nb;self.im0=self.re0+ne;self.nlocal=self.im0+ne
        nv=self.nlocal*self.nt;self.nv=nv
        gl=c['gen'][:,PMIN]/self.base;gu=c['gen'][:,PMAX]/self.base
        wl=c['bus'][:,VMIN]**2;wu=c['bus'][:,VMAX]**2
        edge_bound=np.array([np.sqrt(wu[i]*wu[j]) for i,j in self.edges])
        lo=np.r_[gl,c['gen'][:,QMIN]/self.base,np.zeros(ng),wl,-edge_bound,-edge_bound]
        hi=np.r_[gu,c['gen'][:,QMAX]/self.base,np.maximum(abs(gl),abs(gu))**2,wu,edge_bound,edge_bound]
        self.lower=np.tile(lo,self.nt);self.upper=np.tile(hi,self.nt)
        if not np.isfinite(self.lower).all() or not np.isfinite(self.upper).all():raise ValueError('Finite physical variable box required')
        localcost=np.zeros(self.nlocal)
        localcost[self.pg0:self.pg0+ng]=c['gencost'][:,5]*self.base*self.dt/self.cost_scale
        localcost[self.ep0:self.ep0+ng]=c['gencost'][:,4]*self.base**2*self.dt/self.cost_scale
        self.objective=np.tile(localcost,self.nt)
        self.constant=float(self.nt*self.dt*c['gencost'][:,6].sum())
        rr=[];cc=[];vv=[];rhs=[];self.cone_blocks=[];cones=[]
        def block(rows, values, kind):
            start=len(rhs)
            for i,row in enumerate(rows):
                for j,value in row.items():
                    if value:rr.append(start+i);cc.append(int(j));vv.append(float(value))
            rhs.extend(values)
            self.cone_blocks.append((kind,start,len(rows)))
            cones.append(clarabel.ZeroConeT(len(rows)) if kind=='zero' else clarabel.NonnegativeConeT(len(rows)) if kind=='nonnegative' else clarabel.PSDTriangleConeT(int((np.sqrt(1+8*len(rows))-1)/2)) if kind=='psd' else clarabel.SecondOrderConeT(len(rows)))
        def voltage_form(i,j,a,imag=False):
            """Linear Re/Im(conj(a)*W_ij), with W_ji=conj(W_ij)."""
            if i==j:return {self.w0+i:float(-a.imag if imag else a.real)}
            k=self.edge_index[tuple(sorted((i,j)))];sign=1 if i<j else -1
            return {self.re0+k:float(-a.imag if imag else a.real),self.im0+k:float(sign*(a.real if imag else a.imag))}
        def add(d,e,factor=1.):
            for k,v in e.items():d[k]=d.get(k,0.)+factor*v
        eq=[]
        self.load_rows=[]
        gb=c['gen'][:,GEN_BUS].astype(int)
        for time in range(self.nt):
            for isq in (False,True):
                for i in range(nb):
                    row={}
                    for j in np.flatnonzero(abs(self.y[i])>0):add(row,voltage_form(i,int(j),self.y[i,j],isq),-1.)
                    for g in np.flatnonzero(gb==i):row[(self.qg0 if isq else self.pg0)+int(g)]=1.
                    eq.append({time*self.nlocal+j:v for j,v in row.items()})
                    self.load_rows.append((time,int(isq)*nb+i))
        block(eq,np.zeros(len(eq)),'zero')
        bounds=[{i:1.} for i in range(nv)]+[{i:-1.} for i in range(nv)]
        block(bounds,np.r_[self.upper,-self.lower],'nonnegative')
        endpoints=(initial_generation_mw,terminal_generation_mw,ramp_up_mw_per_hour,ramp_down_mw_per_hour)
        if any(x is not None for x in endpoints):
            if not all(x is not None for x in endpoints):raise ValueError('Both endpoints and both ramp rates required')
            ini,end,up,dn=(np.asarray(x,float)/self.base for x in endpoints)
            if any(x.shape!=(ng,) or not np.isfinite(x).all() for x in (ini,end,up,dn)) or np.any(up<0) or np.any(dn<0):raise ValueError('Invalid physical transition inputs')
            up*=self.dt;dn*=self.dt;rows=[];values=[]
            for g in range(ng):
                rows.extend([{g:1.},{g:-1.},{(self.nt-1)*self.nlocal+g:1.},{(self.nt-1)*self.nlocal+g:-1.}]);values.extend([ini[g]+up[g],-ini[g]+dn[g],end[g]+dn[g],-end[g]+up[g]])
            for time in range(1,self.nt):
                for g in range(ng):
                    row={time*self.nlocal+g:1.,(time-1)*self.nlocal+g:-1.}
                    rows.extend([row,{i:-v for i,v in row.items()}]);values.extend([up[g],dn[g]])
            block(rows,values,'nonnegative')
        for time in range(self.nt):
            shift=time*self.nlocal
            def shifted(d):return {shift+i:v for i,v in d.items()}
            for k,(i,j) in enumerate(self.edges):
                rows=[{self.w0+i:-1.,self.w0+j:-1.},{self.re0+k:-2.},{self.im0+k:-2.},{self.w0+i:-1.,self.w0+j:1.}]
                block([shifted(d) for d in rows],[0.,0.,0.,0.],'soc')
            for clique in self.psd_cliques:
                # Real embedding of Hermitian voltage products. A rank-one AC
                # voltage supplies a feasible PSD matrix, so this is a relaxation.
                rows=[]
                nc=len(clique)
                for col in range(2*nc):
                    for row in range(col+1):
                        i=clique[row%nc];j=clique[col%nc];factor=1. if row==col else np.sqrt(2.)
                        if (row<nc)==(col<nc):
                            form={self.w0+i:1.} if i==j else {self.re0+self.edge_index[tuple(sorted((i,j)))]:1.}
                        elif i==j:form={}
                        else:
                            sign=1. if i<j else -1.
                            form={self.im0+self.edge_index[tuple(sorted((i,j)))]:-sign}
                        rows.append(shifted({k:-factor*v for k,v in form.items()}))
                block(rows,np.zeros(len(rows)),'psd')
            for g in range(ng):
                block([shifted({self.ep0+g:-1.}),shifted({g:-2.}),shifted({self.ep0+g:-1.})],[1.,0.,-1.],'soc')
            for line,(i,j) in enumerate(zip(f,t)):
                rating=c['branch'][line,RATE_A]
                if rating<=0:continue
                for bus,other,yy in ((i,j,self.yf[line]),(j,i,self.yt[line])):
                    real={};imag={}
                    add(real,voltage_form(int(bus),int(bus),yy[bus]));add(real,voltage_form(int(bus),int(other),yy[other]))
                    add(imag,voltage_form(int(bus),int(bus),yy[bus],True));add(imag,voltage_form(int(bus),int(other),yy[other],True))
                    block([{},shifted({i:-v for i,v in real.items()}),shifted({i:-v for i,v in imag.items()})],[rating/self.base,0.,0.],'soc')
        self.matrix=sparse.csc_matrix((vv,(rr,cc)),shape=(len(rhs),nv));self.rhs=np.asarray(rhs)
        self.cones=cones;self.solver=None
        self.settings=clarabel.DefaultSettings();self.settings.verbose=False;self.settings.max_threads=1
        self.settings.tol_gap_abs=1e-9;self.settings.tol_feas=1e-9;self.settings.tol_gap_rel=1e-9
        self.settings.max_iter=150

    def solve(self, loads_mw: np.ndarray) -> ACCostCertificate:
        loads=np.asarray(loads_mw,float)
        if loads.shape!=(self.nt,2*self.nb) or not np.isfinite(loads).all():raise ValueError('Finite T-by-2N nodal P/Q loads required')
        b=self.rhs.copy();b[:len(self.load_rows)]=loads.ravel()/self.base
        if self.solver is None:
            self.solver=clarabel.DefaultSolver(sparse.csc_matrix((self.nv,self.nv)),self.objective,self.matrix,b,self.cones,self.settings)
        else:self.solver.update(b=b)
        sol=self.solver.solve()
        if str(sol.status) not in ('Solved','AlmostSolved'):raise RuntimeError('AC relaxation: '+str(sol.status))
        dual=np.asarray(sol.z,float).copy();dual_violation=0.;primal_violation=0.
        slack=b-self.matrix@np.asarray(sol.x)
        for kind,start,size in self.cone_blocks:
            sl=slice(start,start+size)
            if kind=='nonnegative':dual[sl]=np.maximum(dual[sl],0.);primal_violation=max(primal_violation,float(np.maximum(-slack[sl],0).max(initial=0.)))
            elif kind=='soc':
                dual[sl]=project_soc(dual[sl]);dual_violation=max(dual_violation,float(max(0,np.linalg.norm(dual[sl][1:])-dual[sl][0])))
                primal_violation=max(primal_violation,float(max(0,np.linalg.norm(slack[sl][1:])-slack[sl][0])))
            elif kind=='psd':
                dual[sl]=project_psd_triangle(dual[sl])
                dual_violation=max(dual_violation,max(0.,-float(np.linalg.eigvalsh(smat_upper(dual[sl]))[0])))
                primal_violation=max(primal_violation,max(0.,-float(np.linalg.eigvalsh(smat_upper(slack[sl]))[0])))
            else:primal_violation=max(primal_violation,float(abs(slack[sl]).max(initial=0.)))
        residual=self.objective+self.matrix.T@dual
        correction=float(np.minimum(residual*self.lower,residual*self.upper).sum(dtype=np.longdouble))
        raw=float(-np.dot(b.astype(np.longdouble),dual.astype(np.longdouble))+correction)
        # Explicit conservative floating point allowance, separate from mathematical gap.
        rounding=1e-10*(1+float(abs(b*dual).sum())+float(abs(residual*np.maximum(abs(self.lower),abs(self.upper))).sum()))
        lower=(raw-rounding)*self.cost_scale+self.constant
        grad=-dual[:len(self.load_rows)].reshape(loads.shape)/self.base*self.cost_scale
        primal=float(self.objective@np.asarray(sol.x))*self.cost_scale+self.constant
        return ACCostCertificate(float(lower),primal,grad,loads.copy(),dual,
            correction*self.cost_scale,primal_violation,dual_violation,str(sol.status),int(sol.iterations),
            np.asarray(sol.x).reshape(self.nt,self.nlocal)[:,:self.ng]*self.base,np.asarray(sol.x).copy())


    def recover_controls(self, certificate: ACCostCertificate):
        """Recover voltage phases on a fixed tree and verify the full AC system.

        Acceptance uses every original AC row, not a rank tolerance. Loose
        voltage products cannot create a feasible certificate merely by projection.
        No nonlinear solver is invoked by this recovery routine.
        """
        from .causal_ac import physical_residuals,accepted
        if certificate.relaxed_primal_vector is None:raise ValueError('Primal conic witness required')
        x=np.asarray(certificate.relaxed_primal_vector).reshape(self.nt,self.nlocal)
        loads=certificate.anchor_load_mw;nb=self.nb
        gb=self.case['gen'][:,GEN_BUS].astype(int)
        if len(np.unique(gb))!=len(gb):return dict(certificate_success=False,recovery_reason='multiple generators per bus'),None
        adj={i:[] for i in range(nb)}
        for i,j in self.physical_edges:adj[i].append(j);adj[j].append(i)
        voltages=[];generation=[];reactive=[];product_residual=0.
        for row,load in zip(x,loads):
            wdiag=row[self.w0:self.w0+nb]
            if np.any(wdiag<=0):return dict(certificate_success=False,recovery_reason='nonpositive voltage square'),None
            products={e:complex(row[self.re0+k],row[self.im0+k]) for k,e in enumerate(self.edges)}
            angles=np.zeros(nb);seen={0};front=[0]
            for i in front:
                for j in sorted(adj[i]):
                    if j not in seen:
                        value=products[tuple(sorted((i,j)))];value=value if i<j else value.conjugate()
                        angles[j]=angles[i]-np.angle(value);seen.add(j);front.append(j)
            if len(seen)!=nb:return dict(certificate_success=False,recovery_reason='disconnected topology'),None
            voltage=np.sqrt(wdiag)*np.exp(1j*angles)
            for (i,j),product in products.items():product_residual=max(product_residual,abs(voltage[i]*voltage[j].conjugate()-product))
            injection=voltage*np.conjugate(self.y@voltage)*self.base
            pg=injection.real[gb]+load[:nb][gb];qg=injection.imag[gb]+load[nb:][gb]
            voltages.append(voltage);generation.append(pg);reactive.append(qg)
        witness=dict(voltage=np.asarray(voltages),pg=np.asarray(generation),qg=np.asarray(reactive))
        metrics=physical_residuals(self.source_case,loads,**witness)
        metrics['generation_cost_usd']=float(self.dt*sum(metrics['generation_cost_usd_per_hour']))
        valid=bool(accepted(metrics))
        if valid and certificate.lower_cost_usd>metrics['generation_cost_usd']+1e-5:raise ArithmeticError('Recovered AC cost is below the certified lower bound')
        metrics.update(certificate_success=valid,voltage_product_recovery_residual=float(product_residual),recovery_solver_invoked=False,solver_success=valid,
                       iterations=certificate.iterations,certified_cost_gap_usd=float(metrics['generation_cost_usd']-certificate.lower_cost_usd))
        return metrics,witness
