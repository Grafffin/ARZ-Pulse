"""Actual local reference research history: leases, CAS, bounds, no live claims."""
import runpy,unittest,sqlite3,json,concurrent.futures,threading,os,base64,urllib.request,urllib.parse
from unittest.mock import patch
from cases.research.observed_queue import ObservedQueue,work_one
from cases.research.observed_basis import read_current_basis
from cases.brief.observed_public_references import read_case_public_references
from cases.research.reference_scan_result import make_reference_scan_result
from cases.research.reference_research_queue import ReferenceResearchQueue,work_reference_once,REFRESH,UNKNOWN_REFRESH
from cases.research.observed_pilot import pilot_cycle,discover_candidates,read_admission_basis
from editorial_ui.investigations import queue_action,action_html
S=runpy.run_path("tests/test_workspace_case_public_references.py")
C=runpy.run_path("tests/test_workspace_observed_pilot.py")
class ReferenceResearch(unittest.TestCase):
 def setUp(self):
  self.fixture=S["CaseReferences"]("test_exact_and_thread_only_and_no_stale_or_private");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now
  self.path=self.m.DATA/"workspace-observed-queue-fixture.db";self.q=ObservedQueue(self.path);self.key="forum:9000"
  self.b=self.read(self.key,self.now);self.q.sync(self.b,self.now,0)
 def tearDown(self):self.fixture.tearDown()
 def read(self,key,now):
  with self.fixture.snapshot() as c:return read_current_basis(self.m,c,key,now)
 def observation(self,key,now):
  with self.fixture.snapshot() as c:
   b=read_current_basis(self.m,c,key,now)
   return b,read_case_public_references(self.m,c,b["card"],b["dependencies"],now) if b else None
 def rows(self):
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   return [dict(x) for x in c.execute("SELECT * FROM observed_reference_runs ORDER BY id")]
 def work(self,rq,now=None,reader=None):
  clock=lambda:self.now if now is None else now
  return work_reference_once(rq,reader or self.observation,self.read,clock)
 def test_history_is_not_current_pointer_validation(self):
  pre=self.fixture.counts();before=self.q.rows(self.key)
  rq=ReferenceResearchQueue(self.q,initialize=False)
  self.assertEqual(rq.case_history(self.b,self.now)["state"],"not_initialized")
  with sqlite3.connect(self.path) as c:self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='observed_reference_runs'").fetchone())
  rq=ReferenceResearchQueue(self.q)
  self.assertEqual(self.work(rq)["state"],"observed")
  first=rq.case_history(self.b,self.now)
  self.assertEqual(first["state"],"historical_observation");self.assertEqual(first["latest_observation"]["matching_messages"],5)
  self.assertFalse(first["current_reference_state_verified"]);self.assertNotIn("https://",repr(first));self.assertNotIn("lease",repr(first))
  self.assertEqual(self.work(rq)["state"],"idle");self.assertEqual(len(self.rows()),1)
  # Current citing post disappears without changing the primary case projection.
  with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=3,deleted=1 WHERE chat=? AND id=12",(-1001234567892,))
  new=self.read(self.key,self.now);self.assertEqual(new["fingerprint"],self.b["fingerprint"])
  self.assertEqual(rq.case_history(new,self.now)["latest_observation"]["matching_messages"],5)
  self.assertEqual(self.observation(self.key,self.now)[1]["matching_messages"],4)
  self.assertEqual(self.work(rq,self.now+REFRESH-1)["state"],"idle")
  self.assertEqual(self.work(ReferenceResearchQueue(self.q),self.now+REFRESH)["state"],"observed")
  current=self.read(self.key,self.now+REFRESH)
  h=rq.case_history(current,self.now+REFRESH);self.assertEqual(h["recorded_runs"],2);self.assertEqual(h["latest_observation"]["matching_messages"],self.observation(self.key,self.now+REFRESH)[1]["matching_messages"])
  self.assertNotIn("https://t.me/fixture_public_b/12",{p["url"] for p in json.loads(self.rows()[-1]["result"])["pointers"]})
  self.assertEqual(json.loads(self.rows()[0]["result"])["matching_messages"],5)
  self.assertEqual(self.q.rows(self.key),before);self.assertEqual(self.fixture.counts(),pre)
 def test_restart_expiry_and_concurrent_claims(self):
  rq=ReferenceResearchQueue(self.q);other=ReferenceResearchQueue(ObservedQueue(self.path,initialize=False))
  barrier=threading.Barrier(2)
  def claim(worker):
   barrier.wait();return worker.lease_next(self.now,seconds=1)
  with concurrent.futures.ThreadPoolExecutor(2) as pool:a,b=list(pool.map(claim,[rq,other]))
  self.assertEqual({a["state"],b["state"]},{"leased","idle"});old=(a if a["state"]=="leased" else b)["run"]
  basis,obs=self.observation(self.key,self.now);summary=make_reference_scan_result(obs,basis,self.now)
  self.assertEqual(other.lease_next(self.now+1)["state"],"idle");self.assertEqual(self.rows()[0]["state"],"expired")
  self.assertEqual(rq.finish(old,basis,summary,self.now+1)["state"],"lease_lost")
  self.assertEqual(self.work(ReferenceResearchQueue(self.q),self.now+60)["state"],"idle")
  self.assertEqual(self.work(ReferenceResearchQueue(self.q),self.now+61)["state"],"observed")
  self.assertEqual([x["state"] for x in self.rows()],["expired","observed"]);self.assertIsNone(self.rows()[0]["result"])
 def test_two_workers_distinct_cases_and_bounded_retry(self):
  second=self.read("forum:9001",self.now);self.q.sync(second,self.now,0)
  first=ReferenceResearchQueue(self.q);other=ReferenceResearchQueue(ObservedQueue(self.path,initialize=False));barrier=threading.Barrier(2)
  def reader(key,now):
   barrier.wait(timeout=5);return self.observation(key,now)
  with concurrent.futures.ThreadPoolExecutor(2) as pool:
   results=list(pool.map(lambda worker:self.work(worker,reader=reader),[first,other]))
  self.assertEqual([x["state"] for x in results],["observed","observed"]);self.assertEqual({x["case_key"] for x in self.rows()},{self.key,"forum:9001"})
  self.q.unavailable("forum:9001",self.now,1)
  def broken(key,now):raise sqlite3.OperationalError("PRIVATE_ERROR")
  start=self.now+REFRESH
  for delay,next_delay in ((0,60),(60,300),(360,1800)):
   self.assertEqual(self.work(first,start+delay,reader=broken)["state"],"failed")
   row=self.rows()[-1];self.assertEqual(row["due"],start+delay+next_delay);self.assertIsNone(row["result"]);self.assertNotIn("PRIVATE_ERROR",repr(row))
   self.assertEqual(self.work(first,start+delay+next_delay-1,reader=broken)["state"],"idle")
  self.assertEqual(self.rows()[-1]["failure_streak"],3)
  self.assertEqual(self.work(first,start+2160)["state"],"observed");self.assertEqual(self.rows()[-1]["failure_streak"],0)
 def test_stale_case_generation_never_gets_result(self):
  rq=ReferenceResearchQueue(self.q);job=rq.lease_next(self.now)["run"];basis,obs=self.observation(self.key,self.now);result=make_reference_scan_result(obs,basis,self.now)
  self.assertTrue(self.q.unavailable(self.key,self.now,1));self.assertEqual(self.q.sync(basis,self.now,2)["generation"],3)
  self.assertEqual(rq.finish(job,basis,result,self.now)["state"],"superseded");self.assertIsNone(self.rows()[0]["result"])
  self.assertEqual(rq.case_history(basis,self.now)["state"],"not_scanned")
  self.assertEqual(self.work(rq)["state"],"observed");self.assertEqual(self.rows()[-1]["generation"],3)
  self.assertEqual(rq.case_history(basis,self.now)["matching_generation_runs"],1)
 def test_change_during_read_rechecked_before_store(self):
  rq=ReferenceResearchQueue(self.q)
  def reader(key,now):
   basis,obs=self.observation(key,now)
   with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
   return basis,obs
  self.assertEqual(self.work(rq,reader=reader)["state"],"superseded")
  self.assertIsNone(self.rows()[0]["result"]);self.assertEqual(rq.diagnostics(self.now)["active_generation_with_recorded_scan"],0)
 def test_failure_fairness_and_unknown_not_zero(self):
  other=self.read("forum:9001",self.now);self.q.sync(other,self.now,0)
  rq=ReferenceResearchQueue(self.q)
  def malformed(key,now):
   basis,obs=self.observation(key,now);obs["publication_ready"]=True;return basis,obs
  self.assertEqual(self.work(rq,reader=malformed)["state"],"failed");self.assertEqual(self.rows()[0]["case_key"],self.key)
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  self.assertEqual(self.work(rq)["state"],"coverage_unknown");self.assertEqual(self.rows()[-1]["case_key"],"forum:9001")
  self.assertIsNone(rq.case_history(other,self.now)["latest_observation"]["matching_messages"])
  self.assertEqual(self.work(rq,self.now+60)["state"],"coverage_unknown");self.assertEqual(self.rows()[-1]["case_key"],self.key)
  self.assertEqual(self.rows()[-1]["due"],self.now+60+UNKNOWN_REFRESH)
 def test_storage_cap_does_not_block_main_work_and_corrupt_history_hidden(self):
  rq=ReferenceResearchQueue(self.q);self.assertEqual(self.work(rq)["state"],"observed")
  with patch("cases.research.reference_research_queue.MAX_RUNS",1):
   self.assertEqual(self.work(rq,self.now+REFRESH)["state"],"capacity_blocked")
   self.assertEqual(rq.diagnostics(self.now)["state"],"capacity_blocked")
   self.assertEqual(work_one(self.q,self.read,lambda:self.now)["state"],"done")
  with sqlite3.connect(self.path) as c:c.execute("UPDATE observed_reference_runs SET result='{}'")
  h=rq.case_history(self.b,self.now);self.assertEqual(h["state"],"recorded_no_valid_observation");self.assertIsNone(h["latest_observation"])
 def test_retention_pressure_and_projection_only_after_full_recent_day(self):
  rq=ReferenceResearchQueue(self.q);a=rq.lease_next(self.now)["run"];rq.fail(a,self.now)
  d=rq.diagnostics(self.now)["retention"]
  self.assertEqual(d["attempts_last_24h"],1);self.assertIsNone(d["estimated_hours_until_full"])
  end=self.now+86400;b=rq.lease_next(end)["run"];rq.fail(b,end)
  before=self.rows()
  with patch("cases.research.reference_research_queue.MAX_RUNS",10):
   d=rq.diagnostics(end)["retention"]
   self.assertEqual(d["remaining_runs"],8);self.assertEqual(d["attempts_last_24h"],1)
   self.assertEqual(d["estimated_hours_until_full"],192.0)
   self.assertEqual(d["archive_candidate_lower_bound"],1)
   self.assertEqual(d["archive_candidate_state"],"candidate_sample")
   self.assertFalse(d["archive_automatic"]);self.assertEqual(d["database_rows_deleted"],0)
   self.assertIsNone(rq.diagnostics(end+3601)["retention"]["estimated_hours_until_full"])
  self.assertEqual(self.rows(),before)
  with sqlite3.connect(self.path) as c:c.execute("UPDATE observed_reference_runs SET started=? WHERE id=?",(end+1,b["id"]))
  d=rq.diagnostics(end)["retention"]
  self.assertEqual(d["invalid_attempt_timestamps"],1);self.assertIsNone(d["attempts_last_24h"]);self.assertIsNone(d["estimated_hours_until_full"])
 def test_retention_corrupt_archive_candidates_unknown_not_zero(self):
  rq=ReferenceResearchQueue(self.q);self.assertEqual(self.work(rq)["state"],"observed")
  self.q.unavailable(self.key,self.now,1);self.q.sync(self.b,self.now,2)
  with sqlite3.connect(self.path) as c:c.execute("UPDATE observed_reference_runs SET result='{}'")
  d=rq.diagnostics(self.now+86400)["retention"]
  self.assertEqual(d["archive_candidate_state"],"unavailable_or_invalid");self.assertIsNone(d["archive_candidate_lower_bound"])
 def test_cycle_history_validator_rejects_malformed_optional_state(self):
  valid=dict(schema="local_investigation_cycle.v1",discovered=1,examined=1,admitted=1,admission_states={"queued":1},worker_states={"done":1},refresh_states={},reference_scan_state="observed",external_calls=0,publication_ready=False)
  self.q.record_cycle(valid,self.now);self.assertEqual(self.q.last_cycle()["summary"],valid)
  bad=dict(valid,reference_scan_state="PRIVATE")
  with self.assertRaises(ValueError):self.q.record_cycle(bad,self.now)
  with sqlite3.connect(self.path) as c:c.execute("UPDATE observed_cycles SET summary=?",(json.dumps(bad),))
  self.assertIsNone(self.q.last_cycle());self.assertIsNone(self.q.analytics_snapshot([],20)["last_cycle"])
 def test_http_actual_pilot_and_separate_historical_status(self):
  # Remove nothing; use one already registered local case and run actual local pilot.
  m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path):
   with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    data=get("/editorial-workspace-v1?section=investigations&format=json")
    inv=json.loads(data)["investigations"];self.assertEqual(inv["reference_research"]["state"],"not_initialized")
    post=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=post,headers={"Authorization":auth}),timeout=10) as r:self.assertEqual(r.status,200)
    rows=self.rows();self.assertEqual(len(rows),1);self.assertEqual(rows[0]["state"],"observed")
    case=rows[0];params=urllib.parse.urlencode(dict(id=case["case_key"],revision=case["revision"],entry="radar"))
    d=json.loads(get("/editorial-workspace-v1?"+params+"&format=json"));h=d["case_reference_history"]
    self.assertTrue(h["latest_observation"]["historical_observation"]);self.assertFalse(h["current_reference_state_verified"]);self.assertNotIn("https://",repr(h))
    self.assertIn("Автоматическое локальное исследование ссылок",get("/editorial-workspace-v1?"+params))
    inv=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
    self.assertEqual(inv["last_cycle"]["summary"]["reference_scan_state"],"observed");self.assertEqual(inv["reference_research"]["recorded_runs"],1);self.assertEqual(inv["reference_research"]["retention"]["attempts_last_24h"],1);self.assertIsNone(inv["reference_research"]["retention"]["estimated_hours_until_full"]);self.assertIn("Контроль локального журнала",get("/editorial-workspace-v1?section=investigations"));self.assertNotIn("https://",repr(inv["reference_research"]["retention"]))
    a=json.loads(get("/editorial-workspace-v1?section=analytics&format=json"))["observed_analytics"]["investigations"]
    self.assertEqual(a["reference_research"]["recorded_runs"],1);self.assertEqual(a["reference_research"]["retention"]["archive_candidate_lower_bound"],0);self.assertIn("Автоматическое архивирование и удаление выключены",get("/editorial-workspace-v1?section=analytics"));self.assertEqual(a["last_recorded_cycle"]["reference_scan_state"],"observed")
  finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
