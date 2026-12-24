"""P19: actual authenticated local HTTP; provider and model calls forbidden."""
import base64,json,os,runpy,tempfile,threading,urllib.request,urllib.error
from unittest.mock import patch

fixture=runpy.run_path("tests/performance/bench_history.py")
with tempfile.TemporaryDirectory(prefix="arz-p19-") as root:
    m=fixture["fixture_app"](root);now=fixture["NOW"]
    try:
        fixture["setup"](m,1,10)
        def rev():
            with m.db() as c:return c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}"
        auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path,code=200,authenticated=True,**headers):
            if authenticated:headers["Authorization"]=auth
            try:
                with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers),timeout=10) as res:
                    assert res.status==code,(path,res.status,code)
                    assert res.headers["Cache-Control"]=="no-store"
                    return res.read().decode()
            except urllib.error.HTTPError as e:
                assert e.code==code,(path,e.code,code)
        q=f"?id=forum%3A9000&revision={rev()}"
        p="/editorial-complaint-v1"+q
        try:
            with patch.dict(os.environ,{"ARZPULSE_COMPLAINT_V1_PREVIEW":""}):
                get(p,401,False);get(p,404)
            with patch.dict(os.environ,{"ARZPULSE_COMPLAINT_V1_PREVIEW":"local-db-fixture-v1"}):
                get(p,401,False);get(p,403,**{"X-Forwarded-For":"127.0.0.1"})
                get(p,403,Host="untrusted.invalid")
                get(p+"&revision=1",400);get(p+"&format=",400);get(p+"&extra=1",400)
                a=json.loads(get(p+"&format=json"))
                assert a["card"]["next_check"]=="verify_authority" and not a["card"]["publication_ready"]
                assert "Наблюдения источников" in get(p)
                b=json.loads(get("/editorial-brief"+q+"&format=json"))
                assert b["event_id"]=="forum:9000"
                token=a["dependencies"]["projection_token"]
                assert json.loads(get(p+"&format=json&token="+token))==a
                # A source contradiction, not a unified verdict. Current token changes.
                with m.db() as c:
                    payload=dict(text_content="Жалоба отклонена.",html_content="<p>Жалоба принята.</p>",create_date=now-991)
                    token2=m.knowledge_forum_ingest(c,"forum_thread","9000","910009",1,"reply_statement",payload,now)
                    m.forum_case_reply_store(c,token2,payload,"same","conflicting_labels",now)
                    m.editorial_mark_post(c,"forum_thread","9000",now)
                m.editorial_reconcile(now)
                p="/editorial-complaint-v1?id=forum%3A9000&revision="+str(rev())
                get(p+"&format=json&token="+token,409)
                conflict=json.loads(get(p+"&format=json"))
                assert conflict["card"]["state"]=="conflict_review",conflict
                assert not any(conflict["card"][k] for k in ("sanction_verified","authority_verified","publication_ready"))
                assert "общего приговора нет" in get(p)
                desk=json.loads(get("/editorial-desk?format=json"))
                assert not any("forum%3A9000" in x["href"] for x in desk["primary"]),desk
                assert any("forum%3A9000" in x["href"] for x in desk["research"]),desk
                with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
                get(p,409)
        finally:server.shutdown();server.server_close();t.join()
    finally:m.c.close()
print("P19 PASS: local actual HTTP auth/off/forwarded/input bounds/current/old route/conflict desk/stale/withdrawal")
