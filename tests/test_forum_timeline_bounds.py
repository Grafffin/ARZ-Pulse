"""P12: selected reply must survive the 50-current-post display bound."""
import runpy
import tempfile

fixture=runpy.run_path("tests/performance/bench_history.py")
with tempfile.TemporaryDirectory(prefix="arz-p12-") as root:
    m=fixture["fixture_app"](root)
    now=fixture["NOW"]
    try:
        fixture["setup"](m,1,51)
        with m.db() as c:
            case=m.forum_case_timeline(c,"forum:9000",now)
            selected=[x for x in case["posts"] if x["selected_reply"]]
            assert len(case["posts"])==50
            assert len(selected)==1 and selected[0]["url"].endswith("/post-910050"),selected
            assert case["truncated"] is True and case["outcome_conflict"] is True
            assert any(r["reason"]=="timeline_truncated" for r in case["review_checks"])
            rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
        brief=m.editorial_brief("forum:9000",rev)
        assert brief["local_editorial_outline"] is None
        from panel_ui import editorial_brief_html
        html=editorial_brief_html(brief)
        assert "Хронология показана не полностью" in html
        assert "post-910050" in html
        m.FORUM_FACT_EXTRACTOR+="_fixture_bump"
        assert fixture["ingest"](m,1,51)==51
        with m.db() as c:
            case=m.forum_case_timeline(c,"forum:9000",now)
            assert case["selected_reply_change"] is None
            assert case["truncated"] and case["outcome_conflict"]

    finally:
        m.c.close()
print("P12 bound PASS: current selected reply retained; incomplete timeline blocks draft")
