"""Energy-preserving interval reconstruction from complete measured job traces."""
from __future__ import annotations
import numpy as np


def interval_profile_w(time_seconds, power_watts, start_seconds, end_seconds,
                       *, slot_seconds=900., maximum_gap_seconds=120.):
    """Integrate the piecewise-linear trace on exact scheduler/slot endpoints.

    The final partial execution interval is padded with zero to a complete grid
    interval. It is never extrapolated beyond the scheduler end. Returned power
    is a full-slot mean, so sum(power)*slot_seconds is exactly the job energy.
    """
    t,p=np.asarray(time_seconds,float),np.asarray(power_watts,float)
    if t.ndim!=1 or t.shape!=p.shape or len(t)<2 or not np.isfinite(t).all() or not np.isfinite(p).all() or np.any(p<0) or np.any(np.diff(t)<=0):
        raise ValueError('Strictly ordered finite timestamps and nonnegative power required')
    if not np.isfinite([start_seconds,end_seconds,slot_seconds,maximum_gap_seconds]).all() or end_seconds<=start_seconds or slot_seconds<=0 or maximum_gap_seconds<=0:
        raise ValueError('Invalid execution interval or grid')
    if start_seconds<t[0] or end_seconds>t[-1]:raise ValueError('Complete endpoint coverage required')
    a=max(0,np.searchsorted(t,start_seconds,side='right')-1);b=min(len(t),np.searchsorted(t,end_seconds,side='left')+1)
    t,p=t[a:b],p[a:b]
    if np.max(np.diff(t))>maximum_gap_seconds:raise ValueError('Measurement gap exceeds declared limit')
    integral=np.r_[0,np.cumsum(.5*(p[:-1]+p[1:])*np.diff(t))]
    def primitive(x):
        idx=np.clip(np.searchsorted(t,x,side='right')-1,0,len(t)-2)
        dx=x-t[idx];slope=(p[idx+1]-p[idx])/(t[idx+1]-t[idx])
        return integral[idx]+p[idx]*dx+.5*slope*dx*dx
    n=int(np.ceil((end_seconds-start_seconds)/slot_seconds))
    edges=np.minimum(start_seconds+np.arange(n+1)*slot_seconds,end_seconds)
    energies=np.diff(primitive(edges));power=energies/slot_seconds
    return power,energies/3600.
