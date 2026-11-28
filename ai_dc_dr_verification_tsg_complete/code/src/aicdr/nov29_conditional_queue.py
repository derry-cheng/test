"""Gate-causal conditional service laws and joint queue integration.

The forecasting queue uses sampled service completion times.  Signed resource
reservation remains an execution constraint and is never interpreted as an
estimate of actual completion.  No event outcome is accepted by this module.
"""
from __future__ import annotations

from dataclasses import dataclass
import heapq
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor


@dataclass
class ConditionalServiceLaw:
    """Empirical joint duration--power distribution inside forest partitions.

    Each tree supplies a conditional empirical law. Active-job survival is
    conditioned on elapsed service before the forest laws are mixed. When a
    leaf contains no surviving historical sample, its closest ancestor with
    observed survivors supplies that tree's conditional law. This is recorded
    as support extrapolation rather than filled with future outcomes.
    """
    n_estimators: int = 64
    min_samples_leaf: int = 10
    max_depth: int = 16
    random_state: int = 38029

    def fit(self, features, durations, power_watts_per_gpu):
        x=np.asarray(features,dtype=float)
        self.duration=np.asarray(durations,dtype=float)
        self.power=np.asarray(power_watts_per_gpu,dtype=float)
        if (np.any(self.duration<=0) or np.any(self.power<0)
                or not np.isfinite(x).all()):
            raise ValueError("Invalid completed-history distribution")
        y=np.column_stack((np.log1p(self.duration),np.log1p(self.power)))
        y=(y-y.mean(axis=0))/np.maximum(y.std(axis=0),1e-12)
        self.forest=ExtraTreesRegressor(n_estimators=self.n_estimators,
            min_samples_leaf=self.min_samples_leaf,max_depth=self.max_depth,
            max_features=1.,n_jobs=1,random_state=self.random_state).fit(x,y)
        self.members=[];self.parents=[]
        for tree in self.forest.estimators_:
            paths=tree.decision_path(x).tocsc()
            self.members.append([paths.indices[paths.indptr[n]:paths.indptr[n+1]]
                                 for n in range(paths.shape[1])])
            parent=np.full(tree.tree_.node_count,-1,dtype=int)
            for n,(left,right) in enumerate(zip(tree.tree_.children_left,tree.tree_.children_right)):
                if left>=0:parent[left]=n;parent[right]=n
            self.parents.append(parent)
        return self

    def sample(self, features, elapsed_seconds, samples, rng):
        x=np.asarray(features,dtype=float);elapsed=np.asarray(elapsed_seconds,dtype=float)
        leaves=self.forest.apply(x)
        duration=np.empty((samples,len(x)));power=duration.copy()
        backoffs=0;unsupported=0
        for j in range(len(x)):
            candidates=[];prob=[]
            for t,leaf in enumerate(leaves[j]):
                node=int(leaf);ids=self.members[t][node]
                alive=ids[self.duration[ids]>elapsed[j]]
                while len(alive)==0 and self.parents[t][node]>=0:
                    node=self.parents[t][node];ids=self.members[t][node]
                    alive=ids[self.duration[ids]>elapsed[j]]
                backoffs+=int(node!=leaf)
                candidates.append(alive)
                prob.append(len(alive)/len(ids))
            if sum(prob)==0:
                # The conditional empirical law has no support. Retain the
                # active job through the forecast horizon, explicitly count it.
                duration[:,j]=elapsed[j]+7200.;power[:,j]=0.;unsupported+=1
                continue
            trees=rng.choice(len(candidates),size=samples,p=np.array(prob)/sum(prob))
            for t in np.unique(trees):
                keep=np.flatnonzero(trees==t);chosen=rng.choice(candidates[t],size=len(keep))
                duration[keep,j]=self.duration[chosen];power[keep,j]=self.power[chosen]
        return duration,power,{"ancestor_backoffs":backoffs,"unsupported_active_jobs":unsupported}

    def expected_pending_power_curve(self,features,horizon_slots=8):
        """Exact forest expectation of occupied per-GPU power after job start.

        This is the marginal service curve, before any queue or site placement.
        Its leaf averages integrate the same joint duration/power distribution
        sampled by ``sample``. No Monte Carlo approximation is used here.
        """
        leaves=self.forest.apply(np.asarray(features,float))
        occupied=np.clip((self.duration[:,None]-np.arange(horizon_slots)[None,:]*900.)/900.,0.,1.)
        targets=np.clip(self.power,0,300)[:,None]*occupied
        curve=np.zeros((len(leaves),horizon_slots))
        for t in range(leaves.shape[1]):
            for leaf in np.unique(leaves[:,t]):
                curve[leaves[:,t]==leaf]+=targets[self.members[t][int(leaf)]].mean(axis=0)
        return curve/leaves.shape[1]


