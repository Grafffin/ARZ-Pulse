"""P56 local analytics over current actual-ingest fixture snapshots."""
import base64,json,os,runpy,sqlite3,tempfile,threading,unittest,urllib.request,urllib.error
from unittest.mock import patch
from quality.observed_analytics import read_observed_analytics
from cases.research.observed_queue import ObservedQueue
from cases.research.observed_pilot import pilot_cycle
P=runpy.run_path("tests/test_workspace_observed_pilot.py")
F=runpy.run_path("tests/performance/bench_history.py")
class Analytics(unittest.TestCase):
 def setUp(self):
  self.fixture=P["Pilot"]("test_integrated_discovery_admission_two_cycles");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now;self.path=self.fixture.path
 def tearDown(self):self.fixture.tearDown()
 def snapshot(self,enabled=True,now=None):
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_observed_analytics(self.m,c,self.now if now is None else now,self.path,enabled)
 def cycle(self,q,worker_limit=2):
  return pilot_cycle(q,self.fixture.discover,self.fixture.read,lambda:self.now,worker_limit=worker_limit,read_admission=self.fixture.admission)
 def test_distinct_cohorts_and_stale_results(self):
  before=self.fixture.counts()
  d=self.snapshot(False);self.assertEqual(d["investigations"]["state"],"disabled")
  self.assertIsNone(d["investigations"]["current_local_completion_ratio"])
  self.assertEqual(self.snapshot()["investigations"]["state"],"not_initialized");self.assertFalse(self.path.exists())
  r=d["radar"];s=d["ranking"]
  self.assertEqual(r["unit"],"messages");self.assertEqual(s["unit"],"case_versions")
  self.assertEqual(r["inspected_messages"],4);self.assertEqual(r["displayed_exact_reference_messages"],1)
  self.assertEqual(r["displayed_distinct_current_case_versions"],1);self.assertEqual(r["missing_exact_targets"],1)
  self.assertIsNone(r["confirmed_events"]);self.assertIsNone(s["true_precision"]);self.assertIsNone(d["cost"]["live_24h_usd"])
  self.assertEqual(s["candidate_pool"],28);self.assertEqual(s["qualified"],28);self.assertEqual(s["top_count"],10)
  q=ObservedQueue(self.path);self.cycle(q)
  report=self.snapshot();i=report["investigations"]
  self.assertEqual(i["recorded_case_count"],6);self.assertEqual(i["current_case_sample"]["states"],{"current":6})
  self.assertEqual(i["current_completed_local_jobs"],2);self.assertEqual(i["current_executable_jobs"],6)
  self.assertAlmostEqual(i["current_local_completion_ratio"],2/6)
  self.assertEqual(i["current_local_elapsed_seconds"]["completed_with_timestamps"],2)
  self.assertEqual(i["current_local_elapsed_seconds"]["median"],0) # fixture clock
  self.assertEqual(i["last_recorded_cycle"]["admissions"],6);self.assertTrue(i["last_recorded_cycle"]["historical_fixture_cycle"])
  qold={x["case_key"]:q.rows(x["case_key"]) for x in q.cases()}
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  newer=self.snapshot()["investigations"]
  self.assertGreater(newer["current_case_sample"]["states"].get("source_unavailable",0),0)
  self.assertLess(newer["current_completed_local_jobs"],i["current_completed_local_jobs"])
  self.assertEqual(newer["recorded_job_states"],i["recorded_job_states"])
  self.assertTrue(all(q.rows(k)==v for k,v in qold.items())) # GET doesn't change queue
  self.assertEqual(before,self.fixture.counts()) # source config excepted; record counts invariant
 def test_storage_capacity_distinct_from_source_coverage(self):
  q=ObservedQueue(self.path);self.cycle(q)
  with patch("cases.research.observed_queue.MAX_CASES",6):
   d=self.snapshot();i=d["investigations"]
   self.assertEqual(i["storage_capacity"]["cases"],{"count":6,"limit":6,"full":True})
   self.assertEqual(i["state"],"available")
   self.assertEqual(i["current_completed_local_jobs"],2)
   from editorial_ui.observed_analytics import html
   h=html(d);self.assertIn("Дела: 6 / 6 · предел достигнут",h)
   self.assertIn("не лимит диска VPS",h)
 def test_empty_denominators(self):
  with tempfile.TemporaryDirectory() as root:
   m=F["fixture_app"](root);now=F["NOW"];p=m.DATA/"workspace-observed-queue-fixture.db";ObservedQueue(p)
   try:
    with m.workspace_read_db() as c:
     m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     report=read_observed_analytics(m,c,now,p,True)
    self.assertIsNone(report["radar"]["admitted_ratio"]);self.assertIsNone(report["ranking"]["qualified_ratio"])
    self.assertIsNone(report["ranking"]["typed_support_ratio_among_qualified"])
    i=report["investigations"];self.assertEqual(i["recorded_case_count"],0);self.assertIsNone(i["selected_case_queue_match"]["current_match_ratio"])
    self.assertIsNone(i["current_local_completion_ratio"]);self.assertIsNone(i["current_local_elapsed_seconds"]["median"])
   finally:m.c.close()
 def test_corrupt_done_expired_lease_and_bounded_selection_match(self):
  q=ObservedQueue(self.path)
  for _ in range(5):self.cycle(q,worker_limit=1)
  i=self.snapshot()["investigations"]
  self.assertEqual(i["recorded_case_count"],28);self.assertEqual(i["current_case_sample"]["sampled"],20)
  self.assertTrue(i["current_case_sample"]["limited"])
  self.assertEqual(i["selected_case_queue_match"]["states"],{"current_exact_match":10})
  # Corrupt one *sampled* current done result; it may not inflate completion.
  stored=q.analytics_snapshot([],20);done=[j for k in stored["sample_keys"] for j in stored["jobs"][k] if j["state"]=="done"]
  self.assertTrue(done)
  with sqlite3.connect(q.path) as c:c.execute("UPDATE observed_jobs SET result=? WHERE id=?",('{"status":"fake","publication_ready":false}',done[0]["id"]))
  after=self.snapshot()["investigations"]
  self.assertEqual(after["current_job_states"].get("invalid_result"),1);self.assertEqual(after["current_completed_local_jobs"],i["current_completed_local_jobs"]-1)
  lease=q.lease(self.now,seconds=1);self.assertTrue(lease)
  # Long-lived sample may exclude a lease; explicit touch brings its case
  # into the sample without changing generation or the lease.
  basis=self.fixture.read(lease["case_key"],self.now);self.assertEqual(q.sync(basis,self.now,lease["generation"])["state"],"duplicate")
  after=self.snapshot(now=self.now+2)["investigations"]
  self.assertEqual(after["current_job_states"].get("expired_lease"),1)
 def test_later_queue_snapshot_not_reported_as_current(self):
  q=ObservedQueue(self.path);self.cycle(q)
  old=self.snapshot()["investigations"];rows=q.analytics_snapshot([],20);done=[j for k in rows["sample_keys"] for j in rows["jobs"][k] if j["state"]=="done"]
  self.assertEqual(len(done),2)
  with sqlite3.connect(q.path) as c:
   c.execute("UPDATE observed_jobs SET updated=? WHERE id=?",(self.now+1,done[0]["id"]))
   c.execute("UPDATE observed_cases SET observed_at=? WHERE case_key=?",(self.now+1,done[1]["case_key"]))
   c.execute("UPDATE observed_cycles SET ts=?",(self.now+1,))
  after=self.snapshot()["investigations"]
  self.assertEqual(after["current_completed_local_jobs"],0)
  self.assertEqual(after["current_job_states"].get("invalid_record"),1)
  self.assertEqual(after["current_case_sample"]["states"].get("check_unknown"),1)
  self.assertIsNone(after["last_recorded_cycle"]);self.assertEqual(after["recorded_job_states"],old["recorded_job_states"])
 def test_http_and_no_raw_or_live_claim(self):
  m=self.m;before=self.fixture.counts();q=ObservedQueue(self.path);self.cycle(q)
  stored=q.analytics_snapshot([],20)
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();url=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?section=analytics";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path="",code=200,authenticated=True):
   try:
    with urllib.request.urlopen(urllib.request.Request(url+path,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:self.assertEqual(r.status,code);return r.read().decode()
   except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":""}):get(code=401,authenticated=False);get(code=404)
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    data=json.loads(get("&format=json"));r=data["observed_analytics"]
    self.assertEqual(r,self.snapshot());self.assertIsNone(data["primary_count"]);self.assertFalse(r["production_data"])
    self.assertNotIn("forum:9023",repr(r));self.assertNotIn("https://t.me/",repr(r));self.assertNotIn("PRIVATE_",repr(r))
    h=get();self.assertIn("Операционная аналитика",h);self.assertIn("Локальный стенд · не production",h);self.assertIn("Контрольная выборка недоступна",h)
    self.assertIn("Точное пересечение подборки и очереди",h);self.assertIn("Расходы за 24 часа в рабочей системе: неизвестно",h)
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":""}):
    self.assertEqual(json.loads(get("&format=json"))["observed_analytics"]["investigations"]["state"],"disabled")
  finally:server.shutdown();server.server_close();t.join()
  self.assertEqual(q.analytics_snapshot([],20),stored);self.assertEqual(self.fixture.counts(),before)
if __name__=="__main__":unittest.main()
