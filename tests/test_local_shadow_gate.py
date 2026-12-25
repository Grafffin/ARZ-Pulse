import unittest
from ops.local_shadow_gate import evaluate,SCHEMA,ZERO_FIELDS,GIB
N=1798163000
def pair():
 return dict(schema=SCHEMA,mode="synthetic_fixture",observed_at=N-10,window_start=N-3600,window_end=N-20,
   source_policy_sha256="a"*64,baseline_input_sha256="b"*64,candidate_input_sha256="b"*64,baseline_code_sha256="c"*64,candidate_code_sha256="d"*64,
   source_count=2,eligible_case_count=12,baseline_seen=12,candidate_seen=12,independently_reviewed=12,typed_research_count=3,blocked_or_unknown_count=9,
   baseline_legacy_p95_ms=100,candidate_legacy_p95_ms=130,legacy_probe_count=20,baseline_oldest_queue_seconds=60,candidate_oldest_queue_seconds=75,
   memory_peak_bytes=600*1024*1024,memory_max_bytes=2*GIB,data_bytes=GIB,free_bytes=16*GIB,reserved_growth_bytes=GIB,**dict.fromkeys(ZERO_FIELDS,0))
def run(p):return evaluate(N,pair=p,expected_source_policy_sha256="a"*64,expected_baseline_code_sha256="c"*64,expected_candidate_code_sha256="d"*64)
class ShadowGate(unittest.TestCase):
 def test_no_live_pair_is_unknown(self):
  r=evaluate(N);self.assertEqual(r["state"],"incomplete");self.assertFalse(r["shadow_activation_authorized"])
 def test_technical_pass_not_permission_or_accuracy(self):
  r=run(pair());self.assertEqual(r["state"],"technical_sample_checks_satisfied");self.assertFalse(r["independent_live_quality_established"]);self.assertFalse(r["seven_day_acceptance_complete"]);self.assertFalse(r["publication_ready"])
 def test_each_critical_nonzero_stops_only_new_shadow(self):
  for f in ZERO_FIELDS:
   p=pair();p[f]=1;r=run(p);self.assertEqual(r["state"],"stop_new_shadow",f);self.assertTrue(r["leave_legacy_collector_untouched"])
 def test_unknown_not_zero_and_partial_review(self):
  for f in ("false_character_links","new_external_reads","candidate_seen","independently_reviewed","memory_peak_bytes","reserved_growth_bytes"):
   p=pair();p[f]=None;self.assertEqual(run(p)["state"],"incomplete",f)
  p=pair();p["independently_reviewed"]=11;self.assertEqual(run(p)["gates"]["review_coverage"]["state"],"unknown")
 def test_scope_and_same_input(self):
  p=pair();p["candidate_input_sha256"]="e"*64;self.assertEqual(run(p)["gates"]["same_input"]["state"],"blocked")
  p=pair();p["candidate_code_sha256"]="e"*64;self.assertEqual(run(p)["gates"]["exact_identity"]["state"],"blocked")
  p=pair();p["source_count"]=9;self.assertEqual(run(p)["gates"]["bounded_cohort"]["state"],"blocked")
 def test_legacy_and_resources(self):
  for f,v,k in (("candidate_legacy_p95_ms",151,"legacy_latency"),("candidate_oldest_queue_seconds",361,"legacy_queue"),("memory_peak_bytes",2*GIB,"memory"),("free_bytes",7*GIB,"storage")):
   p=pair();p[f]=v;self.assertEqual(run(p)["gates"][k]["state"],"blocked",f)
 def test_invalid_inputs(self):
  for f,v in (("eligible_case_count",False),("candidate_seen",13),("typed_research_count",12)):
   p=pair();p[f]=v
   with self.assertRaises(ValueError):run(p)
  p=pair();p["api_key"]="forbidden"
  with self.assertRaises(ValueError):run(p)
if __name__=="__main__":unittest.main()
