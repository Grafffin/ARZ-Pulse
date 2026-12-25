"""P50/P51 actual local SQLite heuristic ranking, no live data/model."""
import base64,datetime,json,os,runpy,tempfile,threading,unittest,urllib.request,urllib.error,urllib.parse,random
from unittest.mock import patch
from quality.observed_ranking import read_observed_ranking,rank_observed,score_observed
from cases.brief.observed import read_complaint_dto,read_event_card
F=runpy.run_path("tests/performance/bench_history.py")
class ObservedSelection(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=F["fixture_app"](self.tmp.name);self.now=F["NOW"];m=self.m;now=self.now
  # Twenty-six similar high-volume complaint signals plus a distinct edited
  # reply outside the ordinary per-kind recent scan. All are synthetic.
  F["setup"](m,26,10)
  tid="9025";pid="912509"
  body="Наказание снято."
  # Use actual source ingestion and current paired reply; old body retained.
  with m.db() as c:
   data=dict(text_content="Жалоба отклонена. Наказание выдано верно.",html_content="<p>Жалоба отклонена. Наказание выдано верно.</p>",create_date=now-991)
   token=m.knowledge_forum_ingest(c,"forum_thread",tid,pid,1,"reply_statement",data,now-1)
   m.forum_case_reply_store(c,token,data,"same","same_label",now-1)
   data=dict(text_content=body,html_content="<p>"+body+"</p>",create_date=now-991)
   token=m.knowledge_forum_ingest(c,"forum_thread",tid,pid,1,"reply_statement",data,now)
   m.forum_case_reply_store(c,token,data,"same","same_label",now)
   m.editorial_mark_post(c,"forum_thread",tid,now)
  m.editorial_reconcile(now)
  with m.db() as c:c.execute("UPDATE editorial_events SET updated=? WHERE event_id='forum:9025'",(now-2*86400,))
  day=datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).strftime("%d.%m.%Y")
  updated=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).strftime("%b %d, %Y")
  page=(f'<a href="/hc/arizona-rp/articles/123456-fixture"><h3>Исправления и улучшения от {day}</h3>'
        f'<div>Список изменений, которые доступны на всех серверах с {day}.</div><p>1. Исправлена работа Item Market.</p><small>Обновлено {updated}</small></a>').encode()
  entries,evidence=m.external_parse_help_listing(page,now)
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
  self.assertTrue(m.external_save("official.patchnotes",entries,{},now,help_evidence=evidence))
  # Auction opening from exact first post, no actual sale/transfer.
  sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v["kind"]=="auction")
  root="https://forum.arizona-rp.com/threads/202/";stamp=datetime.datetime.fromtimestamp(now-200,datetime.timezone.utc).isoformat()
  self.assertTrue(m.external_save(sid,[("202","Fixture auction",root,stamp,"Drake · Аукционная тема · Открыта")],{},now))
  with m.db() as c:
   provider=m.EXTERNAL_SPECS[sid][0]
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES(?,?,?,?,?,'posts',?,?,?,'Открыта')",("202",sid,provider,1,"Fixture auction",now,now,"21"))
   text="Начальная ставка: 1.000.000 SA$. Шаг ставки: 100.000 SA$."
   m.knowledge_forum_ingest(c,provider,"202","21",1,"original_statement",dict(text_content=text,html_content="<p>"+text+"</p>",create_date=now-600),now)
   m.editorial_mark_post(c,provider,"202",now)
  m.editorial_reconcile(now)
 def tearDown(self):
  self.m.c.close();self.tmp.cleanup()
 def read(self):
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c)
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_observed_ranking(self.m,c,self.now)
 def test_rare_edit_and_genre_diversity(self):
  result=self.read();by={r["event_id"]:r for r in result["top"]}
  self.assertIn("forum:9025",by,result)
  self.assertEqual(result["top"][0]["priority"],"correction_review",result["top"][0])
  self.assertEqual(result["top"][0]["event_id"],"forum:9025")
  self.assertTrue(result["pool_limited"]["complaint"]);self.assertIn("official:123456",by);self.assertIn("forum:202",by)
  self.assertEqual(by["official:123456"]["N_features"]["utility"]["points"],10)
  self.assertFalse(any(x["confirmed_event"] or x["publication_ready"] for x in result["top"]))
  self.assertTrue(all(x["H"] is None and x["C_incomplete"] and x["N_incomplete"] for x in result["top"]))
  self.assertTrue(all(x["N_features"]["rarity"]["points"] is None for x in result["top"]))
  self.assertGreater(result["legacy_common_count"],0);self.assertFalse(result["production_selection_changed"])
  shuffled=list(result["top"]);random.Random(43).shuffle(shuffled)
  self.assertEqual([x["event_id"] for x in rank_observed(shuffled)],[x["event_id"] for x in result["top"]])
  # Disabled source no longer contributes a candidate or old score.
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
  self.assertNotIn("official:123456",{r["event_id"] for r in self.read()["top"]})
 def test_deadline_requires_current_open_exact_time(self):
  m=self.m;now=self.now
  deadline=datetime.datetime.fromtimestamp(now+3600,datetime.timezone.utc).strftime("%d.%m.%Y %H:%M")
  with patch.dict(os.environ,{"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":"local-db-fixture-v1"}):
   with m.db() as c:
    provider=c.execute("SELECT provider FROM forum_details WHERE thread_id='202'").fetchone()[0]
    text="Начальная ставка: 1.000.000 SA$.\nОкончание: "+deadline+" (UTC)"
    m.knowledge_forum_ingest(c,provider,"202","21",1,"original_statement",dict(text_content=text,html_content="<p>Начальная ставка: 1.000.000 SA$.</p><p>Окончание: "+deadline+" (UTC)</p>",create_date=now-600),now)
    m.editorial_mark_post(c,provider,"202",now)
   m.editorial_reconcile(now)
   row=next(x for x in self.read()["top"] if x["event_id"]=="forum:202")
   self.assertEqual(row["priority"],"deadline_review",row)
   self.assertFalse(row["reported_deadline"]["verified_current_deadline"])
   with m.db() as c:c.execute("UPDATE forum_details SET status='Закрыта' WHERE thread_id='202'")
   r=self.read()
   self.assertFalse(any(x["event_id"]=="forum:202" and x["priority"]=="deadline_review" for x in r["top"]))
 def test_score_source_only_and_tamper(self):
  m=self.m;now=self.now
  with m.db() as c:
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   card=read_complaint_dto(m,c,"forum:9000",rev,now)
   score=score_observed(card,now)
   self.assertEqual(score["priority"],"sanction_review");self.assertIsNone(score["N_features"]["impact"]["points"]);self.assertEqual(score["C_lower_bound"],25)
   self.assertFalse(score["independent_confirmation"])
   self.assertTrue(all(set(x["features"].values())=={25,None} for x in score["C_claims"]))
   card["facts"][0]["attributed_text"]="unsupported mutation"
   with self.assertRaises(ValueError):score_observed(card,now)
 def test_rank_duplicate_ambiguous_revision_and_conflict(self):
  import copy
  from cases.brief.dependencies import digest
  r=self.read();first=r["top"][0];other=r["top"][1]
  self.assertEqual(len(rank_observed([first,copy.deepcopy(first),other])),2)
  stale=copy.deepcopy(first);stale["revision"]="999";stale["digest"]=digest({k:v for k,v in stale.items() if k!="digest"})
  self.assertEqual([x["event_id"] for x in rank_observed([first,stale,other])],[other["event_id"]])
  m=self.m;now=self.now
  with m.db() as c:
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   card=read_complaint_dto(m,c,"forum:9000",rev,now)
   card["state"]="conflict_review";card["review_checks"]=[dict(reason="fixture_conflict",source_tokens=[card["sources"][0]["source_token"]],source_urls=[card["sources"][0]["url"]])]
   card["digest"]=digest({k:v for k,v in card.items() if k!="digest"})
   v=score_observed(card,now)
   self.assertEqual(v["priority"],"conflict_review");self.assertIsNone(v["C_lower_bound"])
   self.assertTrue(v["conflict"]);self.assertFalse(v["confirmed_event"]);self.assertEqual(v["typed_statement_count"],0)
 def test_http_and_no_writes(self):
  m=self.m
  def counts():
   with m.db() as c:return tuple(c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("external_entries","editorial_events","knowledge_forum_observations","forum_details","editorial_review"))
  before=counts();server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();url=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?section=selection";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path="",code=200,authenticated=True):
   try:
    with urllib.request.urlopen(urllib.request.Request(url+path,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:self.assertEqual(r.status,code);return r.read().decode()
   except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":""}):get(code=401,authenticated=False);get(code=404)
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    result=json.loads(get("&format=json"));r=result["selection"];self.assertEqual({k:v for k,v in r.items() if k!="official_notice_shelf"},self.read());self.assertFalse(r["official_notice_shelf"]["available"]);self.assertIsNone(result["primary_count"]);self.assertIsNone(result["research_count"])
    h=get();self.assertIn("Параллельная подборка",h);self.assertIn("Резонанс неизвестен",h);self.assertIn("Открыть дело и план проверки",h)
    self.assertNotIn("PRIVATE_FIXTURE",h);get("&lane=research",400)
  finally:server.shutdown();server.server_close();t.join()
  self.assertEqual(before,counts())
if __name__=="__main__":unittest.main()
