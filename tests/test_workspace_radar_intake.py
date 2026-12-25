import base64,json,os,runpy,tempfile,threading,time,unittest,urllib.request,urllib.error
from unittest.mock import patch
from editorial_ui.radar_intake import read_radar_intake
f=runpy.run_path("tests/performance/bench_history.py")
P1=-1001234567891;P2=-1001234567892;P3=-1001234567893
def source(m,c,name,peer,now,status="active_verified"):
 c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(name,peer,now))
 c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,name))
 item=dict(id="tg:"+name,platform="tg",handle=name,url="https://t.me/"+name,status=status,ingest_mode="public_posts_only")
 c.execute("INSERT INTO catalog VALUES(?,?,?)",(item["id"],"tg",json.dumps(item)))
def message(c,peer,mid,now,text,rev=1,deleted=0,edit=0):
 c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,now-10,text))
 if rev is not None:c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted,edit_ts) VALUES(?,?,?,?,?)",(peer,mid,rev,deleted,edit))
def group(c,key,ids,now):
 c.execute("INSERT INTO radar_events VALUES(?,?,?,?,?,?)",(key,80,"Сообщество","PRIVATE_LEGACY_SUMMARY",json.dumps(ids),now))
class RadarIntake(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=f["fixture_app"](self.tmp.name);self.now=f["NOW"]
  with self.m.db() as c:
   source(self.m,c,"fixture_public_a",P1,self.now);source(self.m,c,"fixture_public_b",P2,self.now);source(self.m,c,"fixture_excluded",P3,self.now,"excluded")
   message(c,P1,1,self.now,"Бан")
   message(c,P1,2,self.now,"Сбой")
   message(c,P1,3,self.now,"Куплю предмет, цена 10")
   message(c,P1,4,self.now,"Аукцион PRIVATE_BODY_MARKER")
   message(c,P1,5,self.now,"Бан",rev=None)
   message(c,P1,6,self.now,"Отказ жалобы",deleted=1)
   message(c,P2,7,self.now,"Бан")
   message(c,P2,8,self.now,"Обновление",rev=2,edit=self.now-1)
   message(c,P3,9,self.now,"Бан PRIVATE_EXCLUDED")
   c.execute("CREATE TABLE IF NOT EXISTS radar_events(key TEXT PRIMARY KEY,score INTEGER,category TEXT,summary TEXT,members TEXT,updated INTEGER)")
   group(c,"ok",[[P1,1],[P2,7]],self.now-5)
   group(c,"edited",[[P2,8]],self.now-5)
   group(c,"deleted",[[P1,6]],self.now-5)
 def tearDown(self):
  self.m.c.close(); self.tmp.cleanup()
 def read(self,limit=1000):
  with self.m.db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_radar_intake(self.m,c,self.now,limit=limit)
 def test_early_short_and_legacy_revision(self):
  x=self.read()
  self.assertEqual(x["eligible_sources"],2);self.assertEqual(x["short_leads"],4);self.assertEqual(x["lead_count"],5);self.assertEqual(x["copy_count_sample"],1)
  self.assertEqual(x["legacy_current_groups"],1);self.assertEqual(x["legacy_stale_groups"],2)
  self.assertFalse(x["publication_ready"]);self.assertIsNone(x["proof_count"])
  self.assertNotIn("PRIVATE",repr(x));self.assertNotIn("fixture_excluded",repr(x));self.assertNotIn("/5",repr(x));self.assertNotIn("/6",repr(x))
  self.assertEqual({y["same_text_sample_count"] for y in x["rows"] if y["categories"]==["moderation"]},{2})
  self.assertTrue(all(y["scope"] is None and not y["claim_verified"] for y in x["rows"]))
 def test_http_local_auth_ui_and_no_writes(self):
  m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();url=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?section=radar";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path="",code=200,authenticated=True):
   try:
    with urllib.request.urlopen(urllib.request.Request(url+path,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:self.assertEqual(r.status,code);return r.read().decode()
   except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":""}):get(code=401,authenticated=False);get(code=404)
   with m.db() as c:before=(c.execute("SELECT count(*) FROM messages").fetchone()[0],c.execute("SELECT count(*) FROM radar_events").fetchone()[0])
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    data=json.loads(get("&format=json"));self.assertEqual(data["intake"]["lead_count"],5);self.assertIsNone(data["primary_count"]);self.assertIsNone(data["research_count"])
    h=get();self.assertIn("Короткий сигнал",h);self.assertIn("Радар · ранние сигналы",h);self.assertIn("https://t.me/fixture_public_a/1",h);self.assertNotIn("PRIVATE_BODY_MARKER",h);self.assertNotIn("PRIVATE_LEGACY_SUMMARY",h)
   with m.db() as c:after=(c.execute("SELECT count(*) FROM messages").fetchone()[0],c.execute("SELECT count(*) FROM radar_events").fetchone()[0])
   self.assertEqual(before,after)
  finally:server.shutdown();server.server_close();t.join()
 def test_exact_citation_to_case_outside_ranked_feed(self):
  m=self.m;now=self.now
  f["setup"](m,15,10)
  with m.db() as c:
   desk=m.editorial_newsdesk_read(c,now)
   from editorial_ui.workspace import identify
   visible={identify(x)[0] for k in ("primary","research") for x in desk[k] if identify(x)}
   choices=c.execute("SELECT event_id,revision,evidence FROM editorial_events WHERE kind='complaint' AND verification!='unavailable' ORDER BY event_id").fetchall()
   eid,rev,raw=next(x for x in choices if x[0] not in visible)
   url=json.loads(raw)[0]["reply_url"];self.assertTrue(url.startswith("https://forum.arizona-rp.com/"))
   # A URL-only post must survive even without a topic keyword.
   message(c,P1,20,now,url)
   message(c,P1,21,now,"https://forum.arizona-rp.com/threads/999999999/")
   message(c,P1,22,now,"https://forum.arizona-rp.com.evil.invalid/threads/9000/")
  x=self.read();by={r["url"]:r for r in x["rows"]}
  q=by["https://t.me/fixture_public_a/20"]["citations"][0]
  self.assertEqual(q["relationship"],"same_known_post");self.assertEqual((q["case_key"],q["case_revision"]),(eid,rev));self.assertFalse(q["independent_confirmation"])
  self.assertEqual(by["https://t.me/fixture_public_a/21"]["citations"][0]["relationship"],"current_case_missing")
  self.assertNotIn("https://t.me/fixture_public_a/22",by)
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path):
   with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    h=get("?section=radar");self.assertIn("Открыть текущее дело",h);self.assertIn("Ссылка на известный пост",h)
    from urllib.parse import urlencode
    link="?"+urlencode(dict(id=eid,revision=rev,entry="radar",format="json"))
    card=json.loads(get(link))["card"];self.assertIsNotNone(card);self.assertEqual(card["event_id"],eid)
    self.assertIsNone(json.loads(get("?"+urlencode(dict(id=eid,revision=rev+1,entry="radar",format="json"))))["card"])
    with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
    self.assertIsNone(json.loads(get(link))["card"])
    x=json.loads(get("?section=radar&format=json"))["intake"]
    q=next(r for r in x["rows"] if r["url"].endswith("/20"))["citations"][0]
    self.assertEqual(q["relationship"],"current_case_missing")
  finally:server.shutdown();server.server_close();t.join()
 def test_current_reference_recurrence_not_event_merge(self):
  m=self.m;now=self.now;f["setup"](m,2,10)
  with m.db() as c:
   ref="https://forum.arizona-rp.com/threads/9000/post-910009"
   message(c,P1,30,now-700,ref);message(c,P1,31,now-400,ref);message(c,P2,32,now-30,ref)
   message(c,P2,33,now-30,ref,deleted=1);message(c,P2,34,now-30,ref,rev=None)
   message(c,P3,35,now-30,ref)
   message(c,P1,36,now-30,"https://forum.arizona-rp.com/threads/9000/")
   message(c,P2,37,now-30,"https://forum.arizona-rp.com/threads/9000/")
   message(c,P1,38,now-30,"https://forum.arizona-rp.com/threads/999999999/")
   message(c,P2,39,now-30,"https://forum.arizona-rp.com/threads/999999999/")
  v=self.read();r=v["reference_activity"];self.assertEqual(r["repeated_target_count"],1,r)
  g=r["groups"][0];self.assertEqual(g["target_url"],ref)
  self.assertEqual((g["message_count"],g["channel_count"]),(3,2));self.assertEqual([x["observed_count"] for x in g["intervals"]],[1,1,1])
  self.assertFalse(g["independent_confirmation"]);self.assertFalse(g["event_merge_allowed"]);self.assertFalse(r["sample_complete"])
  from editorial_ui.radar_render import radar_html
  h=radar_html(v);self.assertIn("Повторные ссылки на первоисточники",h);self.assertIn("3 сообщений · 2 каналов",h)
  with m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=32",(P2,))
  g=self.read()["reference_activity"]["groups"][0];self.assertEqual((g["message_count"],g["channel_count"]),(2,1))
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  self.assertEqual(self.read()["reference_activity"]["repeated_target_count"],0)
 def test_missing_exact_sources_are_research_hints_not_cases(self):
  m=self.m;now=self.now;f["setup"](m,2,10)
  target="https://forum.arizona-rp.com/threads/999999999/"
  post="https://forum.arizona-rp.com/threads/9000/post-911111"
  known="https://forum.arizona-rp.com/threads/9000/post-910009"
  with m.db() as c:
   message(c,P1,40,now,target);message(c,P2,41,now,target)
   message(c,P1,42,now,target,deleted=1);message(c,P3,43,now,target)
   message(c,P1,44,now,post);message(c,P2,45,now,known)
   message(c,P1,46,now,"https://forum.arizona-rp.com/posts/7777777/")
   message(c,P2,47,now,"https://forum.arizona-rp.com.evil.invalid/threads/999999999/")
   before=c.execute("SELECT count(*) FROM editorial_events").fetchone()[0]
  r=self.read()["missing_exact_refs"];by={x["target_url"]:x for x in r["rows"]}
  self.assertEqual(by[target]["message_count"],2);self.assertEqual(by[target]["channel_count"],2)
  self.assertEqual(by[target]["reason"],"local_case_absent");self.assertEqual(by[post]["reason"],"post_not_in_current_evidence")
  self.assertEqual(by["https://forum.arizona-rp.com/posts/7777777/"]["reason"],"post_thread_unknown")
  self.assertNotIn(known,by);self.assertTrue(all(not z["case_created"] and not z["external_execution_allowed"] and not z["event_merge_allowed"] for z in by.values()))
  self.assertEqual(r["external_calls"],0);self.assertFalse(r["publication_ready"])
  from editorial_ui.radar_render import radar_html
  h=radar_html(self.read());self.assertIn("Недостающие первоисточники",h);self.assertIn("Открыть источник вручную",h)
  with m.db() as c:
   c.execute("UPDATE message_lifecycle SET revision=2,deleted=1 WHERE chat=? AND id=41",(P2,))
   c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  r=self.read()["missing_exact_refs"];by={x["target_url"]:x for x in r["rows"]}
  self.assertEqual(by[target]["message_count"],1);self.assertNotIn(post,by);self.assertNotIn(known,by)
  self.assertGreaterEqual(r["skipped"]["current_case_unavailable"],2)
  with m.db() as c:self.assertEqual(before,c.execute("SELECT count(*) FROM editorial_events").fetchone()[0])
 def test_waiting_pointer_resolves_only_after_actual_local_ingest(self):
  target="https://forum.arizona-rp.com/threads/9000/post-910009"
  with self.m.db() as c:message(c,P1,60,self.now,target)
  r=self.read();by={x["target_url"]:x for x in r["missing_exact_refs"]["rows"]}
  self.assertEqual(by[target]["reason"],"local_case_absent")
  # A subsequently observed local post has exact ID and current enabled source.
  f["setup"](self.m,1,10)
  r=self.read();self.assertNotIn(target,{x["target_url"] for x in r["missing_exact_refs"]["rows"]})
  row=next(x for x in r["rows"] if x["url"].endswith("/60"))
  self.assertEqual(row["citations"][0]["relationship"],"same_known_post")
  self.assertEqual(row["citations"][0]["case_key"],"forum:9000")
  from cases.research.observed_pilot import discover_candidates,read_admission_basis
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   lead=next(x for x in discover_candidates(self.m,c,self.now,set(),6) if x["case_key"]=="forum:9000")
   self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertIsNotNone(read_admission_basis(self.m,c,lead,self.now))
 def test_lookup_limit_is_not_a_missing_primary(self):
  with self.m.db() as c:
   for i in range(81):message(c,P1,100+i,self.now,"https://forum.arizona-rp.com/threads/"+str(80000000+i)+"/")
  r=self.read()["missing_exact_refs"]
  self.assertEqual(r["target_count"],80);self.assertEqual(r["skipped"],{"lookup_limit":1})
  self.assertTrue(r["source_sample_limited"]);self.assertTrue(r["display_limited"]);self.assertEqual(len(r["rows"]),20)
 def test_topic_pulse_counts_short_copies_without_event_claims(self):
  with self.m.db() as c:
   message(c,P1,78,self.now-700,"Бан")
   message(c,P2,79,self.now-400,"Бан")
   message(c,P2,80,self.now-20,"Бан по другой жалобе")
   message(c,P2,81,self.now,"Сбой серверов",deleted=1)
   message(c,P3,82,self.now,"Бан")
  data=self.read()["topic_activity"];by={x["topic"]:x for x in data["rows"]}
  q=by["moderation"];self.assertEqual(q["messages"],5);self.assertEqual(q["channels"],2);self.assertEqual(q["distinct_exact_texts"],2);self.assertEqual(q["exact_copy_excess"],3)
  self.assertEqual([x["messages"] for x in q["intervals"]],[1,1,3]);self.assertEqual(q["with_exact_link"],0)
  self.assertFalse(data["sample_complete"]);self.assertIsNone(data["event_count"]);self.assertIsNone(data["hype_score"]);self.assertIsNone(data["independent_confirmations"])
  self.assertNotIn("hash",repr(data));self.assertNotIn("Бан",repr(data))
  self.assertEqual(by["outage"]["messages"],1)
  from editorial_ui.radar_render import radar_html
  self.assertIn("Пульс тем",radar_html(self.read()))
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  data=self.read()["topic_activity"];self.assertFalse(data["available"]);self.assertIsNone(data["topic_count"])
 def test_bounded_and_no_fuzzy_identity(self):
  with self.m.db() as c:
   for i in range(1000,2200):message(c,P1,i,self.now,"Бан")
  x=self.read();self.assertTrue(x["examined_limit_reached"]);self.assertEqual(x["examined"],1000);self.assertLessEqual(len(x["rows"]),100)
  self.assertFalse(x["sample_complete"]);self.assertEqual(x["main_stream_writes"],0)
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  x=self.read();self.assertFalse(x["available"]);self.assertEqual(x["rows"],[])
if __name__=="__main__":unittest.main()
