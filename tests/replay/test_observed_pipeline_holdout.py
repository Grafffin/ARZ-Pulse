"""Regression of fixed actual-ingest diagnostic and separately held cohort."""
import runpy,unittest
E=runpy.run_path("tests/performance/evaluate_observed_pipeline.py")
class ObservedPipelineHoldout(unittest.TestCase):
 def test_locked_inputs_and_labels(self):
  self.assertEqual(E["sha"](E["INPUT"]),"7f1ccc807f7204862af1a2a9946e0bbe4750cf026c26fbafb0773776cb20e532")
  self.assertEqual(E["sha"](E["LABELS"]),"110850abb130e704efa1a913540b1557874f7292e53af2d8652e38ef876a67da")
 def test_diagnostic_a_regression(self):
  r=E["evaluate"]("diagnostic_a")
  self.assertEqual((r["pilot_admission"]["expected"],r["pilot_admission"]["found"]),(8,8))
  self.assertEqual(r["pilot_admission"]["extra"],[]);self.assertEqual(r["attributed_summary"]["extra"],[])
  by={x["id"]:x for x in r["results"]}
  self.assertTrue(by["a07"]["conflict"]);self.assertFalse(by["a07"]["has_attributed_summary"])
  self.assertEqual(by["a08"]["priority"],"auction_result_review")
  self.assertEqual(by["a13"]["priority"],"announcement_review")
  self.assertTrue(r["correction_admission"]);self.assertFalse(r["live_accuracy_known"])
 def test_disjoint_b_no_false_ready_or_merge(self):
  r=E["evaluate"]("holdout_b")
  self.assertEqual((r["pilot_admission"]["expected"],r["pilot_admission"]["found"]),(6,6))
  self.assertEqual(r["pilot_admission"]["extra"],[]);self.assertEqual(r["attributed_summary"]["extra"],[])
  self.assertEqual(r["new_qualification"]["extra"],[])
  self.assertTrue(r["correction_admission"]);self.assertFalse(r["publication_ready"])
  by={x["id"]:x for x in r["results"]}
  self.assertEqual(by["b05"]["priority"],"auction_result_review")
  self.assertEqual(by["b09"]["priority"],"announcement_review")
  for key in ("b04","b07","b10","b12"):
   self.assertFalse(by[key]["queued"]);self.assertFalse(by[key]["has_attributed_summary"])
if __name__=="__main__":unittest.main()
