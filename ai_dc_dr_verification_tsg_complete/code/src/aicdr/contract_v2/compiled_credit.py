"""Exact shared-task box support rows for a destination--start master."""
from __future__ import annotations
import numpy as np
from scipy import sparse
from aicdr.contract_v2.physical import task_maps

class CompiledCreditSupport:
    """Linear support expressions exploit one selected block per task.

    The absolute signed task coefficient is affine in its one-hot assignment.
    Therefore no continuous approximation or additional absolute-value binary is
    required. Electrical feasibility remains evaluated on declared trajectories.
    """
    def __init__(self,program,reference_starts,reference_sites,relative_radius,deficit_mw=0.):
        if not 0<=relative_radius<=1:raise ValueError('Relative radius must be in [0,1]')
        self.targets=[];self.coefficients=[];self.signed_constants=[];self.signed_coefficients=[]
        self.radius=float(relative_radius);self.program=program
        deficit=np.broadcast_to(np.asarray(deficit_mw,float),(program.n_sites,program.n_slots)).ravel()
        if not np.isfinite(deficit).all() or np.any(deficit<0):raise ValueError('Finite nonnegative independent deficit required')
        mask=program.service_mask.ravel();owners=program.owners
        for s,power in enumerate(program.power):
            A0,_=task_maps(reference_starts,reference_sites,reference_starts,reference_sites,program.runtime[s],n_sites=program.n_sites,n_slots=program.n_slots,service_mask=np.ones((program.n_sites,program.n_slots),bool))
            power=np.asarray(power,float);radius=relative_radius*power
            if not np.allclose(A0@power,program.references[s].ravel(),atol=2e-8,rtol=1e-10):raise ValueError('Reference incidence does not reconstruct the frozen task reference')
            block=program.blocks[s].tocoo();overlap=np.asarray(A0[block.row,owners[block.col]]).ravel()
            weighted=block.data*(1+relative_radius-2*relative_radius*overlap)
            coeff=sparse.csr_matrix((weighted,(block.row,block.col)),shape=block.shape)
            target=np.asarray(A0@(power-radius)).ravel()-deficit
            refcount=np.asarray(A0[mask].sum(axis=0)).ravel()
            eventenergy=np.asarray(program.blocks[s][mask].sum(axis=0)).ravel()
            count=np.divide(eventenergy,power[owners],out=np.zeros_like(eventenergy),where=power[owners]>0)
            signed_coeff=(eventenergy+radius[owners]*abs(refcount[owners]-count))*program.slot_hours
            signed_constant=float((refcount@power-deficit[mask].sum())*program.slot_hours)
            self.targets.append(target);self.coefficients.append(coeff)
            self.signed_constants.append(signed_constant);self.signed_coefficients.append(signed_coeff)

    def evaluate(self,assignment,profiles,ceiling):
        w=np.asarray(assignment,float);mask=self.program.service_mask.ravel();dt=self.program.slot_hours
        caps=[];signed=[]
        for s,p in enumerate(profiles):
            lower=self.targets[s]-self.coefficients[s]@w
            caps.append(np.minimum(np.maximum(ceiling-p.ravel(),0),np.maximum(lower,0)))
            signed.append(self.signed_constants[s]-self.signed_coefficients[s]@w)
        return np.asarray(caps),np.asarray(signed)
