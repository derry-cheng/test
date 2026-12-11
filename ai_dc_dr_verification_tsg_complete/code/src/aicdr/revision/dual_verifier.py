"""Solver-independent evaluation of a stored finite-box conic dual certificate."""
import numpy as np


def verify_conic_cost_dual(model, loads, dual):
    """Re-evaluate cone membership and the weak-duality residual correction.

    `model` is a fixed ACRelaxation matrix/box object. No optimization solver is
    called. A failed cone check invalidates the certificate rather than repairing
    it silently. The same declared floating-point reserve is applied explicitly.
    """
    l=np.asarray(loads,float);z=np.asarray(dual,float)
    if l.shape!=(model.nt,2*model.nb) or z.shape!=model.rhs.shape or not np.isfinite(l).all() or not np.isfinite(z).all():raise ValueError('Finite aligned load and dual arrays required')
    cone_error=0.
    for kind,start,size in model.cone_blocks:
        v=z[start:start+size]
        if kind=='nonnegative':cone_error=max(cone_error,float(np.maximum(-v,0).max(initial=0.)))
        elif kind=='soc':cone_error=max(cone_error,float(max(0.,np.linalg.norm(v[1:])-v[0])))
        elif kind=='psd':
            from .ac_relaxation import smat_upper
            cone_error=max(cone_error,max(0.,-float(np.linalg.eigvalsh(smat_upper(v))[0])))
        elif kind!='zero':raise ValueError('Unknown dual cone')
    if cone_error>1e-12:raise ArithmeticError('Stored multiplier is outside a dual cone')
    b=model.rhs.copy();b[:len(model.load_rows)]=l.ravel()/model.base
    residual=model.objective+model.matrix.T@z
    correction=np.minimum(residual*model.lower,residual*model.upper).sum(dtype=np.longdouble)
    raw=-np.dot(b.astype(np.longdouble),z.astype(np.longdouble))+correction
    allowance=1e-10*(1+float(abs(b*z).sum())+float(abs(residual*np.maximum(abs(model.lower),abs(model.upper))).sum()))
    return dict(lower_cost_usd=float((raw-allowance)*model.cost_scale+model.constant),
                gradient_usd_per_mw=-z[:len(model.load_rows)].reshape(l.shape)/model.base*model.cost_scale,
                residual_correction_usd=float(correction*model.cost_scale),rounding_reserve_usd=allowance*model.cost_scale,
                maximum_dual_cone_violation=cone_error,solver_invoked=False)
