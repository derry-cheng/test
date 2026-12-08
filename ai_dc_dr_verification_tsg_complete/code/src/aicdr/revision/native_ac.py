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
    def solve(self,initial=None,max_iterations=100):
        if initial is None:
            va=np.zeros(9);vm=np.ones(9)
        else:va=np.angle(initial['voltage']);vm=abs(initial['voltage'])
        bounds=Bounds(np.r_[np.full(8,-np.pi),self.c['bus'][:,VMIN]],np.r_[np.full(8,np.pi),self.c['bus'][:,VMAX]])
        x0=np.clip(np.r_[va[self.nr],vm],bounds.lb,bounds.ub)
        result=minimize(lambda x:self.evaluate(x)['objective'],x0,jac=lambda x:self.evaluate(x)['objectivejac'],method='SLSQP',bounds=bounds,
            constraints=[dict(type='eq',fun=lambda x:self.evaluate(x)['eq'],jac=lambda x:self.evaluate(x)['eqjac']),dict(type='ineq',fun=lambda x:self.evaluate(x)['ineq'],jac=lambda x:self.evaluate(x)['ineqjac'])],
            options=dict(maxiter=max_iterations,ftol=1e-11,disp=False))
        r=self.evaluate(result.x);m=physical_residuals(self.case,self.load[None],r['voltage'][None],r['pg'][None],r['qg'][None]);m.update(solver_success=bool(result.success),iterations=int(result.nit),certificate_success=accepted(m))
        return m,{k:r[k] for k in ('voltage','pg','qg')}
