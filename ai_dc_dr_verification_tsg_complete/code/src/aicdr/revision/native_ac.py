"""Reduced native AC operating policy with analytic derivatives."""
import numpy as np
from scipy.optimize import minimize,Bounds
from pypower.idx_bus import VMIN, VMAX
from pypower.idx_gen import PMIN, PMAX, QMIN, QMAX
from .fast_ac import ReducedACPolicy
from .causal_ac import physical_residuals,accepted

class NativeACPolicy(ReducedACPolicy):
    """Native AC OPF by eliminating Pg and Qg through generator-bus balances.

    The remaining 17 voltage variables retain six nongenerator active balances
    and six PQ reactive balances. This is the native nonlinear OPF feasible set,
    with a fixed reference angle; there is no loss-participation restriction.
    """
    def evaluate(self,x):
        x=np.asarray(x,float)
        if self._last is not None and np.array_equal(x,self._last):return self._values
        theta=np.zeros(9);theta[self.nr]=x[:8];vm=x[8:17];v=vm*np.exp(1j*theta);unit=np.exp(1j*theta)
        current=self.y@v;power=v*current.conj()*self.scale
        pg=power.real[self.gb]+self.load[:9][self.gb];qg=power.imag[self.gb]+self.load[9:][self.gb]
        da=1j*v[:,None]*(np.diag(current)-self.y*v[None,:]).conj()*self.scale
        dv=(v[:,None]*(self.y*unit[None,:]).conj()+np.diag(current.conj()*unit))*self.scale;ds=np.c_[da[:,self.nr],dv]
        nongenerator=np.setdiff1d(np.arange(9),self.gb)
        eq=np.r_[power.real[nongenerator]+self.load[:9][nongenerator],power.imag[self.pq]+self.load[9:][self.pq]]/self.scale
        ej=np.vstack([ds.real[nongenerator],ds.imag[self.pq]])/self.scale
        flows=[];dflows=[]
        for Y,C,bus in ((self.yf,self.cf,self.f),(self.yt,self.ct,self.t)):
            cur=Y@v;vv=v[bus];sf=vv*cur.conj()*self.scale
            sa=1j*((C*v[None,:])*cur.conj()[:,None]-vv[:,None]*(Y*v[None,:]).conj())*self.scale
            sv=((C*unit[None,:])*cur.conj()[:,None]+vv[:,None]*(Y*unit[None,:]).conj())*self.scale
            flows.append(sf);dflows.append(np.c_[sa[:,self.nr],sv])
        flow=np.r_[*flows];dflow=np.vstack(dflows);rating=np.tile(self.ratings,2)
        branch=1-abs(flow)**2/rating**2;dj=-2*(flow.conj()[:,None]*dflow).real/rating[:,None]**2
        ineq=np.r_[branch,(pg-self.c['gen'][:,PMIN])/self.scale,(self.c['gen'][:,PMAX]-pg)/self.scale,(qg-self.c['gen'][:,QMIN])/self.scale,(self.c['gen'][:,QMAX]-qg)/self.scale]
        ij=np.vstack([dj,ds.real[self.gb]/self.scale,-ds.real[self.gb]/self.scale,ds.imag[self.gb]/self.scale,-ds.imag[self.gb]/self.scale])
        cost=self.c['gencost'][:,4:7];objective=float(np.sum(cost[:,0]*pg*pg+cost[:,1]*pg+cost[:,2])/1e4)
        oj=(2*cost[:,0]*pg+cost[:,1])@ds.real[self.gb]/1e4
        self._last=x.copy();self._values=dict(eq=eq,eqjac=ej,ineq=ineq,ineqjac=ij,objective=objective,objectivejac=oj,voltage=v,pg=pg,qg=qg)
        return self._values
    def solve(self,initial=None,max_iterations=100, *, previous_generation_mw=None,
              ramp_up_mw_per_hour=None, ramp_down_mw_per_hour=None, dt_hours=.25,
              terminal_generation_mw=None):
        # Dispatch constraints depend on the previously observed state, never on
        # a future realized task. The final call also enforces the common endpoint.
        original_lower=self.c['gen'][:,PMIN].copy()
        original_upper=self.c['gen'][:,PMAX].copy()
        if previous_generation_mw is not None:
            previous=np.asarray(previous_generation_mw,float)
            up=np.asarray(ramp_up_mw_per_hour,float)*dt_hours
            down=np.asarray(ramp_down_mw_per_hour,float)*dt_hours
            if previous.shape!=original_lower.shape or up.shape!=previous.shape or down.shape!=previous.shape or dt_hours<=0 or not all(np.isfinite(x).all() for x in (previous,up,down)) or np.any(up<0) or np.any(down<0):
                raise ValueError('Finite previous generation and per-generator ramp rates required')
            if terminal_generation_mw is not None:
                terminal=np.asarray(terminal_generation_mw,float)
                if terminal.shape!=previous.shape or not np.isfinite(terminal).all():
                    raise ValueError('Finite common terminal generation required')
            self.c['gen'][:,PMIN]=np.maximum(original_lower,previous-down)
            self.c['gen'][:,PMAX]=np.minimum(original_upper,previous+up)
            if terminal_generation_mw is not None:
                terminal=np.asarray(terminal_generation_mw,float)
                if terminal.shape!=previous.shape or not np.isfinite(terminal).all():
                    raise ValueError('Finite common terminal generation required')
                self.c['gen'][:,PMIN]=np.maximum(self.c['gen'][:,PMIN],terminal-up)
                self.c['gen'][:,PMAX]=np.minimum(self.c['gen'][:,PMAX],terminal+down)
            if np.any(self.c['gen'][:,PMIN]>self.c['gen'][:,PMAX]):
                self.c['gen'][:,PMIN]=original_lower;self.c['gen'][:,PMAX]=original_upper
                raise ValueError('Empty ramp-compatible dispatch interval')
        elif terminal_generation_mw is not None:
            raise ValueError('Terminal transition requires the chronological state')
        self._last=None
        if initial is None:
            va=np.zeros(9);vm=np.ones(9)
        else:va=np.angle(initial['voltage']);vm=abs(initial['voltage'])
        bounds=Bounds(np.r_[np.full(8,-np.pi),self.c['bus'][:,VMIN]],np.r_[np.full(8,np.pi),self.c['bus'][:,VMAX]])
        x0=np.clip(np.r_[va[self.nr],vm],bounds.lb,bounds.ub)
        active_lower=self.c['gen'][:,PMIN].copy()
        active_upper=self.c['gen'][:,PMAX].copy()
        try:
            result=minimize(lambda x:self.evaluate(x)['objective'],x0,jac=lambda x:self.evaluate(x)['objectivejac'],method='SLSQP',bounds=bounds,
                constraints=[dict(type='eq',fun=lambda x:self.evaluate(x)['eq'],jac=lambda x:self.evaluate(x)['eqjac']),dict(type='ineq',fun=lambda x:self.evaluate(x)['ineq'],jac=lambda x:self.evaluate(x)['ineqjac'])],
                options=dict(maxiter=max_iterations,ftol=1e-11,disp=False))
            r=self.evaluate(result.x)
        finally:
            self.c['gen'][:,PMIN]=original_lower
            self.c['gen'][:,PMAX]=original_upper
            self._last=None
        m=physical_residuals(self.case,self.load[None],r['voltage'][None],r['pg'][None],r['qg'][None])
        m.update(solver_success=bool(result.success),iterations=int(result.nit),certificate_success=accepted(m))
        m['policy_ramp_violation_mw']=float(np.maximum(np.maximum(active_lower-r['pg'],r['pg']-active_upper),0).max())
        m['certificate_success']=bool(m['certificate_success'] and m['policy_ramp_violation_mw']<=1e-5)
        return m,{k:r[k] for k in ('voltage','pg','qg')}
