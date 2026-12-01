"""Vectorized Newton AC verification with native PV voltage setpoints.

All rows solve the same AC equations as an individual polar Newton power flow.
No electrical input is rounded, sampled or omitted. Bounds are independently
reconstructed from complex bus/branch currents after convergence. Cases without
a feasible witness are returned to the constrained reactive-recourse solver.
"""
from __future__ import annotations
import copy
import numpy as np
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.idx_bus import BUS_TYPE, REF, PV, PQ, VM, VA, VMIN, VMAX
from pypower.idx_gen import GEN_BUS, PG, QG, PMIN, PMAX, QMIN, QMAX, VG
from pypower.idx_brch import F_BUS, T_BUS, BR_STATUS, RATE_A


def native_voltage_batch(base: dict, pd: np.ndarray, qd: np.ndarray,
                         scheduled_pg: np.ndarray, rating_factor: np.ndarray,
                         *, tolerance: float = 1e-10, max_iterations: int = 40) -> dict:
    """Solve a batch sharing one connected topology; powers use MW/MVAr."""
    case = ext2int(copy.deepcopy(base))
    bus, gen, branch = case['bus'], case['gen'], case['branch']
    pd, qd, scheduled_pg = map(lambda x: np.asarray(x, dtype=float), (pd, qd, scheduled_pg))
    n, nb = pd.shape
    if qd.shape != pd.shape or scheduled_pg.shape != (n, len(gen)):
        raise ValueError('Inconsistent batch dimensions')
    if not all(np.isfinite(x).all() for x in (pd, qd, scheduled_pg)):
        raise ValueError('Nonfinite electrical input')
    gb = gen[:, GEN_BUS].astype(int)
    if len(set(gb)) != len(gb):
        raise ValueError('This implementation requires one generator per generator bus')
    ref = np.flatnonzero(bus[:, BUS_TYPE] == REF)
    pv = np.flatnonzero(bus[:, BUS_TYPE] == PV)
    pq = np.flatnonzero(bus[:, BUS_TYPE] == PQ)
    if len(ref) != 1 or not np.isin(ref, gb).all():
        raise ValueError('Exactly one original slack generator is required')
    nonref = np.flatnonzero(gb != ref[0]); pvpq = np.r_[pv, pq]
    y, yf, yt = makeYbus(case['baseMVA'], bus, branch)
    y, yf, yt = y.toarray(), yf.toarray(), yt.toarray()
    voltage = np.tile(bus[:, VM] * np.exp(1j * np.deg2rad(bus[:, VA])), (n, 1))
    voltage[:, gb] = gen[:, VG] * np.exp(1j * np.angle(voltage[:, gb]))
    injection = (-pd - 1j * qd) / case['baseMVA']
    injection[:, gb] += scheduled_pg / case['baseMVA']
    diag = np.arange(nb)
    iterations = np.zeros(n, dtype=int); converged = np.zeros(n, dtype=bool)
    for step in range(max_iterations + 1):
        current = voltage @ y.T
        mismatch = voltage * current.conj() - injection
        f = np.concatenate((mismatch[:, pvpq].real, mismatch[:, pq].imag), axis=1)
        residual = np.max(abs(f), axis=1)
        new = (residual <= tolerance) & ~converged
        iterations[new] = step; converged |= new
        active = np.flatnonzero(~converged)
        if not len(active) or step == max_iterations:
            break
        v = voltage[active]; cur = current[active]; unit = v / np.maximum(abs(v), 1e-14)
        dva = -1j * v[:, :, None] * (y[None] * v[:, None, :]).conj()
        dva[:, diag, diag] += 1j * v * cur.conj()
        dvm = v[:, :, None] * (y[None] * unit[:, None, :]).conj()
        dvm[:, diag, diag] += cur.conj() * unit
        a = dva[:, pvpq][:, :, pvpq].real
        b = dvm[:, pvpq][:, :, pq].real
        c = dva[:, pq][:, :, pvpq].imag
        d = dvm[:, pq][:, :, pq].imag
        jac = np.concatenate((np.concatenate((a,b),axis=2),np.concatenate((c,d),axis=2)),axis=1)
        try:
            dx = np.linalg.solve(jac, -f[active, :, None])[:, :, 0]
        except np.linalg.LinAlgError:
            dx = np.empty_like(f[active])
            for i in range(len(active)):
                try: dx[i] = np.linalg.solve(jac[i], -f[active[i]])
                except np.linalg.LinAlgError: dx[i] = 0.
        angles, magnitudes = np.angle(v), abs(v)
        angles[:, pvpq] += dx[:, :len(pvpq)]
        magnitudes[:, pq] += dx[:, len(pvpq):]
        voltage[active] = magnitudes * np.exp(1j * angles)
    # Reconstruct every retained physical bound from the resulting AC state.
    current = voltage @ y.T
    supplied = voltage * current.conj() * case['baseMVA']
    actual_pg = scheduled_pg.copy()
    slack_index = int(np.flatnonzero(gb == ref[0])[0])
    actual_pg[:, slack_index] = supplied[:, ref[0]].real + pd[:, ref[0]]
    actual_qg = supplied[:, gb].imag + qd[:, gb]
    full_injection = -pd - 1j*qd
    full_injection[:, gb] += actual_pg + 1j*actual_qg
    balance = np.max(abs(supplied-full_injection),axis=1)
    sf = voltage[:, branch[:,F_BUS].astype(int)] * (voltage @ yf.T).conj() * case['baseMVA']
    st = voltage[:, branch[:,T_BUS].astype(int)] * (voltage @ yt.T).conj() * case['baseMVA']
    ratings = np.asarray(rating_factor)[:,None] * np.where(branch[:,RATE_A]>0,branch[:,RATE_A],np.inf)
    loading = np.max(np.maximum(abs(sf),abs(st))/ratings,axis=1)
    vm = abs(voltage)
    vbad = np.maximum(np.maximum(bus[:,VMIN]-vm, vm-bus[:,VMAX]),0).max(axis=1)
    pbad = np.maximum(np.maximum(gen[:,PMIN]-actual_pg, actual_pg-gen[:,PMAX]),0).max(axis=1)
    qbad = np.maximum(np.maximum(gen[:,QMIN]-actual_qg, actual_qg-gen[:,QMAX]),0).max(axis=1)
    deviation = np.max(abs(actual_pg[:,nonref]-scheduled_pg[:,nonref]),axis=1)
    success = (converged & np.isfinite(balance) & (balance<=1e-5) & (loading<=1+1e-6)
               & (vbad<=1e-6) & (pbad<=1e-5) & (qbad<=1e-5) & (deviation<=1e-6))
    costs = (actual_pg**2*case['gencost'][:,4]+actual_pg*case['gencost'][:,5]+case['gencost'][:,6]).sum(axis=1)
    return dict(voltage=voltage, pg=actual_pg, qg=actual_qg, sf=sf, st=st,
        converged=converged, certificate_success=success, iterations=iterations,
        generation_cost_usd_per_hour=costs, maximum_apparent_line_loading=loading,
        maximum_voltage_violation_pu=vbad, minimum_voltage_pu=vm.min(axis=1),
        maximum_voltage_pu=vm.max(axis=1), maximum_generator_active_violation_mw=pbad,
        maximum_generator_reactive_violation_mvar=qbad,
        maximum_nonreference_active_plan_deviation_mw=deviation,
        maximum_nodal_balance_residual_mva=balance,
        reference_generator_loss_recourse_mw=actual_pg[:,slack_index]-scheduled_pg[:,slack_index])
