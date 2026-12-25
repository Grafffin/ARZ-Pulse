import os,runpy,tempfile,unittest,base64,json,threading,urllib.request
from unittest.mock import patch
from editorial_ui.forum_worklist import read_forum_worklist
f=runpy.run_path("tests/performance/bench_history.py")
class ForumWorklist(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=f["fixture_app"](self.tmp.name);self.now=f["NOW"];f["setup"](self.m,4,10)
  m=self.m;now=self.now
  with m.db() as c:
   def detail(tid):return c.execute("SELECT provider,revision,original_id,post_id FROM forum_details WHERE thread_id=?",(tid,)).fetchone()
   provider,rev,orig,post=detail("9000");m.knowledge_forum_ingest(c,provider,"9000",orig,rev,"original_statement",dict(text_content="PRIVATE_ORIGINAL",html_content=None,create_date=now-20),now)
   provider,rev,orig,post=detail("9001");m.knowledge_forum_ingest(c,provider,"9001",post,rev,"reply_statement",dict(text_content="PRIVATE_REPLY",html_content=None,create_date=now-20),now)
   provider,rev,orig,post=detail("9002");m.knowledge_forum_ingest(c,provider,"9002",post,rev,"reply_statement",dict(text_content="Ожидайте.",html_content="<p>Ожидайте.</p>",create_date=now-20),now)
   c.execute("UPDATE forum_details SET status='Открыта',phase='posts' WHERE thread_id='9003'")
   c.execute("DELETE FROM editorial_dirty WHERE event_id IN ('forum:9000','forum:9001','forum:9002','forum:9003')")
 def tearDown(self):self.m.c.close();self.tmp.cleanup()
 def read(self,limit=200):
  with self.m.db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_forum_worklist(self.m,c,self.now,limit=limit)
 def test_gap_triage_closed_first(self):
  r=self.read();by={x["case_key"]:x for x in r["rows"]}
  self.assertEqual(r["listing_states"],{"closed":3,"open":1})
  self.assertEqual(by["forum:9000"]["operation"],"read_exact_original")
  self.assertEqual(by["forum:9001"]["operation"],"read_exact_reply")
  self.assertEqual(by["forum:9002"]["operation"],"review_current_reply")
  self.assertNotIn("forum:9003",by);self.assertEqual(r["operation_counts"]["no_priority_action"],1)
  self.assertTrue(all(x["priority"]==0 for x in r["rows"]))
  self.assertNotIn("PRIVATE",repr(r));self.assertFalse(r["publication_ready"])
  self.assertTrue(all(not x["automatic_external_execution"] for x in r["rows"]))
 def test_closed_reply_content_not_all_decisions(self):
  m=self.m;now=self.now
  scenarios=[
   ("Закрыто.","same","formal_closure_only","review_current_reply","reply_formal_closure_only"),
   ("Ожидайте.","same","no_known_statement","review_current_reply","decision_vocabulary_unresolved"),
   ("Игрок получил бан на 7 дней.","same","literal_context_only","review_current_reply","reply_context_without_disposition"),
   ("Жалоба принята.","same","explicit_disposition_statement","verify_decision_authority","role_or_execution_unverified"),
   ("Наказание выдано верно.","same","substantive_administrative_statement","verify_decision_authority","role_or_execution_unverified"),
   ("Жалоба принята.","changed","uncertain_representation","review_current_reply","reply_status_or_representation_uncertain"),
  ]
  for body,cross,band,op,reason in scenarios:
   with self.subTest(body=body,cross=cross):
    with m.db() as c:
     provider,rev,post=c.execute("SELECT provider,revision,post_id FROM forum_details WHERE thread_id='9002'").fetchone()
     data=dict(text_content=body,html_content="<p>"+body+"</p>",create_date=now-20)
     token=m.knowledge_forum_ingest(c,provider,"9002",post,rev,"reply_statement",data,now)
     label,comparison=m.forum_reply_representation(data["text_content"],data["html_content"])
     m.forum_case_reply_store(c,token,data,cross,comparison,now)
     c.execute("DELETE FROM editorial_dirty WHERE event_id='forum:9002'")
    view=self.read();row=next(x for x in view["rows"] if x["case_key"]=="forum:9002")
    self.assertEqual(row["operation"],op)
    self.assertEqual(row["reason"],reason)
    self.assertGreater(view["reply_content_bands"].get(band,0),0)
    self.assertFalse(row["automatic_external_execution"])
    self.assertFalse(row["publication_ready"])
 def test_bounded_and_disabled(self):
  r=self.read(limit=2);self.assertTrue(r["scan_limit_reached"]);self.assertEqual(r["examined"],2)
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  self.assertEqual(self.read()["rows"],[])
 def test_actual_http_and_no_writes(self):
  m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?section=checks";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    def get(q):
     with urllib.request.urlopen(urllib.request.Request(base+q,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
    before=self.read();data=json.loads(get("&format=json"));q=data["forum_worklist"];self.assertEqual(q,before);self.assertIsNone(data["primary_count"]);self.assertIsNone(data["research_count"])
    h=get("");self.assertIn("Очередь проверки жалоб",h);self.assertIn("Проверить точный оригинал",h);self.assertIn("Распознать решение в ответе",h);self.assertNotIn("PRIVATE_REPLY",h)
    self.assertEqual(self.read(),before)
  finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main()
