"""Contract and counterfactual checks independent of paper-reported outcomes."""
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aicdr.calibration_contract import (
    declared_runtime_seconds, metadata_features, authorize_declaration,
    validate_declaration, entitlement_digest,
)
from aicdr.verification_rebuild import (
    fcfs_schedule, slot_profile, maximum_gpu_use, credit_metrics, fit_reference_weights,
)
from aicdr.state_conditioned import observe_gate,empirical_conditional_curve,ConditionalWorkCurve


class CalibrationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.metadata = pd.DataFrame({
            "id_job":[1,2],"id_user":[7,7],"time_submit":[100,200],"timelimit":[60,4294967295],
            "gres_req":["gpu:volta:2","gpu:volta:1"],"cpus_req":[4,8],
            "mem_req":[100,200],"partition":["a","a"],"constraints":["v","v"],"job_type":["batch","batch"],
        })

    def test_integer_time_limit_is_minutes_and_unlimited_stays_unbounded(self):
        values=declared_runtime_seconds(np.array([1,60,720,4294967294,4294967295,0]))
        np.testing.assert_equal(values[:3],[60,3600,43200])
        self.assertTrue(np.isnan(values[3:]).all())

    def test_outcome_columns_never_change_prediction_features(self):
        before=metadata_features(self.metadata)
        altered=self.metadata.assign(time_start=[-100,1e12],time_end=[1e12,-100],
                                     actual_energy_mwh=[1000,0],powerusage_watts_avg=[9999,0],state=[5,0])
        pd.testing.assert_frame_equal(before,metadata_features(altered))

    def test_gpu_allocation_is_not_submission_feature(self):
        a=metadata_features(self.metadata.assign(gres_alloc=["gpu:32","gpu:64"]))
        b=metadata_features(self.metadata.assign(gres_alloc=["gpu:1","gpu:1"]))
        pd.testing.assert_frame_equal(a,b)


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.issuer=pd.DataFrame({"id_job":[1,2],"submit_slot":[0,1],"requested_gpus":[1,2],
            "runtime_upper_slots":[4,8],"queue_allowance_slots":[24,24],"deadline_slot":[28,33],
            "issuer_identity":["scheduler","scheduler"],"predicted_energy_mwh":[.01,.02],
            "predicted_power_mw":[.01,.01],"timelimit":[60,120]})

    def test_runtime_gpu_and_window_inflation_rejected(self):
        for name in ["runtime_upper_slots","requested_gpus","queue_allowance_slots","deadline_slot","submit_slot"]:
            claim=self.issuer.copy();claim[name]=claim[name]+1
            self.assertFalse(validate_declaration(claim,self.issuer)[0],name)
            with self.assertRaises(ValueError):authorize_declaration(claim,self.issuer)

    def test_prediction_and_unused_raw_metadata_injection_is_canonicalized(self):
        claim=self.issuer.assign(predicted_energy_mwh=[1000,2000],predicted_power_mw=[900,900],timelimit=[1e9,1e9])
        canonical=authorize_declaration(claim,self.issuer)
        pd.testing.assert_frame_equal(canonical,self.issuer)
        canonical.loc[0,"predicted_energy_mwh"]=999
        self.assertEqual(self.issuer.predicted_energy_mwh.iloc[0],.01)

    def test_duplicate_job_id_cannot_create_work_credit(self):
        duplicate=pd.concat([self.issuer,self.issuer.iloc[:1]],ignore_index=True)
        self.assertFalse(validate_declaration(duplicate,self.issuer)[0])
        with self.assertRaises(ValueError):entitlement_digest(duplicate)


