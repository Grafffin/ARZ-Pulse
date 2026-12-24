import os,runpy,tempfile,unittest,datetime,json,base64,urllib.request,threading,copy
from unittest.mock import patch
from cases.brief.observed import read_complaint_dto
from cases.brief.dependencies import dependency_map,digest
from cases.brief.observed_context import read_observed_context
from cases.research.observed_plan import build_plan,still_valid
from radar_v1.rules.observed_readiness import read_complaint_readiness
F=runpy.run_path("tests/performance/bench_history.py")
class ObservedPlan(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=F["fixture_app"](self.tmp.name);self.now=F["NOW"];m=self.m;now=self.now
  day=datetime.datetime.fromtimestamp(now-2*86400,datetime.timezone.utc).strftime("%d.%m.%Y")
  updated=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).strftime("%b %d, %Y")
  body=(f'<a href="/hc/arizona-rp/articles/123456-fixture"><h3>Исправления и улучшения от {day}</h3>'
        f'<div>PRIVATE_FIXTURE_BODY. Список изменений, которые доступны на всех серверах с {day}.</div>'
        f'<p>1. Повышен лимит суммы на аукционе SIM-карт до 10 млрд VC$; 2. Исправлена работа Item Market.</p><small>Обновлено {updated}</small></a>').encode()
  entries,evidence=m.external_parse_help_listing(body,now)
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
  self.assertTrue(m.external_save("official.patchnotes",entries,{},now,help_evidence=evidence))
  root="https://forum.arizona-rp.com/threads/303/";stamp=datetime.datetime.fromtimestamp(now-10,datetime.timezone.utc).isoformat()
  self.assertTrue(m.external_save("forum.3630",[("303","fixture complaint",root,stamp,"Drake · Жалоба: заявление, не доказанный факт · Закрыта")],{},now))
  with m.db() as c:
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status) VALUES('303','forum.3630','forum_thread',1,'fixture','done',?,?, '31','32','Закрыта')",(now,now))
   text="Жалоба на работу Item Market. Бан на 30 дней."
   m.knowledge_forum_ingest(c,"forum_thread","303","31",1,"original_statement",dict(text_content=text,html_content="<p>"+text+"</p>",create_date=now-30),now)
   m.editorial_mark_post(c,"forum_thread","303",now)
  m.editorial_reconcile(now)
 def tearDown(self):self.m.c.close();self.tmp.cleanup()
 def view(self):
  m=self.m;now=self.now
  with m.db() as c:
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:303'").fetchone()[0]
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   card=read_complaint_dto(m,c,"forum:303",rev,now)
   if not card:return None,None,None,None
   deps=dependency_map(card);ready=read_complaint_readiness(m,c,"forum:303",rev,now);ctx=read_observed_context(m,c,card,deps,now);plan=build_plan(card,deps,ready,ctx)
   return card,ready,ctx,plan
 def test_current_mechanic_and_plan(self):
  card,ready,ctx,plan=self.view()
  self.assertEqual(ctx["state"],"context_found",ctx)
  self.assertEqual([x["mechanic"] for x in ctx["mechanic_context"]],["item_market"])
  item=ctx["mechanic_context"][0];self.assertEqual(item["official_evidence"]["url"],"https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture")
  self.assertFalse(item["causal_relation_verified"]);self.assertEqual(item["numeric_mentions"],[])
  self.assertEqual(ctx["identity_state"],"unresolved");self.assertNotIn("PRIVATE_FIXTURE_BODY",repr(ctx));self.assertNotIn("sim_auction",repr(ctx))
  by={x["operation"]:x for x in plan["tasks"]}
  self.assertEqual(by["obtain_reply"]["target"],"https://forum.arizona-rp.com/threads/303/post-32")
  self.assertEqual(by["obtain_reply"]["state"],"blocked_external");self.assertEqual(by["review_local_mechanic_context"]["state"],"local_ready")
  self.assertFalse(plan["automatic_execution"]);self.assertTrue(all(not x["external_execution_allowed"] for x in plan["tasks"]))
  self.assertTrue(still_valid(plan,card,dependency_map(card),ready,ctx))
 def test_source_disabling_invalidates_context_and_plan(self):
  a,r,ctx,p=self.view()
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
  b,r2,ctx2,p2=self.view()
  self.assertEqual(ctx2["state"],"unknown");self.assertEqual(ctx2["mechanic_context"],[]);self.assertFalse(still_valid(p,b,dependency_map(b),r2,ctx2))
  self.assertFalse(any(x["operation"]=="review_local_mechanic_context" for x in p2["tasks"]))
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  self.assertIsNone(self.view()[0])
  with self.m.db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   with self.assertRaises(ValueError):read_observed_context(self.m,c,a,dependency_map(a),self.now)
 def test_http_actual_and_conflict_plan(self):
  card,ready,ctx,plan=self.view();m=self.m;t0=self.now
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    from urllib.parse import urlencode
    q="?"+urlencode(dict(id="forum:303",revision=card["revision"],entry="radar"))
    def get(path):
     with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
    data=json.loads(get(q+"&format=json"));self.assertIsNone(data["plan_error"]);self.assertEqual(data["observed_context"],ctx);self.assertEqual(data["research_plan"],plan)
    h=get(q);self.assertIn("Ранее наблюдавшиеся изменения механики",h);self.assertIn("Item Market",h);self.assertIn("Проверить точный ответ",h);self.assertIn("Внешняя проверка не запущена",h);self.assertNotIn("PRIVATE_FIXTURE_BODY",h)
    from editorial_ui.review import ReviewJournal
    with m.db() as c:rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='official:123456'").fetchone()[0]
    def post(action,text,seq,**extra):
     body=urlencode(dict(csrf=m.CSRF,id="forum:303",revision=card["revision"],projection=data["dependencies"]["projection_token"],seq=seq,action=action,text=text,entry="radar",**extra)).encode()
     with urllib.request.urlopen(urllib.request.Request(base.replace("-v1","-review"),data=body,headers={"Authorization":auth}),timeout=10) as r:
      self.assertEqual(r.status,200);self.assertIn("entry=radar",r.url);return r.read().decode()
    self.assertIn("official:123456",post("link","case-local mechanic candidate",0,target=f"official:123456@{rev}"))
    journal=ReviewJournal(m.DATA/"workspace-review-fixture.db",initialize=False);rows=journal.actions("forum:303")
    self.assertEqual(rows[0]["payload"]["target_id"],"official:123456")
    linked=get(q);self.assertIn("Обе версии актуальны; связь не доказана",linked);self.assertIn("Открыть актуальное дело",linked)
    with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
    disabled=get(q);self.assertIn("Связанное дело сейчас недоступно",disabled);self.assertNotIn("Открыть актуальное дело",disabled)
    with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
    self.assertIn("Обе версии актуальны; связь не доказана",get(q))

    self.assertIn("Связь разделена",post("split","no merge",rows[0]["seq"],action_seq=rows[0]["seq"]))
    self.assertEqual([x["action"] for x in journal.actions("forum:303")],["link","split"])
   # A conflict with exact current source token suppresses all other tasks.
   b=copy.deepcopy(card);b["state"]="conflict_review";b["review_checks"]=[dict(reason="fixture_conflict",source_tokens=[b["sources"][0]["source_token"]],source_urls=[b["sources"][0]["url"]])];b["digest"]=digest({k:v for k,v in b.items() if k!="digest"})
   p=build_plan(b,dependency_map(b));self.assertEqual([x["operation"] for x in p["tasks"]],["review_conflict"])
   with self.assertRaises(ValueError):build_plan(b,dependency_map(b),ready,ctx)
  finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main()
