import os,runpy,tempfile,unittest,datetime,base64,json,threading,urllib.request
from unittest.mock import patch
from cases.brief.auction_schedule import literals,paired,coherent_terms,display
f=runpy.run_path("tests/performance/bench_history.py")
S="Начало: 25.12.2026 10:00 МСК\nОкончание: 25.12.2026 15:10 UTC+04:00\nБизнес №123\nРаунд: 2"
class Schedule(unittest.TestCase):
 def test_exact_time_and_identity(self):
  p=literals(S)
  self.assertIn(("auction_start_time_mentioned","2026-12-25T10:00+03:00"),p)
  self.assertIn(("auction_end_time_mentioned","2026-12-25T15:10+04:00"),p)
  self.assertIn(("auction_lot_object_mentioned","business:123"),p)
  self.assertIn(("auction_round_mentioned","2"),p)
  self.assertIn("бизнес №123",display("auction_lot_object_mentioned","business:123"))
 def test_reject_ambiguous_dates(self):
  for x in ["Начало: 25.12 10:00 МСК","Начало: 25.12.2026 10:00","Начало: 31.02.2026 10:00 МСК","Начало: 25.12.2026 24:10 МСК","Начало: 25.12.2026 10:00 UTC+14:30","Окончание: завтра 10:00 МСК","Окончание: 25.12.2026 10:00 МСК?","Начало: 25.12.2026 10:00 МСК (возможно)"]:
   with self.subTest(x=x):self.assertEqual(literals(x),{})
 def test_quote_unlinked_and_mismatch(self):
  self.assertEqual(literals("[quote]"+S+"[/quote]"),{})
  self.assertEqual(literals("Пример:\n"+S),{})
  x,y=paired(S,S.replace("15:10","16:10"))
  self.assertEqual(x.keys(),y.keys());self.assertNotIn(("auction_end_time_mentioned","2026-12-25T15:10+04:00"),x)
  self.assertNotIn(("auction_round_mentioned","2"),literals("Раунд: 2\nРаунд: 3"))
  self.assertEqual(literals("Номер темы: 123"),{})
  self.assertNotIn(("auction_start_time_mentioned","2026-12-25T10:00+03:00"),literals(S+"\nНачало: завтра"))
 def test_reversed_window(self):
  terms=[dict(kind=k,value=v) for k,v in literals(S.replace("15:10","09:10"))]
  self.assertEqual({x["kind"] for x in coherent_terms(terms)},{"auction_lot_object_mentioned","auction_round_mentioned"})
 def test_real_ingest_local_flag_and_current_revision(self):
  with tempfile.TemporaryDirectory() as root:
   m=f["fixture_app"](root);now=f["NOW"]
   try:
    sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v["kind"]=="auction")
    tid="987";pid="9871";url=f"https://forum.arizona-rp.com/threads/{tid}/";date=datetime.datetime.fromtimestamp(now-500,datetime.timezone.utc).isoformat()
    key=m.DATA/"forum-api.key";key.write_text("a"*32);key.chmod(0o600);m.external_forum_enable(True)
    m.external_save(sid,[(tid,"Аукцион · fixture",url,date,"Drake · Аукционная тема · Открыта")],{},now)
    provider=m.EXTERNAL_SPECS[sid][0]
    body="Начальная ставка: 1.000.000 SA$.\nШаг ставки: 100.000 SA$.\n"+S
    data=dict(text_content=body,html_content="".join("<p>"+x+"</p>" for x in body.splitlines()),create_date=now-300)
    # Exact enabled original source; legacy path must not write new facts.
    with m.db() as c:
     c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES(?,?,?,?,?,'posts',?,?,?,'Открыта')",(tid,sid,provider,1,"fixture",now,now,pid))
     with patch.dict(os.environ,{"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":""}):
      old=m.knowledge_forum_ingest(c,provider,tid,pid,1,"original_statement",data,now)
      self.assertEqual(len(m.auction_opening_statement(c,"forum:"+tid,now)["terms"]),2)
     with patch.dict(os.environ,{"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":"local-db-fixture-v1"}):
      token=m.knowledge_forum_ingest(c,provider,tid,pid,1,"original_statement",data,now)
      self.assertNotEqual(token,old)
      opening=m.auction_opening_statement(c,"forum:"+tid,now)
      self.assertEqual(len(opening["terms"]),6,opening);self.assertEqual(opening["source_token"],token)
      self.assertFalse(opening["authority_verified"])
      self.assertEqual(m.knowledge_forum_ingest(c,provider,tid,pid,1,"original_statement",data,now),token)
      outline=m.editorial_source_draft(dict(kind="auction",verification="partial",auction_editorial_packet=m.auction_editorial_packet(c,"forum:"+tid,now)),now)
      self.assertTrue(any("2026-12-25" in x["attributed_text"] for x in outline["facts"]))
    with patch.dict(os.environ,{"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":"local-db-fixture-v1","ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
     m.editorial_reconcile(now)
     with m.db() as c:
      rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",("forum:"+tid,)).fetchone()[0]
      c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
      from radar_v1.rules.observed_readiness import read_auction_readiness
      ready=read_auction_readiness(m,c,"forum:"+tid,rev,now)
      c2=next(x for x in ready["rules"] if x["rule"]=="C02")
      self.assertEqual(c2["state"],"observed_partial");self.assertIn("stated_deadline_not_final",c2["missing"])
      self.assertEqual(len(c2["evidence_refs"]),1);self.assertFalse(c2["publication_ready"])
     server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
     try:
      q=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?id=forum%3A{tid}&revision={rev}&kind=auction&lane=all"
      auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
      with urllib.request.urlopen(urllib.request.Request(q,headers={"Authorization":auth}),timeout=10) as res:h=res.read().decode()
      self.assertIn("2026-12-25 15:10+04:00",h);self.assertIn("Время из первого поста не подтверждено как окончательное",h);self.assertNotIn("stated_deadline_not_final",h)
     finally:server.shutdown();server.server_close();t.join()
     with m.db() as c:
      # New missing HTML replaces earlier paired observation even same input revision.
      m.knowledge_forum_ingest(c,provider,tid,pid,1,"original_statement",dict(data,html_content=None),now)
      self.assertIsNone(m.auction_opening_statement(c,"forum:"+tid,now))
    # No raw body is stored by this typed adapter.
    with m.db() as c:
     self.assertNotIn("Начало: 25.12",repr(list(c.execute("SELECT * FROM knowledge_forum_facts"))))
   finally:m.c.close()
if __name__=="__main__":unittest.main()
