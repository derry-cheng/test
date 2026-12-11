"""Exact payment allocation under pointwise or joint scenario credit limits."""
from __future__ import annotations
from dataclasses import dataclass
import warnings
import numpy as np
from scipy import sparse
from scipy.optimize import linprog

@dataclass(frozen=True)
class Allocation:
    cell_credit_mw: np.ndarray
    paid_mwh: float
    scenario_excess_mwh: np.ndarray
    maximum_constraint_violation: float
    optimal: bool
    objective_upper_mwh: float


def allocate_safe_credit(invoice_ceiling_mw, safe_credit_mw, quote_mwh, *, slot_hours=.25, signed_delivery_cap_mwh=None):
    """Maximize paid quantity with no unsupported cell credit.

    Every maximizer has total min(quote, signed cap, sum min(invoice, safe)); proportional
    division among the safe caps is an exact selection from that optimal face.
    """
    invoice, safe = np.asarray(invoice_ceiling_mw, float), np.asarray(safe_credit_mw, float)
    if invoice.ndim != 1 or invoice.shape != safe.shape or not np.isfinite(invoice).all() or not np.isfinite(safe).all():
        raise ValueError("Aligned finite credit vectors are required")
    if quote_mwh < 0 or not np.isfinite(quote_mwh) or slot_hours <= 0 or np.any(invoice < 0) or np.any(safe < 0):
        raise ValueError("Nonnegative credit/quote and positive interval are required")
    cap = np.minimum(invoice, safe); total = float(cap.sum()*slot_hours)
    if signed_delivery_cap_mwh is not None and not np.isfinite(signed_delivery_cap_mwh):
        raise ValueError("Signed delivery cap must be finite when supplied")
    delivery = np.inf if signed_delivery_cap_mwh is None else max(0.,float(signed_delivery_cap_mwh))
    paid = min(float(quote_mwh), total, delivery)
    out = np.zeros_like(cap) if total == 0 else cap * (paid/total)
    return Allocation(out, paid, np.zeros(1), 0., True, paid)


def allocate_scenario_credit(invoice_ceiling_mw, scenario_true_credit_mw,
                             quote_mwh, mean_budget_mwh, tail_budget_mwh,
                             *, slot_hours=.25, tail_level=.9,
                             physical_reserve_mwh=None):
    """Solve the exact mean/CVaR payment LP on a declared finite trajectory set.

    The physical reserve is added to each scenario's loss before the mean/tail
    constraints. A feasible scenario LP is a finite-set certificate; a population
    guarantee additionally needs coverage of that set and its physical reserve.
    """
    cap = np.asarray(invoice_ceiling_mw, float)
    truth = np.asarray(scenario_true_credit_mw, float)
    if cap.ndim != 1 or truth.ndim != 2 or truth.shape[1] != len(cap) or len(truth) == 0:
        raise ValueError("Expected cell caps and scenario-by-cell reference credits")
    if any(not np.isfinite(x).all() or np.any(x < 0) for x in (cap,truth)):
        raise ValueError("Finite nonnegative inputs required")
    if min(quote_mwh,mean_budget_mwh,tail_budget_mwh) < 0 or slot_hours <= 0 or not 0 <= tail_level < 1:
        raise ValueError("Invalid quantity, risk budget, or tail level")
    ns, nc = truth.shape
    reserve = np.zeros(ns) if physical_reserve_mwh is None else np.asarray(physical_reserve_mwh,float)
    if reserve.shape != (ns,) or not np.isfinite(reserve).all() or np.any(reserve<0):
        raise ValueError("One nonnegative physical reserve per scenario is required")
    tail_k = max(1,int(np.ceil((1-tail_level)*ns-1e-12)))
    # x: paid power; t: scenario-cell excess; v: tail threshold; u: tail surplus.
    nt=ns*nc; v=nc+nt; u=v+1; nv=u+ns
    rows=[]; lower=[]
    A=sparse.hstack([sparse.vstack([sparse.eye(nc)]*ns),-sparse.eye(nt),sparse.csr_matrix((nt,1+ns))],format='csr')
    rows.append(A); lower.extend(truth.ravel())
    r=sparse.lil_matrix((1,nv));r[0,:nc]=slot_hours;rows.append(r.tocsr());lower.append(quote_mwh)
    r=sparse.lil_matrix((1,nv));r[0,nc:v]=slot_hours/ns;rows.append(r.tocsr());lower.append(mean_budget_mwh-reserve.mean())
    r=sparse.lil_matrix((ns,nv))
    for s in range(ns):r[s,nc+s*nc:nc+(s+1)*nc]=slot_hours;r[s,v]=-1;r[s,u+s]=-1
    rows.append(r.tocsr());lower.extend(-reserve)
    r=sparse.lil_matrix((1,nv));r[0,v]=1;r[0,u:]=1/tail_k;rows.append(r.tocsr());lower.append(tail_budget_mwh)
    matrix=sparse.vstack(rows,format='csc');rhs=np.asarray(lower)
    objective=np.r_[-np.full(nc,slot_hours),np.zeros(nv-nc)]
    bounds=[(0,float(c)) for c in cap]+[(0,None)]*(nv-nc)
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options detected')
        ans=linprog(objective,A_ub=matrix,b_ub=rhs,bounds=bounds,method='highs',options={'threads':1,'dual_feasibility_tolerance':1e-9,'primal_feasibility_tolerance':1e-9})
    if not ans.success:
        raise RuntimeError('Credit-allocation LP: '+ans.message)
    x=np.maximum(ans.x[:nc],0.);loss=np.maximum(x[None]-truth,0).sum(axis=1)*slot_hours+reserve
    violation=max(float(np.maximum(matrix@ans.x-rhs,0).max(initial=0)),float(np.maximum(x-cap,0).max(initial=0)),float(max(0,loss.mean()-mean_budget_mwh)),float(max(0,np.sort(loss)[-tail_k:].mean()-tail_budget_mwh)))
    if violation>2e-7:raise ArithmeticError('Independent payment LP verification failed')
    return Allocation(x,float(x.sum()*slot_hours),loss,violation,True,float(-ans.fun))
