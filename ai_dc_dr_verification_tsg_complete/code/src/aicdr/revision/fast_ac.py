"""Immutable reduced AC network data; numerical controls remain explicitly scoped.

This restores the dependency of NativeACPolicy.  The reduced representation is
valid when each generator bus has exactly one online generator, as in case9.
"""
from __future__ import annotations
from copy import deepcopy
import numpy as np
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.idx_bus import BUS_TYPE, REF
from pypower.idx_gen import GEN_BUS
from pypower.idx_brch import F_BUS, T_BUS, RATE_A


class ReducedACPolicy:
    def __init__(self, case: dict, load: np.ndarray):
        self.case = deepcopy(case)
        for name in ('bus','gen','branch','gencost'):
            self.case[name]=np.asarray(self.case[name],dtype=float).copy()
        self.c = ext2int(deepcopy(self.case))
        self.scale = float(self.c['baseMVA'])
        self.nb = len(self.c['bus'])
        self.gb = self.c['gen'][:, GEN_BUS].astype(int)
        if len(np.unique(self.gb)) != len(self.gb):
            raise ValueError('Reduced policy requires one generator per generator bus')
        if self.nb != 9:
            raise ValueError('NativeACPolicy currently implements the declared nine-bus benchmark')
        self.load = np.asarray(load, dtype=float).copy()
        if self.load.shape != (2*self.nb,) or not np.isfinite(self.load).all():
            raise ValueError('Finite active/reactive nodal loads in internal bus order required')
        refs = np.flatnonzero(self.c['bus'][:, BUS_TYPE] == REF)
        if len(refs) != 1:
            raise ValueError('Exactly one reference angle is required')
        self.nr = np.setdiff1d(np.arange(self.nb), refs)
        self.pq = np.setdiff1d(np.arange(self.nb), self.gb)
        y, yf, yt = makeYbus(self.scale, self.c['bus'], self.c['branch'])
        self.y, self.yf, self.yt = y.toarray(), yf.toarray(), yt.toarray()
        self.f = self.c['branch'][:, F_BUS].astype(int)
        self.t = self.c['branch'][:, T_BUS].astype(int)
        self.cf = np.eye(self.nb)[self.f]
        self.ct = np.eye(self.nb)[self.t]
        self.ratings = np.where(self.c['branch'][:, RATE_A] > 0,
                                self.c['branch'][:, RATE_A], np.inf)
        self._last = None
        self._values = None