class PairedReplayTests(unittest.TestCase):
    def test_partial_slot_integration_conserves_energy(self):
        result=slot_profile(np.array([100.,850.]),np.array([300.,1400.]),np.array([.12,.56]),4)
        self.assertAlmostEqual(result.sum()*.25,.68,places=12)

    def test_nonpreemptive_pair_preserves_work_and_capacity(self):
        release=np.array([0.,100.,900.,1000.]);duration=np.array([1200.,900.,1800.,600.])
        gpu=np.array([1,1,2,1]);ids=np.arange(4)
        no=fcfs_schedule(release,duration,gpu,ids,2)
        event=fcfs_schedule(release,duration,gpu,ids,2,(900.,1800.))
        self.assertEqual(event[0],0.)
        self.assertEqual(event[1],100.)
        self.assertTrue(np.all(event>=no))
        self.assertFalse(np.any((event>=900)&(event<1800)))
        self.assertLessEqual(maximum_gpu_use(event,duration,gpu),2)
        energy=np.array([.1,.2,.3,.4])
        self.assertAlmostEqual(slot_profile(no,duration,energy,10).sum()*.25,1.,places=12)
        self.assertAlmostEqual(slot_profile(event,duration,energy,10).sum()*.25,1.,places=12)

    def test_prediction_perturbation_cannot_change_paired_truth(self):
        release=np.array([0.,100.]);duration=np.array([300.,400.]);gpu=np.ones(2,dtype=int)
        actual=fcfs_schedule(release,duration,gpu,np.arange(2),2)
        _=fcfs_schedule(release,duration*100,gpu,np.arange(2),2)
        np.testing.assert_equal(actual,fcfs_schedule(release,duration,gpu,np.arange(2),2))

    def test_f1_is_continuous_overlap_not_binary_detection(self):
        truth=np.ones((2,3));meter=np.zeros((2,3));estimate=truth*2
        m=credit_metrics(estimate,truth,meter)
        self.assertAlmostEqual(m["precision"],.5)
        self.assertAlmostEqual(m["recall"],1.)
        self.assertAlmostEqual(m["f1"],2/3)

    def test_double_zero_credit_is_undefined(self):
        zero=np.zeros((2,3));m=credit_metrics(zero,zero,zero)
        self.assertTrue(np.isnan(m["f1"]))
        self.assertEqual(m["zero_credit_pair"],1)

    def test_risk_fit_obeys_both_finite_scenario_budgets(self):
        truth=np.array([1.,1.,2.,3.])[:,None,None]
        event=np.zeros_like(truth)
        candidates=np.stack((truth*1.5,np.ones_like(truth),np.zeros_like(truth)),axis=-1)
        fit=fit_reference_weights(candidates,truth,event,total_budget=.02,tail_budget=.03,level=.75)
        self.assertLessEqual(fit["calibration_mean_false_mwh"],.020000001)
        self.assertLessEqual(fit["calibration_tail_false_mwh"],.030000001)


class StateConditioningTests(unittest.TestCase):
    def test_future_end_perturbation_preserves_gate_observation(self):
        ids=np.array([1,2]);start=np.array([0.,10000.]);duration=np.array([10000.,5000.])
        power=np.array([.0001,.0002]);energy=duration*power/3600
        a=observe_gate(ids,start,duration,energy,3600.)
        # Same realized prefix and current power, different unobserved future.
        new_duration=np.array([20000.,2000.]);new_start=np.array([0.,15000.])
        b=observe_gate(ids,new_start,new_duration,new_duration*power/3600,3600.)
        for name in ["job_ids","active","pending","elapsed_seconds","observed_power_mw"]:
            np.testing.assert_allclose(getattr(a,name),getattr(b,name))

    def test_empirical_survival_conditions_on_being_alive(self):
        curve=empirical_conditional_curve(np.array([900.,1800.,2700.]),np.ones(1),np.array([900.]),3)
        np.testing.assert_allclose(curve,[[1.,.5,0.]])

    def test_curve_shape_and_future_label_guard(self):
        n=30;duration=np.tile([300.,1800.,3600.],10)
        meta=pd.DataFrame({"id_job":np.arange(n),"id_user":np.ones(n),"time_submit":np.arange(n),
            "timelimit":np.full(n,60),"gres_req":["gpu:volta:1"]*n,"cpus_req":np.ones(n),"mem_req":np.ones(n),
            "partition":["a"]*n,"constraints":["v"]*n,"job_type":["b"]*n,"requested_gpus":np.ones(n)})
        lab=pd.DataFrame({"id_job":np.arange(n),"time_end":duration+100,
            "actual_runtime_seconds":duration,"actual_energy_mwh":duration*100/3.6e9})
        model=ConditionalWorkCurve(10000.).fit(meta,lab)
        power=model.pending_power_watts_per_gpu(meta.iloc[:2])
        survival=model.active_survival(meta.iloc[:2],np.array([300.,900.]),np.array([100.,100.]))
        self.assertTrue(np.all(np.diff(power,axis=1)<=1e-8))
        self.assertTrue(np.all((power>=0)&(power<=300)))
        self.assertTrue(np.all((survival>=0)&(survival<=1)))
        self.assertTrue(np.all(power[:,4:]==0))
        lab.loc[0,"time_end"]=20000
        with self.assertRaises(ValueError):ConditionalWorkCurve(10000.).fit(meta,lab)


if __name__=="__main__":
    unittest.main()
