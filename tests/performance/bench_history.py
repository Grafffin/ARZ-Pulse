"""P06 offline benchmark of actual complaint read and render paths.

Run from repository root with PYTHONPATH=$PWD. Synthetic disposable DB only.
Reports server-side HTML byte sizes, SQL counts and timings, never real FPS,
provider performance, or original user data. No external API or paid calls.
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import math
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
import time
import types
from unittest.mock import patch

NOW=1798104600
ROOT='https://forum.arizona-rp.com/threads/'


def stamp(offset):
    return datetime.datetime.fromtimestamp(NOW+offset,datetime.timezone.utc).isoformat()


class FixtureDateTime(datetime.datetime):
    @classmethod
    def now(cls,tz=None):
        value=datetime.datetime.fromtimestamp(NOW,datetime.timezone.utc)
        return value.replace(tzinfo=None) if tz is None else value.astimezone(tz)


class TimeProxy:
    time=staticmethod(lambda:NOW)

    def __getattr__(self,key):
        return getattr(time,key)


def _forbid(*args,**kwargs):
    raise AssertionError("external_network_forbidden")


def fixture_app(path,source="app.py"):
    dest=Path(path)/"app.py"
    shutil.copy2(source,dest)
    (dest.parent/"telegram-sources.json").write_text('{"sources":[]}',encoding="utf-8")
    (dest.parent/"panel.password").write_text("fixture-password",encoding="utf-8")
    spec=importlib.util.spec_from_file_location("p06_fixture_app",dest)
    m=importlib.util.module_from_spec(spec)
    fake={"telethon":types.SimpleNamespace(TelegramClient=None,events=None,errors=None),
          "radar":types.SimpleNamespace(),"ocr":types.SimpleNamespace(init=lambda db:None,status="fixture"),
          "semantic":types.SimpleNamespace(status="fixture")}
    with patch.dict(sys.modules,fake):
        spec.loader.exec_module(m)
    m.time=TimeProxy()
    m.capacity=lambda:True
    m.external_forum_request=_forbid
    key=m.DATA/"forum-api.key"
    key.write_text("a"*32,encoding="utf-8");key.chmod(0o600)
    m.external_forum_enable(True)
    return m


def inputs(cases,posts):
    for i in range(cases):
        tid=str(9000+i)
        original=str(910000+i*100)
        reply=str(910000+i*100+posts-1) if posts>1 else ""
        yield tid,original,reply


def ingest(m,cases,posts):
    with m.db() as c:
        before=c.execute("SELECT count(*) FROM knowledge_forum_observations").fetchone()[0]
        for tid,orig,reply in inputs(cases,posts):
            for j in range(posts):
                body="Бан на 30 дней. Пункт 2.3." if j==0 else "Жалоба принята."
                pid=str(int(orig)+j)
                data=dict(text_content=body,html_content="<p>"+body+"</p>",create_date=NOW-1000+j)
                role="original_statement" if j==0 else "reply_statement"
                token=m.knowledge_forum_ingest(c,"forum_thread",tid,pid,1,role,data,NOW)
                if j:
                    m.forum_case_reply_store(c,token,data,"same","same_label",NOW)
            m.editorial_mark_post(c,"forum_thread",tid,NOW)
        after=c.execute("SELECT count(*) FROM knowledge_forum_observations").fetchone()[0]
    m.editorial_reconcile(NOW)
    return after-before


def setup(m,cases,posts):
    closed=posts>1
    m.external_save("forum.3630",[(tid,"Fixture "+tid,ROOT+tid+"/",stamp(-1000),"Drake · Жалоба: заявление, не доказанный факт · "+("Закрыта" if closed else "Открыта")) for tid,_,_ in inputs(cases,posts)],{},NOW)
    m.editorial_reconcile(NOW)
    with m.db() as c:
        for tid,orig,reply in inputs(cases,posts):
            c.execute("""INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label)
               VALUES(?,'forum.3630','forum_thread',1,'fixture',?,?,?,?,?,?,?,?,?)""",
               (tid,"done" if closed else "thread",NOW,NOW,orig,reply,"Закрыта" if closed else "Открыта",stamp(-1001+posts) if closed else "",
                ROOT+tid+"/post-"+reply if closed else "","В тексте: жалоба принята · требует проверки полномочий автора" if closed else ""))
    return ingest(m,cases,posts)


def quantile(values,p):
    return round(sorted(values)[max(0,math.ceil(p*len(values))-1)],3)


def measure(m,fn,repeats):
    counts=[]
    original=m.db
    def connect():
        c=original()
        c.set_trace_callback(lambda sql: counts.append(sql.split(None,1)[0].upper() if sql.strip() else "EMPTY"))
        return c
    try:
        m.db=connect
        data=[];durations=[];reads=[];statements=[]
        for i in range(repeats+1):
            counts.clear()
            start=time.perf_counter_ns()
            size,n=fn()
            elapsed=(time.perf_counter_ns()-start)/1e6
            if i==0:
                cold=dict(ms=round(elapsed,3),sql_statements=len(counts),reads=sum(x in ("SELECT","WITH") for x in counts))
            else:
                data.append((size,n));durations.append(elapsed);reads.append(sum(x in ("SELECT","WITH") for x in counts));statements.append(len(counts))
        assert len(set(data))==1,"view changed during fixed snapshot"
        return dict(cold_first_call=cold,warm_samples=repeats,p50_ms=round(statistics.median(durations),3),
                    p95_ms=quantile(durations,.95),sql_reads_min=min(reads),sql_reads_max=max(reads),
                    sql_statements_min=min(statements),sql_statements_max=max(statements),
                    html_utf8_bytes=data[0][0],visible_or_returned_rows=data[0][1])
    finally:
        m.db=original


def bench(m,cases,posts,repeats):
    from panel_ui import editorial_newsdesk_html,editorial_brief_html
    ids=["forum:"+tid for tid,_,_ in inputs(cases,posts)]
    def list_view():
        with m.db() as c:
            result=m.editorial_newsdesk_read(c,NOW)
        return len(editorial_newsdesk_html(result).encode()), len(result["primary"])+len(result["research"])
    def history_view():
        size=rows=0
        for eid in ids:
            with m.db() as c:
                revision=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
            brief=m.editorial_brief(eid,revision)
            size+=len(editorial_brief_html(brief).encode())
            rows+=len((brief.get("forum_case_timeline") or {}).get("posts",[]))
        return size,rows
    seeded=setup(m,cases,posts)
    assert seeded==cases*posts
    repeat=ingest(m,cases,posts)
    assert repeat==0
    before=dict(list=measure(m,list_view,repeats),history=measure(m,history_view,repeats))
    old=m.FORUM_FACT_EXTRACTOR
    m.FORUM_FACT_EXTRACTOR=old+"_p06_fixture_version_change"
    changed=ingest(m,cases,posts)
    repeated=ingest(m,cases,posts)
    assert changed==cases*posts and repeated==0
    after=dict(list=measure(m,list_view,repeats),history=measure(m,history_view,repeats))
    with m.db() as c:
        unique=c.execute("SELECT count(*) FROM knowledge_forum_observations").fetchone()[0]
        latest=c.execute("SELECT count(*) FROM knowledge_forum_observations o WHERE o.id=(SELECT max(x.id) FROM knowledge_forum_observations x WHERE x.provider=o.provider AND x.thread_id=o.thread_id AND x.post_id=o.post_id AND x.role=o.role AND x.source_revision=o.source_revision)").fetchone()[0]
    assert unique==cases*posts*2 and latest==cases*posts
    return dict(cases=cases,posts_per_case=posts,seed_observations=seeded,same_version_new=repeat,
                bumped_extractor_new=changed,repeat_bumped_new=repeated,retained_observations=unique,
                current_observations=latest,before=before,after_version_change=after)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats",type=int,default=5)
    parser.add_argument("--quick",action="store_true")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if not 3<=args.repeats<=30:parser.error("--repeats 3..30")
    results=[]
    import panel_ui
    panel_clock=types.SimpleNamespace(datetime=FixtureDateTime,timezone=datetime.timezone)
    with patch("socket.socket.connect",_forbid),patch("socket.create_connection",_forbid),patch("urllib.request.urlopen",_forbid),patch.object(panel_ui,"datetime",panel_clock):
        for cases in (1,20):
            for posts in (1,10,50):
                if args.quick and (cases,posts)!=(1,1):continue
                with tempfile.TemporaryDirectory(prefix="arz-p06-") as root:
                    m=fixture_app(root)
                    try:
                        result=bench(m,cases,posts,args.repeats)
                        results.append(result)
                    finally:
                        m.c.close()
    import platform,sqlite3
    report=dict(method="p06_history_benchmark_v1",python=platform.python_version(),sqlite=sqlite3.sqlite_version,
                platform=platform.system()+" "+platform.machine(),synthetic=True,external_requests=0,
                repeats=args.repeats,results=results,scope="actual local server-side list and batch brief HTML")
    content=json.dumps(report,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(content+"\n",encoding="utf-8")
    print(content)


if __name__=="__main__":
    main()
