"""P28 actual local pipeline from ranked/precisely cited case to local queue."""
import base64,json,os,runpy,threading,unittest,urllib.request,urllib.error,urllib.parse
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis
from cases.research.observed_pilot import discover_candidates,read_admission_basis,pilot_cycle
from cases.research.observed_queue import ObservedQueue
F=runpy.run_path("tests/test_workspace_observed_selection.py")
S=runpy.run_path("tests/test_workspace_radar_intake.py")
PEER=-1001999999901
HANDLE="fixture_pipeline"
TARGET="https://forum.arizona-rp.com/threads/9023/post-912309"
KEY="forum:9023"
class Pilot(unittest.TestCase):
 def setUp(self):
  self.fixture=F["ObservedSelection"]("test_rare_edit_and_genre_diversity");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now;self.path=self.m.DATA/"workspace-observed-queue-fixture.db"
  with self.m.db() as c:
   S["source"](self.m,c,HANDLE,PEER,self.now)
   S["message"](c,PEER,1,self.now,TARGET)
   S["message"](c,PEER,2,self.now,"https://forum.arizona-rp.com/threads/9024/")
   S["message"](c,PEER,3,self.now,"https://forum.arizona-rp.com/threads/999999999/")
   S["message"](c,PEER,4,self.now,"https://forum.arizona-rp.com.evil.invalid/threads/9025/")
 def tearDown(self):self.fixture.tearDown()
 def snapshot(self,fn,*args):
  with self.m.db() as c:
   if (self.m.DATA/"youtube-cache.db").is_file():self.m.external_yt_attach(c)
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return fn(self.m,c,*args)
 def discover(self,excluded,now,limit):return self.snapshot(discover_candidates,now,excluded,limit)
 def read(self,key,now):return self.snapshot(read_current_basis,key,now)
 def admission(self,row,now):return self.snapshot(read_admission_basis,row,now)
 def counts(self):
  with self.m.db() as c:return tuple(c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("external_entries","editorial_events","knowledge_forum_observations","forum_details","editorial_review","messages"))
 def test_integrated_discovery_admission_two_cycles(self):
  pre=self.counts();q=ObservedQueue(self.path);leads=self.discover(set(),self.now,6)
  self.assertEqual(leads[0]["case_key"],"forum:9025")
  target=next(r for r in leads if r["case_key"]==KEY);self.assertEqual(target["trigger"]["source_url"],f"https://t.me/{HANDLE}/1")
  self.assertEqual(target["trigger"]["target_url"],TARGET);self.assertEqual(target["trigger"]["kind"],"exact_reference")
  self.assertFalse(any(x["trigger"]["kind"]=="exact_reference" and x["case_key"]=="forum:9024" for x in leads))
  summary=pilot_cycle(q,self.discover,self.read,lambda:self.now,read_admission=self.admission)
  self.assertEqual(summary["admitted"],6);self.assertEqual(summary["worker_states"],{"done":2});self.assertEqual(summary["external_calls"],0)
  trigger=q.admitted(KEY,q.current(KEY)["generation"]);self.assertEqual(trigger["source_url"],f"https://t.me/{HANDLE}/1")
  self.assertEqual(trigger["target_url"],TARGET)
  initial={x["case_key"] for x in q.cases(20)}
  second=pilot_cycle(q,self.discover,self.read,lambda:self.now,read_admission=self.admission)
  self.assertEqual(second["admitted"],6);self.assertEqual(len(q.cases(20)),12)
  self.assertTrue(initial<={x["case_key"] for x in q.cases(20)})
  self.assertEqual(q.last_cycle()["summary"],second);self.assertEqual(pre,self.counts())
 def test_reference_edit_between_discovery_and_admission(self):
  q=ObservedQueue(self.path)
  def discover(excluded,now,limit):
   rows=self.discover(excluded,now,limit)
   with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2,deleted=1,edit_ts=? WHERE chat=? AND id=1",(now,PEER))
   return rows
  result=pilot_cycle(q,discover,self.read,lambda:self.now,read_admission=self.admission)
  self.assertEqual(result["admission_states"]["source_changed_before_admission"],1)
  self.assertIsNone(q.current(KEY));self.assertEqual(result["external_calls"],0)
 def test_http_auth_flag_and_cycle_summary(self):
  before=self.counts();m=self.m
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def request(url,code=200,fields=None,authenticated=True):
   body=urllib.parse.urlencode(fields).encode() if fields is not None else None
   try:
    with urllib.request.urlopen(urllib.request.Request(base+url,data=body,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:self.assertEqual(r.status,code);return r.read().decode()
   except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
  post="/editorial-workspace-queue";page="/editorial-workspace-v1?section=investigations";fields={"csrf":m.CSRF,"action":"pilot"}
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":""}):
    request(post,404,fields);self.assertFalse(self.path.exists())
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    request(post,401,fields,False);request(post,400,dict(fields,csrf="invalid"));self.assertFalse(self.path.exists())
    self.assertIn("Локальный цикл",request(page));self.assertFalse(self.path.exists())
    h=request(post,fields=fields);self.assertIn("Последний локальный цикл",h);self.assertIn("Цитирующее сообщение на момент отбора",h)
    data=json.loads(request(page+"&format=json"))["investigations"]
    self.assertEqual(data["last_cycle"]["summary"]["admitted"],6)
    self.assertEqual(data["last_cycle"]["summary"]["external_calls"],0)
    self.assertEqual(before,self.counts())
  finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main()
