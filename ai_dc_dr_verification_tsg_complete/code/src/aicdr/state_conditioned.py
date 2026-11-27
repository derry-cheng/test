"""Gate-observable state and conditional work-survival curves.

The simulated meter is an observation of the constant-power replay, not an
additional raw public sensor. Future completion times never enter a forecast.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from aicdr.calibration_contract import metadata_features, _encoder, declared_runtime_seconds


@dataclass(frozen=True)
class GateObservation:
    job_ids: np.ndarray
    active: np.ndarray
    pending: np.ndarray
    elapsed_seconds: np.ndarray
    observed_power_mw: np.ndarray
    gate_seconds: float


def observe_gate(job_ids: np.ndarray, realized_start: np.ndarray,
                 realized_duration: np.ndarray, reconstructed_energy: np.ndarray,
                 gate_seconds: float) -> GateObservation:
    """Scoring-side sensor emulator, exposing only the state at the gate."""
    start=np.asarray(realized_start,dtype=float);duration=np.asarray(realized_duration,dtype=float)
    active=(start<gate_seconds)&(start+duration>gate_seconds)
    pending=start>=gate_seconds
    elapsed=np.where(active,gate_seconds-start,0.0)
    power=np.where(active,np.asarray(reconstructed_energy)*3600/duration,0.0)
    return GateObservation(np.asarray(job_ids).copy(),active,pending,elapsed,power,float(gate_seconds))


def occupied_fraction(duration: np.ndarray, elapsed: np.ndarray, horizon_slots: int=8,
                      slot_seconds: float=900.) -> np.ndarray:
    return np.clip((np.asarray(duration)[:,None]-np.asarray(elapsed)[:,None]
                    -np.arange(horizon_slots)[None,:]*slot_seconds)/slot_seconds,0.,1.)


class ConditionalWorkCurve:
    """Conditional expected GPU power and remaining service incidence.

    Each tree predicts a convex average of historical nonnegative, nonincreasing
    traces. Consequently the fitted curves preserve both shape restrictions
    without a manually chosen decay or reduction factor.
    """
    def __init__(self, gate_cutoff_seconds: float, horizon_slots: int=8, seed: int=34017):
        self.cutoff=gate_cutoff_seconds;self.horizon_slots=horizon_slots;self.seed=seed
        self.transform=_encoder()

    def fit(self, metadata: pd.DataFrame, labels: pd.DataFrame) -> "ConditionalWorkCurve":
        if np.any(labels.time_end.to_numpy()>self.cutoff) or np.any(metadata.time_submit.to_numpy()>=self.cutoff):
            raise ValueError("Only completed historical jobs may fit a gate forecast")
        if not np.array_equal(metadata.id_job,labels.id_job):
            raise ValueError("Metadata and historical labels are not aligned")
        x=self.transform.fit_transform(metadata_features(metadata))
        duration=labels.actual_runtime_seconds.to_numpy()
        gpus=metadata.requested_gpus.to_numpy()
        per_gpu=labels.actual_energy_mwh.to_numpy()*3.6e9/duration/gpus
        fraction=occupied_fraction(duration,np.zeros(len(duration)),self.horizon_slots)
        params=dict(n_estimators=64,max_depth=16,min_samples_leaf=10,max_features=.8,n_jobs=1,random_state=self.seed)
        self.pending_model=ExtraTreesRegressor(**params).fit(x,per_gpu[:,None]*fraction)
        # Each age uses all historical jobs still alive at that age. This is
        # conditional survival sampling, with no post-gate target as a feature.
        ages=np.array([0,900,1800,3600,7200,14400,28800,43200,57600,86400,172800,345600,604800,1209600.])
        xx=[];yy=[]
        for age in ages:
            keep=duration>age
            if not np.any(keep):
                continue
            xx.append(np.column_stack((x[keep],np.full(keep.sum(),np.log1p(age)),per_gpu[keep]/300.)))
            yy.append(occupied_fraction(duration[keep],np.full(keep.sum(),age),self.horizon_slots))
        self.active_model=ExtraTreesRegressor(**params).fit(np.concatenate(xx),np.concatenate(yy))
        self.training_jobs=len(metadata);self.training_age_samples=sum(len(v) for v in yy)
        return self

    def pending_power_watts_per_gpu(self,metadata: pd.DataFrame) -> np.ndarray:
        curve=self.pending_model.predict(self.transform.transform(metadata_features(metadata)))
        limit=declared_runtime_seconds(metadata.timelimit)
        cap=300*occupied_fraction(np.where(np.isfinite(limit),limit,np.inf),np.zeros(len(limit)),self.horizon_slots)
        curve=np.minimum(curve,cap)
        if np.any(curve < -1e-10) or np.any(curve>300+1e-10) or np.any(np.diff(curve,axis=1)>1e-8):
            raise RuntimeError("Conditional power curve violates its physical shape")
        return np.maximum(curve,0.)

    def active_survival(self,metadata: pd.DataFrame,elapsed_seconds: np.ndarray,
                        observed_power_watts_per_gpu: np.ndarray) -> np.ndarray:
        x=self.transform.transform(metadata_features(metadata))
        curve=self.active_model.predict(np.column_stack((x,np.log1p(elapsed_seconds),observed_power_watts_per_gpu/300.)))
        limit=declared_runtime_seconds(metadata.timelimit)
        cap=occupied_fraction(np.where(np.isfinite(limit),limit,np.inf),elapsed_seconds,self.horizon_slots)
        curve=np.minimum(curve,cap)
        if np.any(curve < -1e-10) or np.any(curve>1+1e-10) or np.any(np.diff(curve,axis=1)>1e-8):
            raise RuntimeError("Conditional survival violates probability or monotonicity")
        return np.clip(curve,0.,1.)


def empirical_conditional_curve(samples: np.ndarray, scale: np.ndarray,
                                elapsed_seconds: np.ndarray, horizon_slots: int=8) -> np.ndarray:
    """Exact empirical E[slot occupancy | duration > observed elapsed]."""
    sample=np.sort(np.asarray(samples,dtype=float));sample=sample[np.isfinite(sample)&(sample>0)]
    if len(sample)==0:
        raise ValueError("Empirical conditional survival requires positive historical durations")
    tail=np.r_[np.cumsum(sample[::-1])[::-1],0.]
    scale=np.maximum(np.asarray(scale,dtype=float),1e-12)
    elapsed=np.maximum(np.asarray(elapsed_seconds,dtype=float),0.)
    lower=(elapsed[:,None]+np.arange(horizon_slots)[None,:]*900)/scale[:,None]
    upper=lower+900/scale[:,None]
    def positive_sum(v):
        idx=np.searchsorted(sample,v,side="right")
        return tail[idx]-(len(sample)-idx)*v
    denominator=len(sample)-np.searchsorted(sample,elapsed/scale,side="right")
    numerator=(positive_sum(lower)-positive_sum(upper))*scale[:,None]/900
    # Outside historical support, reserving the observed active job throughout
    # the event is the admissible upper envelope; it uses no future duration.
    curve=np.divide(numerator,denominator[:,None],out=np.ones_like(numerator),where=denominator[:,None]>0)
    return np.clip(curve,0.,1.)
