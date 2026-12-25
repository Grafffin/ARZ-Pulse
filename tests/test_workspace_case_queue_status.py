"""Case card and global queue agree on current validated work, never stale done."""
import runpy,unittest,sqlite3,json,threading,os,base64,urllib.request,urllib.parse
from unittest.mock import patch
from cases.research.observed_queue import ObservedQueue,work_one
from cases.research.observed_queue_status import current_status
from editorial_ui.investigations import queue_action,read_view,action_html,html
F=runpy.run_path("tests/test_workspace_observed_queue.py")
class QueueStatus(unittest.TestCase):
 def setUp(self):
  self.fixture=F["ObservedWork"]("test_current_plan_real_lease_two_workers");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now;self.path=self.fixture.path;self.key=self.fixture.key
 def tearDown(self):self.fixture.tearDown()
 def basis(self,now=None):return self.fixture.read(now=self.now if now is None else now)
 def view(self,b):return dict(card=b["card"],dependencies=b["dependencies"],readiness=b["readiness"],observed_context=b["context"],research_plan=b["plan"])
 def global_view(self,now=None):
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_view(self.m,c,self.path,self.now if now is None else now,True)
 def test_case_status_and_corrupt_completion_hidden_in_both_views(self):
  b=self.basis();v=self.view(b)
  r=queue_action(self.path,v,"fixture",self.now);self.assertEqual(r["status"]["state"],"not_queued");self.assertFalse(self.path.exists())
  q=ObservedQueue(self.path);q.sync(b,self.now,0)
  r=queue_action(self.path,v,"fixture",self.now)["status"];self.assertEqual(r["local_expected"],2);self.assertEqual(r["local_completed"],0)
  self.assertEqual(work_one(q,self.fixture.read,lambda:self.now)["state"],"done")
  r=queue_action(self.path,v,"fixture",self.now)["status"];self.assertEqual(r["local_completed"],1)
  row=next(x for x in q.rows(self.key) if x["state"]=="done")
  self.assertEqual(self.global_view()["cases"][0]["jobs"],r["jobs"])
  # JSON numeric booleans/floats are not valid typed integer evidence.
  raw=json.loads(row["result"]);raw["typed_fact_count"]=float(raw["typed_fact_count"])
  with sqlite3.connect(q.path) as c:c.execute("UPDATE observed_jobs SET result=? WHERE id=?",(json.dumps(raw),row["id"]))
  before=q.rows(self.key)
  r=queue_action(self.path,v,"fixture",self.now);self.assertEqual(r["status"]["local_completed"],0);self.assertEqual(r["status"]["invalid_records"],1)
  self.assertIn("Результат не прошёл сверку",action_html(r));g=self.global_view()
  self.assertIn("invalid_result",{x["state"] for x in g["cases"][0]["jobs"]});self.assertIn("Результат не прошёл сверку",html(g))
  self.assertEqual(before,q.rows(self.key));self.assertNotIn("lease",json.dumps(r["status"],ensure_ascii=False))
 def test_changed_basis_and_future_rows_never_count_done(self):
  q=ObservedQueue(self.path);old=self.basis();q.sync(old,self.now,0);work_one(q,self.fixture.read,lambda:self.now)
  self.fixture.disable("official.patchnotes")
  new=self.basis();r=queue_action(self.path,self.view(new),"fixture",self.now)
  self.assertEqual(r["status"]["state"],"basis_changed");self.assertIsNone(r["status"]["local_completed"]);self.assertFalse(r["already_current"])
  g=self.global_view()["cases"][0];self.assertEqual(g["source_check"],"basis_changed");self.assertTrue(all(x["state"]=="superseded" for x in g["jobs"]))
  self.assertEqual(q.sync(new,self.now,1)["generation"],2)
  with sqlite3.connect(q.path) as c:c.execute("UPDATE observed_cases SET observed_at=? WHERE case_key=?",(self.now+1,self.key))
  r=queue_action(self.path,self.view(new),"fixture",self.now)
  self.assertTrue(r["unavailable"]);self.assertEqual(r["status"]["state"],"local_check_unavailable")
 def test_expired_or_missing_records_have_explicit_state(self):
  q=ObservedQueue(self.path);b=self.basis();q.sync(b,self.now,0)
  lease=q.lease(self.now,seconds=1);self.assertTrue(lease)
  s=current_status(q.case_snapshot(self.key),self.basis(self.now+1),self.now+1)
  self.assertIn("expired_lease",{x["state"] for x in s["jobs"]})
  self.assertEqual(s["local_completed"],0)
  with sqlite3.connect(q.path) as c:c.execute("DELETE FROM observed_jobs WHERE id=?",(lease["id"],))
  s=current_status(q.case_snapshot(self.key),self.basis(self.now+1),self.now+1)
  self.assertIn("invalid_record",{x["state"] for x in s["jobs"]});self.assertEqual(s["invalid_records"],1)
 def test_http_json_case_status_and_no_secret_fields(self):
  m=self.m;b=self.basis();q=ObservedQueue(self.path);q.sync(b,self.now,0);work_one(q,self.fixture.read,lambda:self.now)
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  link="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=self.key,revision=b["revision"],entry="radar"))
  def get(path):
   with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    result=json.loads(get(link+"&format=json"));status=result["case_investigation"];self.assertEqual(status["local_completed"],1);self.assertEqual(status["generation"],1);self.assertFalse(status["confirmed_event"])
    self.assertNotIn("csrf",json.dumps(status));self.assertNotIn("projection_token",json.dumps(status));self.assertIn("Локально выполнено 1 из 2",get(link))
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":""}):
    self.assertIsNone(json.loads(get(link+"&format=json"))["case_investigation"])
  finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main()
