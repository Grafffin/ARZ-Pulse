import base64,json,os,runpy,tempfile,threading,urllib.request,urllib.error,unittest
from unittest.mock import patch
from editorial_ui.workspace import render,context_html,checks_html
from editorial_ui.review import ReviewJournal
f=runpy.run_path("tests/performance/bench_history.py")
class Workspace(unittest.TestCase):
    def test_http_actual_snapshot(self):
        with tempfile.TemporaryDirectory() as root:
            m=f["fixture_app"](root);now=f["NOW"];f["setup"](m,2,10)
            server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
            def get(path,code=200,authenticated=True):
                try:
                    with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:
                        assert r.status==code;return r.read().decode()
                except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
            try:
                with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":""}):
                    get("/editorial-workspace-v1",401,False);get("/editorial-workspace-v1",404)
                with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
                    html=get("/editorial-workspace-v1");self.assertIn("В работе редакции",html)
                    with m.db() as c:rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
                    q=f"/editorial-workspace-v1?id=forum%3A9000&revision={rev}&q=Fixture&kind=complaint&lane=research"
                    data=json.loads(get(q+"&format=json"))
                    # Fixture may be primary; check actual route lane rather than invent.
                    if data["card"] is None:q=q.replace("lane=research","lane=all");data=json.loads(get(q+"&format=json"))
                    self.assertIsNotNone(data["card"])
                    draft=data["draft"];self.assertIsNone(data["draft_error"]);self.assertEqual(draft["state"],"research_summary")
                    self.assertTrue(draft["sentences"]);self.assertFalse(draft["publication_ready"])
                    self.assertEqual(draft["projection_token"],data["dependencies"]["projection_token"])
                    self.assertTrue(all(set(x["refs"])<={f["ref"] for f in data["card"]["facts"]} for x in draft["sentences"]))
                    self.assertIn("Черновик для редактора",get(q))
                    h=get(q);self.assertIn("Точный пост",h);self.assertIn("Сохранить фильтры",h)
                    self.assertIn("Проверки по делу",h);self.assertIn("Заявление о блокировке",h)
                    self.assertFalse(data["readiness"]["sanction_verified"]);self.assertEqual(data["readiness"]["source_projection_token"],data["dependencies"]["projection_token"])
                    self.assertIn("kind=complaint",h);self.assertIn("q=Fixture",h)
                    get("/editorial-workspace-v1?lane=bad",400)
                    self.assertIn("Источники и сбор",get("/editorial-workspace-v1?section=sources"))
                    self.assertIn("Контрольная выборка недоступна",get("/editorial-workspace-v1?section=analytics"))
                    (m.DATA/"workspace-analytics-fixture.json").write_text(json.dumps(dict(mode="synthetic",cohort="fixture",rows=[])))
                    self.assertIn("не определено",get("/editorial-workspace-v1?section=analytics"))
                    self.assertIn("Нет локальных задач",get("/editorial-workspace-v1?section=checks"))
                    from cases.brief.demo import build_demo
                    from cases.research.queue import LocalQueue
                    p,tokens=build_demo();LocalQueue(m.DATA/"workspace-queue-fixture.db").submit(p,tokens,now)
                    self.assertIn("search_local_case_index",get("/editorial-workspace-v1?section=checks"))
                    self.assertIn("fictional-asset1",get("/editorial-workspace-context-fixture"))
                    self.assertNotIn("fictional-asset1",get("/editorial-workspace-context-fixture?scenario=withdrawn"))
                    token=data["dependencies"]["projection_token"]
                    def post(csrf,action,text,seq,expected=token,code=303,**extra):
                        import urllib.parse
                        class NoRedirect(urllib.request.HTTPRedirectHandler):
                            def redirect_request(self,*args,**kwargs):return None
                        opener=urllib.request.build_opener(NoRedirect)
                        body=urllib.parse.urlencode(dict(csrf=csrf,id="forum:9000",revision=rev,projection=expected,seq=seq,action=action,text=text,**extra)).encode()
                        req=urllib.request.Request(base+"/editorial-workspace-review",data=body,headers={"Authorization":auth})
                        try:
                            with opener.open(req,timeout=10) as res:self.assertEqual(res.status,code)
                        except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
                    post("wrong","note","first",0,code=400)
                    post(m.CSRF,"note","first",0)
                    self.assertIn("first",get(q));post(m.CSRF,"note","first",0)
                    post(m.CSRF,"note","stale draft",0,code=409)
                    self.assertIn("stale draft",get(q))
                    j=ReviewJournal(m.DATA/"workspace-review-fixture.db",initialize=False)
                    seq=max(r["seq"] for r in j.actions("forum:9000"))
                    with m.db() as c:target_rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9001'").fetchone()[0]
                    post(m.CSRF,"link","candidate link",seq,target="forum:9001@"+str(target_rev))
                    link=j.actions("forum:9000")[-1];self.assertEqual(link["action"],"link")
                    post(m.CSRF,"split","mistaken link",link["seq"],action_seq=link["seq"])
                    self.assertEqual(j.actions("forum:9000")[-1]["action"],"split")
                    post(m.CSRF,"link","bad stale target",0,target="forum:9001@999",code=409)
                    with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
                    stale=json.loads(get(q+"&format=json"));self.assertIsNone(stale["card"]);self.assertIsNone(stale["draft"])
                    self.assertIn("Дело недоступно",get(q))
            finally:server.shutdown();server.server_close();t.join();m.c.close()
    def test_review_conflict_keeps_note_and_candidate_link_reverse(self):
        with tempfile.TemporaryDirectory() as root:
            j=ReviewJournal(root+"/review.db");a="a"*64;b="b"*64
            def act(action,payload,seq,expected=a,current=a):
                return j.apply(case_id="forum:1",current_projection=current,expected_projection=expected,expected_seq=seq,action=action,payload=payload,now=1)
            n=act("note",{"text":"первая заметка"},0);self.assertEqual(n["state"],"saved")
            self.assertEqual(act("note",{"text":"первая заметка"},0)["state"],"duplicate")
            stale=act("note",{"text":"черновик"},n["seq"],current=b);self.assertEqual(stale["state"],"conflict_draft_saved")
            self.assertEqual(j.actions("forum:1")[0]["payload"]["text"],"первая заметка")
            link=act("link",{"target_id":"forum:2","target_projection":b,"reason":"точная связь для проверки"},stale["seq"],current=b,expected=b)
            self.assertEqual(link["state"],"saved")
            self.assertEqual(act("split",{"action_seq":link["seq"],"reason":"ошибочная связь"},link["seq"],current=b,expected=b)["state"],"saved")
    def test_context_queue_views(self):
        self.assertIn("Стоимость неизвестна",context_html({"scope":"synthetic_only","valuation":{"estimated":0}}))
        self.assertNotIn("90000000",context_html({"scope":"synthetic_only","valuation":{"estimated":0}}))
        h=checks_html([dict(state="blocked",kind="read_current_reply",reason="unsupported_external",due=None)])
        self.assertIn("Нет назначенного времени",h);self.assertNotIn("Следующее допустимое время:",h)
if __name__=="__main__":unittest.main()
