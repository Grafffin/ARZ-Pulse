"""P16 actual fixture DB -> private current DTO."""
import runpy
import tempfile

from cases.brief.observed import read_complaint_dto

fixture=runpy.run_path("tests/performance/bench_history.py")
for posts in (1,10,51):
    with tempfile.TemporaryDirectory(prefix="arz-p16-") as root:
        m=fixture["fixture_app"](root);now=fixture["NOW"]
        try:
            fixture["setup"](m,1,posts)
            eid="forum:9000"
            with m.db() as c:
                rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
                try:read_complaint_dto(m,c,eid,rev,now)
                except ValueError:pass
                else:raise AssertionError("query-only required")
                c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                d=read_complaint_dto(m,c,eid,rev,now)
                assert d and d["schema"]=="complaint_research_dto.v1"
                assert not any(d[k] for k in ("server_verified","authority_verified","sanction_verified","publication_ready","model_used"))
                tokens={x["source_token"] for x in d["sources"]}
                assert all(x["source_token"] in tokens and x["source_url"].startswith("https://forum.arizona-rp.com/threads/9000/post-") for x in d["facts"])
                assert not any(x["section"]=="other_reply" and "жалоба принята" in x["attributed_text"] for x in d["facts"])
                assert "game_character_identity" in d["missing"] and "rule_version_at_event" in d["missing"]
                expected="obtain_reply" if posts==1 else "verify_authority" if posts==10 else "resolve_conflict"
                assert d["next_check"]==expected,d
                assert (d["state"]=="conflict_review")==(posts==51)
                assert read_complaint_dto(m,c,eid,rev,now)==d
                assert read_complaint_dto(m,c,eid,rev+1,now) is None
                c.rollback()
            with m.db() as c:
                c.execute("INSERT OR REPLACE INTO editorial_dirty VALUES(?,?)",(eid,now))
            with m.db() as c:
                c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                assert read_complaint_dto(m,c,eid,rev,now) is None
                c.rollback()
            m.editorial_reconcile(now)
            if posts==10:
                with m.db() as c:
                    payload=dict(text_content="Бан на 7 дней.",html_content="<p>Бан на 7 дней.</p>",create_date=now-991)
                    token=m.knowledge_forum_ingest(c,"forum_thread","9000","910009",1,"reply_statement",payload,now)
                    m.forum_case_reply_store(c,token,payload,"same","no_recognized_signal",now)
                    m.editorial_mark_post(c,"forum_thread","9000",now)
                m.editorial_reconcile(now)
                with m.db() as c:
                    rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
                    c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                    detail=read_complaint_dto(m,c,eid,rev,now)
                    assert detail["next_check"]=="extract_current_reply",detail
                    c.rollback()
                with m.db() as c:
                    c.execute("UPDATE forum_details SET original_id='999999' WHERE thread_id='9000'")
                    m.editorial_mark_post(c,"forum_thread","9000",now)
                m.editorial_reconcile(now)
                with m.db() as c:
                    rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
                    c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                    detail=read_complaint_dto(m,c,eid,rev,now)
                    assert detail["next_check"]=="obtain_original" and "original_observation" in detail["missing"]
                    c.rollback()
            with m.db() as c:
                c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
            with m.db() as c:
                c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                assert read_complaint_dto(m,c,eid,rev,now) is None
                c.rollback()
        finally:m.c.close()
print("P16 DTO PASS: 1/10/51 actual SQLite posts, incomplete/current/conflict, exact evidence, disabled source")
