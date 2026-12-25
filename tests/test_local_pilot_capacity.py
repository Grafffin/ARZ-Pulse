import unittest
from ops.local_pilot_capacity import capacity_envelope,LIMITS,examples
class CapacityPlan(unittest.TestCase):
 def test_five_and_ten_minute_windows_exhaust_even_empty_queue(self):
  e=examples();a,b,c=e["scenarios"]
  self.assertEqual([x["scheduled_cycle_upper_bound"] for x in (a,b,c)],[2016,1008,672])
  self.assertEqual(a["rows"]["cycles"]["status"],"hard_limit_exceeded");self.assertEqual(a["rows"]["reference_runs"]["status"],"hard_limit_exceeded")
  self.assertEqual(b["state"],"not_fit");self.assertEqual(c["state"],"unknown_inputs")
 def test_bounded_cohort_only_fits_assumptions(self):
  r=examples()["bounded_example"];self.assertEqual(r["state"],"within_assumed_bounds")
  self.assertEqual(r["rows"]["jobs"]["growth_upper_bound"],616)
  self.assertFalse(r["byte_limits_verified"]);self.assertFalse(r["live_counts_verified"]);self.assertFalse(r["production_deploy_authorized"])
 def test_existing_counts_change_result_and_unknown_never_zero(self):
  current=dict.fromkeys(LIMITS,0);current["cycles"]=300
  r=capacity_envelope(900,7,current,max_new_cases=28,max_new_generations=56,max_log_rows=7000)
  self.assertEqual(r["rows"]["cycles"]["status"],"headroom_exceeded");self.assertEqual(r["state"],"not_fit")
  a=examples()["actual_live_envelope"];self.assertEqual(a["state"],"unknown_inputs");self.assertIsNone(a["rows"]["cycles"]["projected_upper_bound"])
 def test_invalid_inputs(self):
  current=dict.fromkeys(LIMITS,0)
  for args in ((0,7,current),(900,0,current),(900,7,{})):
   with self.assertRaises(ValueError):capacity_envelope(*args)
  with self.assertRaises(ValueError):capacity_envelope(900,7,current,max_new_cases=20,max_new_generations=19)
if __name__=="__main__":unittest.main()
