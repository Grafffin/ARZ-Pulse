"""Case-local discussions over exact current public source links."""
import runpy,unittest,os,base64,json,threading,urllib.request,urllib.error,urllib.parse,sqlite3
from unittest.mock import patch
from cases.brief.observed_public_references import read_case_public_references
from cases.brief.observed import read_complaint_dto,read_event_card
from cases.brief.dependencies import dependency_map
from cases.brief.observed_drafts import observed_dependency_map
from editorial_ui.case_public_reference_render import html
T=runpy.run_path("tests/test_workspace_observed_selection.py")
F=runpy.run_path("tests/test_workspace_radar_intake.py")
P1=-1001234567891;P2=-1001234567892;P3=-1001234567893
ROOT="https://forum.arizona-rp.com/threads/9000/"
POST=ROOT+"post-910009"
class CaseReferences(unittest.TestCase):
 def setUp(self):
  self.fixture=T["ObservedSelection"]("test_rare_edit_and_genre_diversity");self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now
  with self.m.db() as c:
   F["source"](self.m,c,"fixture_public_a",P1,self.now);F["source"](self.m,c,"fixture_public_b",P2,self.now);F["source"](self.m,c,"fixture_excluded",P3,self.now,"excluded")
   F["message"](c,P1,1,self.now,"PRIVATE_BODY_MARKER "+POST)
   F["message"](c,P2,2,self.now,"https://forum.arizona-rp.com/posts/910009/")
   F["message"](c,P1,3,self.now,ROOT)
   F["message"](c,P1,4,self.now,ROOT+"post-999999")
   F["message"](c,P1,5,self.now,"https://forum.arizona-rp.com/threads/9001/post-910009")
   F["message"](c,P1,6,self.now,"https://forum.arizona-rp.com/posts/999999/")
   F["message"](c,P1,7,self.now,POST,deleted=1)
   F["message"](c,P1,8,self.now,POST,rev=None)
   F["message"](c,P1,9,self.now+30,POST)
   F["message"](c,P3,10,self.now,POST)
   F["message"](c,P2,11,self.now,POST,rev=2,edit=self.now+30)
   F["message"](c,P2,12,self.now,POST,rev=2,edit=self.now-1)
   F["message"](c,P2,13,self.now,POST,rev=2,edit=0)
   F["message"](c,P2,14,self.now-86400,POST)
   F["message"](c,P2,15,self.now,"https://forum.arizona-rp.com.evil.invalid/threads/9000/post-910009")
 def tearDown(self):self.fixture.tearDown()
 def snapshot(self):
  c=self.m.workspace_read_db();self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN");return c
 def card(self,c,key="forum:9000"):
  rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(key,)).fetchone()[0]
  if key=="forum:9000":
   card=read_complaint_dto(self.m,c,key,rev,self.now);return card,dependency_map(card)
  card=read_event_card(self.m,c,key,rev,self.now);return card,observed_dependency_map(card)
 def read(self,key="forum:9000",limit=4000):
  with self.snapshot() as c:
   card,deps=self.card(c,key);return read_case_public_references(self.m,c,card,deps,self.now,limit=limit)
 def counts(self):
  with self.m.db() as c:return [c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("external_entries","editorial_events","editorial_review","messages","message_lifecycle")]
 def test_exact_and_thread_only_and_no_stale_or_private(self):
  before=self.counts();r=self.read();by={int(x["url"].rsplit("/",1)[1]):x for x in r["rows"]}
  self.assertEqual(set(by),{1,2,3,4,12});self.assertEqual(r["exact_source_messages"],3);self.assertEqual(r["thread_only_messages"],2);self.assertEqual(r["channels_with_pointers"],2)
  self.assertEqual(by[2]["target_urls"],[POST]);self.assertEqual(by[4]["target_urls"],[]);self.assertEqual(by[4]["relationship"],"thread_only_pointer")
  self.assertEqual(by[12]["revision"],2);self.assertFalse(r["independent_confirmation"]);self.assertFalse(r["revision_of_cited_source_at_post_date_verified"])
  self.assertFalse(any(x["content_or_revision_agreement_verified"] for x in r["rows"]))
  self.assertNotIn("PRIVATE",repr(r));self.assertNotIn("fixture_excluded",repr(r));self.assertNotIn("evil.invalid",html(r));self.assertIn("Публичные обсуждения",html(r))
  self.assertEqual(self.counts(),before)
  with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=3,deleted=1 WHERE chat=? AND id=12",(P2,))
  self.assertEqual(self.read()["exact_source_messages"],2)
 def test_auction_and_official_exact_url_not_same_id_or_other_post(self):
  with self.m.db() as c:
   F["message"](c,P1,21,self.now,"https://forum.arizona-rp.com/threads/202/post-21")
   F["message"](c,P1,22,self.now,"https://forum.arizona-rp.com/threads/203/post-21")
   F["message"](c,P2,23,self.now,"https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture")
   F["message"](c,P2,24,self.now,"https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-other")
  a=self.read("forum:202");self.assertEqual(a["exact_source_messages"],1);self.assertEqual(a["rows"][0]["target_urls"],["https://forum.arizona-rp.com/threads/202/post-21"])
  o=self.read("official:123456");self.assertEqual(o["exact_source_messages"],1);self.assertTrue(o["rows"][0]["url"].endswith("/23"))
 def test_official_story_exact_post_and_no_self_reference(self):
  import types
  from cases.brief.observed import read_story_card
  m=self.m;now=self.now;peer=-1001234567890;handle=m.EDITORIAL_OFFICIAL_TG_HANDLE
  target="https://t.me/arizona_rpcom/31"
  with m.db() as c:
   F["source"](m,c,handle,peer,now);self.assertTrue(m.official_tg_observe(c,handle,peer,peer,types.SimpleNamespace(username=handle,usernames=[],broadcast=True),now))
   F["message"](c,peer,31,now,"Зимняя лихорадка стартует 23 декабря 2026 года. x3. 7 дней. "+target)
   F["message"](c,P1,32,now,target);F["message"](c,P2,33,now,"https://t.me/arizona_rpcom/32")
   m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  with self.snapshot() as c:
   sid=c.execute("SELECT story_id FROM knowledge_story_candidates LIMIT 1").fetchone()[0];packet=m.editorial_story_packet(c,sid,now)
   card=read_story_card(m,c,sid,packet["review_token"],now);deps=observed_dependency_map(card)
   r=read_case_public_references(m,c,card,deps,now)
   self.assertEqual(r["case_key"],"story:"+sid)
   self.assertEqual(r["exact_source_messages"],1,r);self.assertEqual(r["rows"][0]["target_urls"],[target]);self.assertTrue(r["rows"][0]["url"].endswith("/32"))
 def test_source_disable_projection_change_and_alias(self):
  with self.snapshot() as c:card,deps=self.card(c)
  self.assertEqual(self.read()["exact_source_messages"],3)
  with patch.object(self.m,"editorial_observed_tg_handles",return_value=["fixture_public_a","fixture_alias","fixture_public_b"]),patch.object(self.m,"editorial_tg_public_peer",side_effect=lambda c,h:P2 if h=="fixture_public_b" else P1):
   r=self.read();self.assertTrue(r["source_selection_limited"]);self.assertEqual(r["channels_with_pointers"],1);self.assertEqual(r["exact_source_messages"],2)
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  with self.snapshot() as c:r=read_case_public_references(self.m,c,card,deps,self.now)
  self.assertEqual(r["state"],"case_unavailable");self.assertIsNone(r["matching_messages"]);self.assertEqual(r["rows"],[])
 def test_bounded_peer_scan_and_read_only(self):
  r=self.read(limit=2);self.assertLessEqual(r["inspected_rows"],2);self.assertEqual(r["per_peer_cap_reached"],2);self.assertFalse(r["sample_complete"])
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  r=self.read();self.assertEqual(r["state"],"no_current_public_sources");self.assertIsNone(r["matching_messages"])
  with self.m.db() as c:
   card,deps=None,None
   with self.snapshot() as ro:card,deps=self.card(ro)
   with self.assertRaises(ValueError):read_case_public_references(self.m,c,card,deps,self.now)
 def test_http_and_exact_binding(self):
  m=self.m;before=self.counts()
  with self.snapshot() as c:card,deps=self.card(c)
  url="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id="forum:9000",revision=card["revision"],entry="radar"))
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path):
   with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    data=json.loads(get(url+"&format=json"));r=data["case_public_references"];self.assertEqual(r["projection_token"],deps["projection_token"]);self.assertEqual(r["exact_source_messages"],3)
    h=get(url);self.assertIn("Публичные обсуждения",h);self.assertIn("Открыть обсуждение",h);self.assertNotIn("PRIVATE_BODY_MARKER",h);self.assertNotIn("fixture_excluded",h)
    self.assertFalse(data["publication_ready"])
    with patch("cases.brief.observed_public_references.read_case_public_references",side_effect=sqlite3.OperationalError("fixture")):
     degraded=json.loads(get(url+"&format=json"));self.assertIsNotNone(degraded["card"]);self.assertEqual(degraded["case_public_references"]["state"],"local_read_unavailable");self.assertIn("Локальная сверка ссылок недоступна",get(url))
  finally:server.shutdown();server.server_close();t.join()
  self.assertEqual(before,self.counts())
if __name__=="__main__":unittest.main()
