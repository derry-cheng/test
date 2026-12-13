"""Append-only HiGHS master: exact model reuse, bounds, and incumbent transfer."""
from __future__ import annotations
from types import SimpleNamespace
import time
import numpy as np
from scipy import sparse
import highspy

class PersistentMaster:
    def __init__(self):
        self.model=None;self.matrix=None;self.lower=None;self.upper=None
        self.objective=None;self.integer=None;self.solution=None
        self.load_seconds=0.;self.solve_seconds=0.;self.appended_rows=0;self.calls=0

    @staticmethod
    def _ok(status,operation):
        if status==highspy.HighsStatus.kError:raise RuntimeError('HiGHS '+operation+' failed')

    def solve(self,objective,matrix,lower,upper,varlower,varupper,integer,*,time_limit,seed=None,solution_limit=None):
        start=time.perf_counter();mat=sparse.csr_matrix(matrix,dtype=float);mat.sort_indices()
        obj=np.asarray(objective,float);lo=np.asarray(lower,float);hi=np.asarray(upper,float)
        vl=np.asarray(varlower,float);vu=np.asarray(varupper,float);integ=np.asarray(integer,np.uint8)
        if self.model is None:
            h=self.model=highspy.Highs();h.setOptionValue('output_flag',False);h.setOptionValue('threads',1);h.setOptionValue('parallel','off');h.setOptionValue('random_seed',20261209);h.setOptionValue('mip_rel_gap',1e-7)
            lp=highspy.HighsLp();lp.num_col_=len(obj);lp.num_row_=mat.shape[0]
            lp.col_cost_=obj;lp.col_lower_=vl;lp.col_upper_=vu;lp.row_lower_=lo;lp.row_upper_=hi
            lp.a_matrix_.format_=highspy.MatrixFormat.kRowwise;lp.a_matrix_.start_=mat.indptr.astype(np.int32);lp.a_matrix_.index_=mat.indices.astype(np.int32);lp.a_matrix_.value_=mat.data
            lp.integrality_=[highspy.HighsVarType.kInteger if x else highspy.HighsVarType.kContinuous for x in integ]
            self._ok(h.passModel(lp),'passModel');self.objective=obj.copy();self.integer=integ.copy()
        else:
            h=self.model;n=self.matrix.shape[0]
            if mat.shape[0]<n or not np.array_equal(obj,self.objective) or not np.array_equal(integ,self.integer):raise ValueError('Persistent master requires unchanged columns/objective/integrality')
            if (mat[:n]-self.matrix).nnz or not np.array_equal(lo[:n],self.lower) or not np.array_equal(hi[:n],self.upper):raise ValueError('Existing rows changed in append-only master')
            added=mat[n:]
            if added.shape[0]:
                self._ok(h.addRows(added.shape[0],lo[n:],hi[n:],added.nnz,added.indptr.astype(np.int32),added.indices.astype(np.int32),added.data),'addRows');self.appended_rows+=added.shape[0]
            self._ok(h.changeColsBounds(len(obj),np.arange(len(obj),dtype=np.int32),vl,vu),'changeColsBounds')
        self.matrix=mat.copy();self.lower=lo.copy();self.upper=hi.copy()
        warm=seed if seed is not None else self.solution
        if warm is not None:
            warm=np.asarray(warm,float);finite=np.flatnonzero(np.isfinite(warm)).astype(np.int32)
            self._ok(h.setSolution(len(finite),finite,warm[finite]),'setSolution')
        self.load_seconds+=time.perf_counter()-start
        self._ok(h.setOptionValue('time_limit',max(.001,float(time_limit))),'time_limit')
        if solution_limit is not None and int(solution_limit)<1:raise ValueError('Positive improving-solution limit required')
        self._ok(h.setOptionValue('mip_max_improving_sols',2147483647 if solution_limit is None else int(solution_limit)),'solution_limit')
        begin=time.perf_counter();self._ok(h.run(),'run');self.solve_seconds+=time.perf_counter()-begin;self.calls+=1
        status=h.getModelStatus();info=h.getInfo();solution=h.getSolution()
        x=np.asarray(solution.col_value,float) if info.primal_solution_status==highspy.SolutionStatus.kSolutionStatusFeasible else None
        if x is not None:self.solution=x.copy()
        mapping={highspy.HighsModelStatus.kOptimal:0,highspy.HighsModelStatus.kTimeLimit:1,highspy.HighsModelStatus.kIterationLimit:1,highspy.HighsModelStatus.kSolutionLimit:1,highspy.HighsModelStatus.kInfeasible:2,highspy.HighsModelStatus.kUnbounded:3}
        return SimpleNamespace(status=mapping.get(status,4),x=x,fun=float(info.objective_function_value) if x is not None else None,mip_dual_bound=float(info.mip_dual_bound),message=h.modelStatusToString(status),mip_gap=float(info.mip_gap),mip_node_count=int(info.mip_node_count))
