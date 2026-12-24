"""Regression for P39 actual local DB paired fixture, not live quality."""
import runpy,unittest
B=runpy.run_path("tests/performance/bench_actual_radar_pair.py")
L=runpy.run_path("tests/performance/bench_radar_language.py")
class ActualPair(unittest.TestCase):
 def check(self,r,n):
  self.assertEqual(r["read_only_candidate"]["eligible_pointer_truth"],n)
  self.assertEqual(r["read_only_candidate"]["true"],n)
  self.assertEqual(r["read_only_candidate"]["missed"],[])
  self.assertEqual(r["read_only_candidate"]["non_news_admitted"],[])
  self.assertEqual(r["attention_mismatch"],[])
  self.assertEqual(r["candidate_grouping"],"not_attempted_no_merges")
  self.assertFalse(r["publication_ready"]);self.assertIsNone(r["proof_count"])
 def test_actual_legacy_and_candidate(self):
  r=B["run"]();self.check(r,14)
  self.assertEqual(r["legacy_lexical_no_embeddings"]["true"],7)
  self.assertEqual(set(r["legacy_lexical_no_embeddings"]["non_news_admitted"]),{"unversioned","truncated"})
  self.assertEqual(r["legacy_group_hypotheses"]["false_pairs"],1)
  self.assertEqual(r["exact_known_case_pointers"],1);self.assertEqual(r["sample_copy_count"],1)
 def test_second_diagnostic(self):self.check(B["run"](L["DIAGNOSTIC"]),18)
 def test_reserved_language_variations(self):self.check(B["run"](L["RESERVED"]),11)
if __name__=="__main__":unittest.main()
