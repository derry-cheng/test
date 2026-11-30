"""Independent properties of the added finite-sample calibration solver."""
from pathlib import Path
import sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aicdr.certified_calibration import coherent_rank_basis,fit_certified_weights,fit_overlap_with_mse

class CoherentBasisTests(unittest.TestCase):
 def test_whole_trajectories_and_mean_recovery(self):
  x=np.array([[[1.,10.],[8.,0.],[2.,3.],[6.,9.]]])
  b=coherent_rank_basis(x,2)
  np.testing.assert_allclose(b.mean(-1),x.mean(1),atol=1e-14)
  np.testing.assert_allclose(b[0,:,0],x[0,[1,2]].mean(0))
  np.testing.assert_allclose(b[0,:,1],x[0,[0,3]].mean(0))
 def test_input_validation(self):
  for x,g in [(np.zeros((2,5,3)),2),(np.full((2,4,3),np.nan),2),(np.full((2,4,3),-1.),2)]:
   with self.assertRaises(ValueError):coherent_rank_basis(x,g)
 def test_day_permutation(self):
  x=np.random.default_rng(3).uniform(size=(5,12,2,3));order=[4,1,3,0,2]
  np.testing.assert_allclose(coherent_rank_basis(x[order],3),coherent_rank_basis(x,3)[order])

class CalibrationQPTests(unittest.TestCase):
 def data(self):
  y=np.array([[.2,.6],[1.,.1],[.3,.2],[.8,.2],[.1,1.]])
  c=np.stack([np.full_like(y,.2),np.full_like(y,1.2),np.zeros_like(y)],-1)
  return c,y,np.zeros_like(y)
 def test_scalar_analytic_optimum(self):
  y=np.full((8,3),.4);c=np.stack([np.zeros_like(y),np.ones_like(y)],-1)
  f=fit_certified_weights(c,y,np.zeros_like(y))
  np.testing.assert_allclose(f['weights'],[.6,.4],atol=1e-8)
  self.assertLess(f['calibration_mse_mw2'],1e-16)
  self.assertLess(abs(f['certificate']['primal_dual_gap']),1e-8)
 def test_original_nested_positive_part_identity(self):
  rng=np.random.default_rng(2);a,b,m=rng.uniform(-1,4,size=(3,10000))
  np.testing.assert_allclose(np.maximum(np.maximum(a-m,0)-np.maximum(b-m,0),0),np.maximum(a-np.maximum(b,m),0),atol=1e-14)
 def test_mean_and_upper_ceil_tail_reconstruction(self):
  c,y,m=self.data();bm=.01;bt=.018;f=fit_certified_weights(c,y,m,bm,bt,level=.75)
  pred=np.tensordot(c,f['weights'],axes=([-1],[0]));loss=np.maximum(pred-np.maximum(y,m),0).sum(1)*.25
  self.assertEqual(f['tail_count'],2);self.assertLessEqual(loss.mean(),bm+1e-9)
  self.assertLessEqual(np.sort(loss)[-2:].mean(),bt+1e-9)
  self.assertAlmostEqual(f['calibration_tail_false_mwh'],np.sort(loss)[-2:].mean(),places=12)
 def test_constraints_cannot_improve_unconstrained_mse(self):
  c,y,m=self.data();u=fit_certified_weights(c,y,m);q=fit_certified_weights(c,y,m,.005,.01)
  self.assertGreaterEqual(q['calibration_mse_mw2']+1e-10,u['calibration_mse_mw2'])
 def test_numerical_certificate_and_simplex(self):
  c,y,m=self.data();f=fit_certified_weights(c,y,m,.01,.018)
  for k in ('primal_residual_inf','dual_residual_inf','dual_cone_violation','primal_cone_violation','complementarity_abs','simplex_residual'):self.assertLess(f['certificate'][k],1e-7,k)
  self.assertGreaterEqual(min(f['weights']),-1e-9)
 def test_permutation_and_power_unit_scaling(self):
  c,y,m=self.data();f=fit_certified_weights(c,y,m,.01,.018)
  g=fit_certified_weights(c[::-1],y[::-1],m[::-1],.01,.018)
  h=fit_certified_weights(c*1e-3,y*1e-3,m,.01e-3,.018e-3)
  np.testing.assert_allclose(np.tensordot(c,f['weights'],axes=([-1],[0])),np.tensordot(c,g['weights'],axes=([-1],[0])),atol=1e-7)
  self.assertAlmostEqual(f['calibration_mse_mw2'],h['calibration_mse_mw2']*1e6,places=7)
 def test_bad_budgets_shapes_and_nonfinite_inputs(self):
  c,y,m=self.data()
  for kwargs in ({'total_budget':-1},{'tail_budget':float('nan')},{'level':1.},{'dt':0}):
   with self.assertRaises(ValueError):fit_certified_weights(c,y,m,**kwargs)
  with self.assertRaises(ValueError):fit_certified_weights(c,y[1:],m)
  c[0,0,0]=np.nan
  with self.assertRaises(ValueError):fit_certified_weights(c,y,m)
 def test_fractional_common_meter_solution_and_domain(self):
  c,y,m=self.data();f=fit_certified_weights(c,y,m,.01,.018)
  h=fit_overlap_with_mse(c,y,m,.01,.018,f['calibration_mse_mw2']+1e-6)
  pred=np.tensordot(c,h['weights'],axes=([-1],[0]));ratio=2*np.minimum(pred,y).sum()/(pred.sum()+y.sum())
  self.assertAlmostEqual(h['objective'],ratio,places=6)
  self.assertLessEqual(np.mean((pred-y)**2),f['calibration_mse_mw2']+1.01e-6)
  with self.assertRaises(ValueError):fit_overlap_with_mse(c,y,m+.1,.01,.018,1.)

if __name__=='__main__':unittest.main()