def empirical_samples(durations, powers, elapsed_seconds, samples, rng,
                      historical_scale=None, current_scale=None):
    """Joint empirical residual law, survival-conditioned without point decay."""
    duration=np.asarray(durations);power=np.asarray(powers);elapsed=np.asarray(elapsed_seconds)
    ratio=duration if historical_scale is None else duration/np.asarray(historical_scale)
    scale=np.ones(len(elapsed)) if current_scale is None else np.asarray(current_scale)
    d=np.empty((samples,len(elapsed)));p=d.copy();unsupported=0
    for j in range(len(elapsed)):
        ids=np.flatnonzero(ratio*scale[j]>elapsed[j])
        if len(ids)==0:
            d[:,j]=elapsed[j]+7200.;p[:,j]=0.;unsupported+=1
        else:
            chosen=rng.choice(ids,size=samples);d[:,j]=ratio[chosen]*scale[j];p[:,j]=power[chosen]
    return d,p,{"ancestor_backoffs":0,"unsupported_active_jobs":unsupported}


def queue_profiles(release_seconds, requested_gpus, job_ids, active,
                   elapsed_seconds, observed_power_mw, duration_samples,
                   pending_power_watts_per_gpu, capacity=224, horizon_slots=8,
                   return_components=False):
    """Integrate coupled FCFS queue paths using only gate-observable inputs.

    Active jobs are already occupying GPUs at time zero. Their observed power
    is held constant under the declared replay model. Pending jobs preserve the
    original FIFO order and are integrated over each sampled service interval.
    """
    release=np.asarray(release_seconds,float);gpu=np.asarray(requested_gpus,int)
    ids=np.asarray(job_ids);active=np.asarray(active,bool);elapsed=np.asarray(elapsed_seconds,float)
    observed=np.asarray(observed_power_mw,float);ds=np.asarray(duration_samples,float)
    ps=np.asarray(pending_power_watts_per_gpu,float)
    if ds.shape!=ps.shape or ds.shape[1]!=len(ids):raise ValueError("Samples must align with job identities")
    if np.any(gpu<=0) or np.any(gpu>capacity) or gpu[active].sum()>capacity:
        raise ValueError("Gate state violates GPU capacity")
    if np.any(ds[:,active]<=elapsed[active]):raise ValueError("Active samples must survive gate elapsed time")
    horizon=horizon_slots*900.;profiles=np.zeros((len(ds),horizon_slots));carry=np.zeros_like(profiles)
    a=np.flatnonzero(active);pending=np.flatnonzero(~active)
    order=pending[np.lexsort((ids[pending],release[pending]))]
    slot_lo=np.arange(horizon_slots)*900.;slot_hi=slot_lo+900.
    for s in range(len(ds)):
        running=[];used=int(gpu[a].sum())
        if len(a):
            remaining=ds[s,a]-elapsed[a]
            occupancy=np.clip(remaining[:,None]-slot_lo,0.,900.)/900.
            profiles[s]+=(observed[a,None]*occupancy).sum(axis=0)
            carry[s]=profiles[s]
            for j,left in zip(a,remaining):heapq.heappush(running,(float(left),int(j),int(gpu[j])))
        now=0.
        for j in order:
            now=max(now,float(release[j]),0.)
            while True:
                while running and running[0][0]<=now+1e-9:
                    _,_,freed=heapq.heappop(running);used-=freed
                if used+gpu[j]<=capacity:break
                if not running:raise RuntimeError("Inconsistent queue capacity accounting")
                now=max(now,running[0][0])
            if now>=horizon:break
            end=now+ds[s,j]
            overlap=np.maximum(np.minimum(end,slot_hi)-np.maximum(now,slot_lo),0.)/900.
            profiles[s]+=ps[s,j]*gpu[j]/1e6*overlap
            used+=int(gpu[j]);heapq.heappush(running,(float(end),int(j),int(gpu[j])))
    if return_components:return {"total":profiles,"carry_in":carry,"pending":profiles-carry}
    return profiles
