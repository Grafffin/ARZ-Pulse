"""P27/P29 actual fixture queue; stale basis, leases, duplicate, HTTP."""
import base64,concurrent.futures,copy,json,os,runpy,threading,unittest,urllib.request,urllib.error,urllib.parse
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis
from cases.research.observed_queue import ObservedQueue,work_one,refresh_cases,EXECUTABLE
F=runpy.run_path("tests/test_workspace_observed_plan.py")
class ObservedWork(unittest.TestCase):
 def setUp(self):
  self.fixture=F["ObservedPlan"]("test_current_mechanic_and_plan");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now;self.key="forum:303"
  self.path=self.m.DATA/"workspace-observed-queue-fixture.db"
 def tearDown(self):self.fixture.tearDown()
 def read(self,key=None,now=None):
  with self.m.db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_current_basis(self.m,c,key or self.key,self.now if now is None else now)
 def disable(self,source):
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(source,))
 def counts(self):
  with self.m.db() as c:return tuple(c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("external_entries","editorial_events","knowledge_forum_observations","forum_details","editorial_review"))
 def test_current_plan_real_lease_two_workers(self):
  before=self.counts();b=self.read();_,_,_,plan=self.fixture.view()
  self.assertEqual(b["plan"],plan)
  q=ObservedQueue(self.path);self.assertEqual(q.sync(b,self.now,0)["generation"],1)
  initial=q.rows(self.key);self.assertEqual(q.sync(b,self.now,1)["state"],"duplicate");self.assertEqual(q.rows(self.key),initial)
  self.assertEqual(q.sync(b,self.now,0)["state"],"generation_conflict")
  self.assertEqual({x["operation"] for x in initial if x["state"]=="queued"},EXECUTABLE)
  self.assertTrue(all(x["due"] is None for x in initial if x["state"]=="blocked"))
  def run():return work_one(ObservedQueue(self.path,initialize=False),self.read,lambda:self.now)
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   outcomes=list(pool.map(lambda _:run(),range(2)))
  self.assertEqual({x["operation"] for x in outcomes},EXECUTABLE);self.assertTrue(all(x["state"]=="done" and x["external_calls"]==0 for x in outcomes))
  self.assertEqual(run()["state"],"idle")
  rows=q.rows(self.key);self.assertEqual(sum(x["state"]=="done" for x in rows),2)
  self.assertTrue(all(json.loads(x["result"])["confirmed_event"] is False for x in rows if x["result"]))
  self.assertEqual(len([x for x in q.log() if x["state"]=="done"]),2);self.assertEqual(before,self.counts())
 def test_expired_lease_late_writer_and_reopen(self):
  q=ObservedQueue(self.path);b=self.read();q.sync(b,self.now,0);a=q.lease(self.now,seconds=1)
  restarted=ObservedQueue(self.path,initialize=False);bjob=restarted.lease(self.now+1,seconds=30)
  self.assertEqual(a["id"],bjob["id"]);self.assertNotEqual(a["lease"],bjob["lease"])
  self.assertFalse(q.finish(a,self.read(now=self.now+1),self.now+1))
  self.assertTrue(restarted.finish(bjob,self.read(now=self.now+1),self.now+1))
  self.assertFalse(restarted.finish(bjob,self.read(now=self.now+1),self.now+1))
  # Source disappears after all active local results, refresh does not wait
  # for another job. This is unavailable, not proof of deletion.
  self.disable("forum.3630")
  self.assertEqual(refresh_cases(q,self.read,lambda:self.now+2)["counts"],{"source_unavailable":1})
  self.assertEqual(q.current(self.key)["state"],"unavailable")
  self.assertTrue(all(x["state"]=="superseded" and x["result"] is None for x in q.rows(self.key)))
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
  self.assertEqual(refresh_cases(q,self.read,lambda:self.now+3)["counts"],{"queued":1})
  self.assertEqual(q.current(self.key)["generation"],3)
 def test_change_during_read_replans_same_case_revision(self):
  q=ObservedQueue(self.path);old=self.read();q.sync(old,self.now,0)
  calls=[]
  def changing(key,now):
   calls.append(key)
   if len(calls)==2:self.disable("official.patchnotes")
   return self.read(key,now)
  r=work_one(q,changing,lambda:self.now)
  self.assertEqual(r["state"],"queued");self.assertTrue(r["basis_changed"])
  new=self.read()
  self.assertEqual(old["revision"],new["revision"]);self.assertEqual(old["projection"],new["projection"])
  self.assertNotEqual(old["plan_digest"],new["plan_digest"])
  self.assertEqual(q.current(self.key)["generation"],2)
  former=q.generation_rows(self.key,1);self.assertTrue(all(x["state"]=="superseded" and x["result"] is None for x in former))
  newrows=q.generation_rows(self.key,2);self.assertNotIn("review_local_mechanic_context",{x["operation"] for x in newrows})
  self.assertIn("check_local_mechanic_context",{x["operation"] for x in newrows})
  self.assertEqual(work_one(q,self.read,lambda:self.now)["state"],"done")
  self.assertTrue(all(x["operation"] not in EXECUTABLE or x["state"]=="done" for x in q.generation_rows(self.key,2)))
 def test_case_scope_and_fair_refresh(self):
  import datetime
  m=self.m;now=self.now
  sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v["server"]=="Mesa" and v["kind"]=="complaint")
  root="https://forum.arizona-rp.com/threads/304/";stamp=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat()
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
  self.assertTrue(m.external_save(sid,[("304","Same fixture complaint",root,stamp,"Mesa · Жалоба: заявление, не доказанный факт · Закрыта")],{},now))
  with m.db() as c:
   provider=m.EXTERNAL_SPECS[sid][0]
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES(?,?,?,?,?,'posts',?,?,?,'Закрыта')",("304",sid,provider,1,"Same fixture complaint",now,now,"41"))
   body="Жалоба на работу Item Market. Бан на 30 дней."
   m.knowledge_forum_ingest(c,provider,"304","41",1,"original_statement",dict(text_content=body,html_content="<p>"+body+"</p>",create_date=now-30),now);m.editorial_mark_post(c,provider,"304",now)
  m.editorial_reconcile(now)
  a=self.read();b=self.read("forum:304");self.assertIsNotNone(b)
  self.assertEqual(a["card"]["source_server_labels"],["Drake"]);self.assertEqual(b["card"]["source_server_labels"],["Mesa"])
  self.assertNotEqual(a["projection"],b["projection"]);self.assertNotEqual(a["fingerprint"],b["fingerprint"])
  official=self.read("official:123456");self.assertIsNotNone(official)
  q=ObservedQueue(self.path);q.sync(a,now,0)
  with patch("cases.research.observed_queue.MAX_CASES",1):
   with self.assertRaises(ValueError):q.sync(b,now,0)
  q.sync(b,now,0);q.sync(official,now,0)
  job=q.lease(now);self.assertFalse(q.finish(job,b if job["case_key"]!=b["case_key"] else a,now))
  order=[]
  def trace(key,stamp):order.append(key);return self.read(key,stamp)
  for _ in range(3):refresh_cases(q,trace,lambda:now,limit=1)
  self.assertEqual(set(order),{self.key,"forum:304","official:123456"});self.assertEqual(len(order),3)
  self.disable("forum.3630")
  refresh_cases(q,self.read,lambda:now,limit=3)
  self.assertEqual(q.current(self.key)["state"],"unavailable")
  self.assertEqual(q.current("forum:304")["state"],"active")
 def test_original_revision_edit_fences_late_worker(self):
  m=self.m;now=self.now;q=ObservedQueue(self.path);old=self.read();q.sync(old,now,0);job=q.lease(now)
  with m.db() as c:
   body="Жалоба на работу Item Market. Бан на 60 дней."
   m.knowledge_forum_ingest(c,"forum_thread","303","31",1,"original_statement",dict(text_content=body,html_content="<p>"+body+"</p>",create_date=now-30),now)
   m.editorial_mark_post(c,"forum_thread","303",now)
  m.editorial_reconcile(now)
  new=self.read();self.assertNotEqual(old["projection"],new["projection"])
  self.assertEqual(refresh_cases(q,self.read,lambda:now,limit=1)["counts"],{"queued":1})
  self.assertFalse(q.finish(job,old,now));self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(self.key,1)))
  self.assertEqual(q.current(self.key)["generation"],2)
 def test_unknown_plan_tamper_no_jobs_and_safe_retry(self):
  q=ObservedQueue(self.path);b=self.read();bad=copy.deepcopy(b);bad["plan"]["tasks"][0]["operation"]="unknown_operation"
  with self.assertRaises(ValueError):q.sync(bad,self.now,0)
  self.assertIsNone(q.current(self.key));q.sync(b,self.now,0)
  def broken(*args):raise ValueError("fixture local exception")
  r=work_one(q,broken,lambda:self.now);self.assertEqual(r["state"],"retry")
  rows=q.rows(self.key);retry=next(x for x in rows if x["state"]=="retry");self.assertEqual(retry["due"],self.now+60)
  self.assertTrue(all(x["due"] is None for x in rows if x["state"]=="blocked"))
 def test_corrupt_fixture_queue_does_not_hide_case(self):
  from editorial_ui.investigations import queue_action,read_view,action_html
  self.path.write_bytes(b"fixture not sqlite")
  b=self.read();v=dict(card=b["card"],dependencies=b["dependencies"],readiness=b["readiness"],observed_context=b["context"],research_plan=b["plan"])
  self.assertIn("Локальная очередь недоступна",action_html(queue_action(self.path,v,"fixture")))
  with self.m.db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   result=read_view(self.m,c,self.path,self.now,True)
   self.assertEqual(result["error"],"local_queue_unavailable")
  self.assertEqual(self.path.read_bytes(),b"fixture not sqlite")
 def test_http_local_only_cas_and_visible_invalidation(self):
  m=self.m;now=self.now;before=self.counts();b=self.read()
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def request(url,code=200,fields=None,authenticated=True):
   body=urllib.parse.urlencode(fields).encode() if fields is not None else None
   try:
    with urllib.request.urlopen(urllib.request.Request(base+url,data=body,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:self.assertEqual(r.status,code);return r.read().decode()
   except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
  path="/editorial-workspace-v1?section=investigations";post="/editorial-workspace-queue"
  case="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=self.key,revision=b["revision"],entry="radar"))
  fields=dict(csrf=m.CSRF,action="enqueue",id=self.key,revision=b["revision"],projection=b["projection"],plan_digest=b["plan_digest"],generation=0)
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":""}):
    request(post,404,fields);self.assertFalse(self.path.exists());self.assertIn("пока отключена",request(path))
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    request(post,401,fields,False);request(post,400,dict(fields,csrf="invalid"));request(post,409,dict(fields,plan_digest="0"*64));self.assertFalse(self.path.exists())
    self.assertIn("Добавить точный план в очередь",request(case));self.assertFalse(self.path.exists())
    h=request(post,fields=fields);self.assertIn("Локальная очередь расследований",h);self.assertIn("Выполнить один локальный шаг".lower(),h.lower())
    q=ObservedQueue(self.path,initialize=False);self.assertEqual(q.current(self.key)["generation"],1)
    request(post,409,fields)
    request(post,fields=dict(fields,generation=1));self.assertEqual(q.current(self.key)["generation"],1)
    request(post,fields=dict(csrf=m.CSRF,action="tick"));self.assertTrue(any(x["state"]=="done" for x in q.rows(self.key)))
    self.assertEqual(before,self.counts())
    self.disable("official.patchnotes")
    snapshot=json.loads(request(path+"&format=json"))["investigations"]
    self.assertEqual(snapshot["cases"][0]["source_check"],"basis_changed")
    self.assertTrue(all(j["state"]=="superseded" for j in snapshot["cases"][0]["jobs"]))
    stale_html=request(path);self.assertNotIn("Снимок источников актуален. Решение не подтверждено.",stale_html);self.assertIn("Прошлый результат не используется",stale_html)
    self.assertEqual(q.current(self.key)["generation"],1) # GET is read-only
    request(post,fields=dict(csrf=m.CSRF,action="tick"));self.assertEqual(q.current(self.key)["generation"],2)
    self.assertEqual(before,self.counts())
  finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main()
