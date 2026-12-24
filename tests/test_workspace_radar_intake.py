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
 def test_bounded_and_no_fuzzy_identity(self):
  with self.m.db() as c:
   for i in range(1000,2200):message(c,P1,i,self.now,"Бан")
  x=self.read();self.assertTrue(x["examined_limit_reached"]);self.assertEqual(x["examined"],1000);self.assertLessEqual(len(x["rows"]),100)
  self.assertFalse(x["sample_complete"]);self.assertEqual(x["main_stream_writes"],0)
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  x=self.read();self.assertFalse(x["available"]);self.assertEqual(x["rows"],[])
if __name__=="__main__":unittest.main()
