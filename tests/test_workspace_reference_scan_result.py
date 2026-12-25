"""Actual local citation scan -> bounded historical research observation."""
import copy,runpy,unittest
from cases.brief.observed_public_references import read_case_public_references
from cases.research.observed_basis import read_current_basis
from cases.brief.dependencies import digest
from cases.research.reference_scan_result import make_reference_scan_result,same_case_projection
S=runpy.run_path("tests/test_workspace_case_public_references.py")
class ReferenceScanResult(unittest.TestCase):
 def setUp(self):
  self.fixture=S["CaseReferences"]("test_exact_and_thread_only_and_no_stale_or_private");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now
 def tearDown(self):self.fixture.tearDown()
 def snapshot(self):
  with self.fixture.snapshot() as c:
   b=read_current_basis(self.m,c,"forum:9000",self.now)
   r=read_case_public_references(self.m,c,b["card"],b["dependencies"],self.now)
   return b,r
 def test_bound_historical_scan_never_claims_current_reference_or_fact(self):
  b,r=self.snapshot();s=make_reference_scan_result(r,b,self.now)
  self.assertEqual(s["matching_messages"],5);self.assertEqual(s["exact_source_messages"],3);self.assertEqual(len(s["pointers"]),5)
  self.assertTrue(s["historical_observation"]);self.assertFalse(s["current_reference_state_verified"]);self.assertFalse(s["independent_confirmation"])
  self.assertTrue(same_case_projection(s,b));self.assertNotIn("PRIVATE",repr(s));self.assertNotIn("body",repr(s));self.assertFalse(s["publication_ready"])
  with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=12",(-1001234567892,))
  new,r2=self.snapshot()
  self.assertEqual(r2["matching_messages"],4);self.assertTrue(same_case_projection(s,new));self.assertFalse(s["current_reference_state_verified"])
 def test_bad_counts_links_and_assertions_rejected(self):
  b,r=self.snapshot()
  changes=[("projection_token","0"*64),("case_key","forum:9001"),("external_calls",1),("publication_ready",True),("matching_messages",0),("channels_with_pointers",999),("scan_budget",4001),("as_of",self.now+1),("body","PRIVATE")]
  for k,v in changes:
   bad=copy.deepcopy(r);bad[k]=v
   with self.subTest(k=k),self.assertRaises(ValueError):make_reference_scan_result(bad,b,self.now)
  for k,v in (("target_urls",["https://forum.arizona-rp.com/threads/9001/post-910009"]),("url","https://t.me.evil.invalid/a/1"),("independent_confirmation",True),("source_date",self.now+1),("revision",True)):
   bad=copy.deepcopy(r);bad["rows"][0][k]=v
   with self.subTest(k=k),self.assertRaises(ValueError):make_reference_scan_result(bad,b,self.now)
 def test_stored_summary_rejects_bad_target_even_if_digest_recomputed(self):
  b,r=self.snapshot();s=make_reference_scan_result(r,b,self.now)
  self.assertTrue(same_case_projection(s,b))
  bad=copy.deepcopy(s);bad["pointers"][0]["target_urls"]=["https://forum.arizona-rp.com/threads/9001/post-910009"];bad["digest"]=digest({k:v for k,v in bad.items() if k!="digest"})
  self.assertFalse(same_case_projection(bad,b))
  bad=copy.deepcopy(s);bad["secret"]="body";bad["digest"]=digest({k:v for k,v in bad.items() if k!="digest"})
  self.assertFalse(same_case_projection(bad,b))
 def test_unknown_sources_are_not_zero_or_successful_confirmation(self):
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  b,r=self.snapshot();s=make_reference_scan_result(r,b,self.now)
  self.assertEqual(s["state"],"no_current_public_sources");self.assertIsNone(s["matching_messages"]);self.assertFalse(s["current_reference_state_verified"])
  bad=copy.deepcopy(r);bad["matching_messages"]=0
  with self.assertRaises(ValueError):make_reference_scan_result(bad,b,self.now)
if __name__=="__main__":unittest.main()
