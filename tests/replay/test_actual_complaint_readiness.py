"""Actual local ingest/SQLite; no network or production changes."""
import runpy,tempfile,unittest
from radar_v1.rules.observed_readiness import read_complaint_readiness
f=runpy.run_path("tests/performance/bench_history.py")
N=f["NOW"];EID="forum:9000"
def state(view,code):return next(r for r in view["rules"] if r["rule"]==code)
class ActualReadiness(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=f["fixture_app"](self.tmp.name);f["setup"](self.m,1,10)
 def tearDown(self):self.m.c.close();self.tmp.cleanup()
 def read(self):
  with self.m.db() as c:
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(EID,)).fetchone()[0]
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_complaint_readiness(self.m,c,EID,rev,N)
 def test_actual_original_and_response(self):
  v=self.read();self.assertEqual(state(v,"A01")["state"],"observed_partial");self.assertFalse(v["authority_verified"])
  self.assertEqual(state(v,"A12")["state"],"blocked");self.assertEqual(state(v,"A02")["state"],"observed_partial")
  self.assertEqual(v["thread_state"],"closed");self.assertFalse(v["publication_ready"])
 def test_actual_closed_without_selected_reply(self):
  with self.m.db() as c:
   c.execute("UPDATE forum_details SET post_id='999999' WHERE thread_id='9000'")
   self.m.editorial_mark_post(c,"forum_thread","9000",N)
  self.m.editorial_reconcile(N)
  v=self.read();a12=state(v,"A12")
  self.assertEqual(a12["state"],"needs_exact_post_check");self.assertEqual(a12["target_post"],"https://forum.arizona-rp.com/threads/9000/post-999999")
  self.assertIn("availability_of_post_unknown",a12["missing"])
 def test_actual_conflict_and_no_verdict(self):
  with self.m.db() as c:
   data=dict(text_content="Жалоба отклонена.",html_content="<p>Жалоба принята.</p>",create_date=N-991)
   token=self.m.knowledge_forum_ingest(c,"forum_thread","9000","910009",1,"reply_statement",data,N)
   self.m.forum_case_reply_store(c,token,data,"same","conflicting_labels",N)
   self.m.editorial_mark_post(c,"forum_thread","9000",N)
  self.m.editorial_reconcile(N)
  v=self.read();self.assertEqual(state(v,"A09")["state"],"conflict_review");self.assertFalse(v["sanction_verified"])
 def test_disabled_and_stale(self):
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  self.assertIsNone(self.read())
if __name__=="__main__":unittest.main()
