"""Conditional service distributions from submission-time workload records.

Only the explicitly listed request fields enter the encoder. Completed duration
and power pairs enter training after the frozen information cutoff. Forest
partitions can target the occupied-power trajectory itself, so the quadratic
prediction objective matches the physical quantity later used for credit.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.preprocessing import OneHotEncoder
from sklearn.ensemble import ExtraTreesRegressor
from .nov29_conditional_queue import ConditionalServiceLaw


class RequestEncoder:
    """Encode available declarations without completion or allocated-state data."""
    numeric = ('requested_gpus', 'timelimit', 'cpus_req', 'memory_mib')
    categorical = ('id_user', 'partition', 'constraints')

    @staticmethod
    def frame(meta, raw):
        r = raw.loc[meta.index]
        memory = r.mem_req.to_numpy(np.uint64)
        memory = np.bitwise_and(memory, np.uint64((1 << 63)-1)).astype(float)
        f = pd.DataFrame(index=meta.index)
        f['requested_gpus'] = meta.requested_gpus.to_numpy(float)
        f['timelimit'] = np.minimum(meta.timelimit.to_numpy(float)*60, 86400*30)
        f['cpus_req'] = r.cpus_req.to_numpy(float)
        f['memory_mib'] = memory
        for c in RequestEncoder.categorical:
            f[c] = r[c].fillna('missing').astype(str).to_numpy()
        time = meta.time_submit.to_numpy(float)
        for period, name in ((86400., 'day'), (604800., 'week')):
            f[name+'_sin'] = np.sin(2*np.pi*time/period)
            f[name+'_cos'] = np.cos(2*np.pi*time/period)
        return f

    def fit(self, frame):
        self.encoder = OneHotEncoder(handle_unknown='ignore', sparse_output=False,
                                     dtype=np.float32).fit(frame[list(self.categorical)])
        return self

    def transform(self, frame):
        x = np.log1p(np.maximum(frame[list(self.numeric)].to_numpy(float), 0))
        calendar = frame[['day_sin','day_cos','week_sin','week_cos']].to_numpy(float)
        return np.column_stack((x, calendar, self.encoder.transform(frame[list(self.categorical)]))).astype(np.float32)


class TrajectoryServiceLaw(ConditionalServiceLaw):
    """Joint empirical law in partitions fitted to a physical response target."""
    def __init__(self, *, target='occupied_power', n_estimators=64,
                 min_samples_leaf=5, max_depth=20, random_state=44001):
        super().__init__(n_estimators, min_samples_leaf, max_depth, random_state)
        if target not in ('occupied_power', 'log_pair'):
            raise ValueError('Unknown physical partition objective')
        self.target = target

    def fit(self, features, durations, power_watts_per_gpu):
        x = np.asarray(features, dtype=np.float32)
        self.duration = np.asarray(durations, float)
        self.power = np.asarray(power_watts_per_gpu, float)
        if np.any(self.duration <= 0) or np.any(self.power < 0) or not np.isfinite(x).all():
            raise ValueError('Training observations violate physical input requirements')
        if self.target == 'occupied_power':
            age = np.arange(24)*900.
            y = np.clip((self.duration[:,None]-age)/900., 0, 1)*self.power[:,None]
        else:
            y = np.column_stack((np.log1p(self.duration), np.log1p(self.power)))
            y = (y-y.mean(axis=0))/np.maximum(y.std(axis=0), 1e-12)
        self.forest = ExtraTreesRegressor(n_estimators=self.n_estimators,
            min_samples_leaf=self.min_samples_leaf, max_depth=self.max_depth,
            max_features=1., n_jobs=1, random_state=self.random_state).fit(x,y)
        self.members, self.parents = [], []
        for tree in self.forest.estimators_:
            paths = tree.decision_path(x).tocsc()
            self.members.append([paths.indices[paths.indptr[n]:paths.indptr[n+1]]
                                 for n in range(paths.shape[1])])
            parent = np.full(tree.tree_.node_count, -1, int)
            for n, (left,right) in enumerate(zip(tree.tree_.children_left,tree.tree_.children_right)):
                if left >= 0:
                    parent[left] = n
                    parent[right] = n
            self.parents.append(parent)
        return self


class SignatureServiceLaw(TrajectoryServiceLaw):
    """Posterior predictive mixture for repeated, identical request signatures.

    The empirical joint law shares its entire duration/power observation. A
    concentration-four prior uses the forest distribution; the posterior mass
    of a completed signature group is n/(n+4). Calendar coordinates are excluded
    from identity matching. Only completed observations supplied to fit enter.
    """
    def __init__(self, *, prior_count=4., **kwargs):
        if prior_count <= 0:
            raise ValueError('Positive prior concentration is required')
        super().__init__(**kwargs)
        self.prior_count=float(prior_count)

    def fit(self, features, durations, power_watts_per_gpu):
        super().fit(features, durations, power_watts_per_gpu)
        x=np.asarray(features,dtype=np.float32)
        self.signature_columns=np.r_[np.arange(4),np.arange(8,x.shape[1])]
        self.signature_groups={}
        for i,row in enumerate(np.ascontiguousarray(x[:,self.signature_columns])):
            self.signature_groups.setdefault(row.tobytes(),[]).append(i)
        self.signature_groups={k:np.asarray(v,int) for k,v in self.signature_groups.items()}
        return self

    def sample(self, features, elapsed, n_samples, rng):
        duration,power,audit=super().sample(features,elapsed,n_samples,rng)
        x=np.asarray(features,dtype=np.float32);elapsed=np.asarray(elapsed,float)
        count=0
        for j,row in enumerate(np.ascontiguousarray(x[:,self.signature_columns])):
            ix=self.signature_groups.get(row.tobytes())
            if ix is None:continue
            ix=ix[self.duration[ix]>elapsed[j]]
            if not len(ix):continue
            use=rng.random(n_samples)<len(ix)/(len(ix)+self.prior_count)
            selected=rng.choice(ix,size=int(use.sum()),replace=True)
            duration[use,j]=self.duration[selected];power[use,j]=self.power[selected]
            count+=int(use.sum())
        audit=dict(audit);audit['signature_posterior_draws']=count
        return duration,power,audit

    def expected_pending_power_curve(self, features, *args, **kwargs):
        curve=super().expected_pending_power_curve(features,*args,**kwargs)
        x=np.asarray(features,dtype=np.float32)
        age=np.arange(curve.shape[1])*900.
        for j,row in enumerate(np.ascontiguousarray(x[:,self.signature_columns])):
            ix=self.signature_groups.get(row.tobytes())
            if ix is None:continue
            alpha=len(ix)/(len(ix)+self.prior_count)
            empirical=(np.clip((self.duration[ix,None]-age)/900.,0,1)*self.power[ix,None]).mean(axis=0)
            curve[j]=alpha*empirical+(1-alpha)*curve[j]
        return curve
