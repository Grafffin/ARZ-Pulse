"""Actual P17 source revision, withdrawal and late result invalidation."""
import runpy
import tempfile

from cases.brief.dependencies import dependency_map,still_current
from cases.brief.observed import read_complaint_dto

fixture=runpy.run_path("tests/performance/bench_history.py")
with tempfile.TemporaryDirectory(prefix="arz-p17-") as root:
    m=fixture["fixture_app"](root);now=fixture["NOW"];eid="forum:9000"
    try:
        fixture["setup"](m,1,10)
        def snapshot(previous=None,at=now):
            with m.db() as c:
                rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
                c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                d=read_complaint_dto(m,c,eid,rev,at)
                result=(dependency_map(d) if d else None,still_current(m,c,previous,at) if previous else None)
                c.rollback()
                return result
        a,_=snapshot()
        assert a["fields"]["headline"]==a["fields"]["next_check"]==a["source_tokens"]
        assert len(a["source_tokens"])==10 and a["fact_dependencies"]
        assert snapshot(a,now+1)==(a,True) # display clock alone does not invalidate
        def edit(body):
            with m.db() as c:
                data=dict(text_content=body,html_content="<p>"+body+"</p>",create_date=now-991)
                token=m.knowledge_forum_ingest(c,"forum_thread","9000","910009",1,"reply_statement",data,now)
                m.forum_case_reply_store(c,token,data,"same",m.forum_reply_representation(body,data["html_content"])[1],now)
                m.editorial_mark_post(c,"forum_thread","9000",now)
            m.editorial_reconcile(now)
        edit("Жалоба отклонена.")
        b,ok=snapshot(a)
        assert not ok and b["projection_token"]!=a["projection_token"]
        assert b["revision"]==a["revision"] # a same-listing-revision reply edit
        edit("Жалоба принята.")
        restored,ok=snapshot(a)
        assert not ok and restored["projection_token"] not in (a["projection_token"],b["projection_token"])
        edit("Жалоба принята.")
        assert snapshot(restored)==(restored,True)
        with m.db() as c:
            c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
        assert snapshot(restored)==(None,False)
    finally:m.c.close()
print("P17 PASS: source token A→B→A, retry, late result and withdrawal")
