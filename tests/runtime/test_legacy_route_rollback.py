"""P60/P64 local, same synthetic observations before/after/rollback.

The historical Git app is not the installed VPS build. This test exercises
loopback HTTP and received JSON, not provider integrations or production UI.
"""
import base64,copy,hashlib,json,os,runpy,socket,sqlite3,tempfile,threading,unittest,urllib.request,urllib.error,urllib.parse
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
F=runpy.run_path("tests/performance/bench_history.py")
BASE_SHA="a1988a70552da1e06d9e3d0a8c52ea5d5c0349cbcbb079a2de473dfb1861fe71"
LEGACY_STABLE_HEALTH=("version","media_pending","media_done","media_failed","forum_calls_24h","forum_details","editorial_events","editorial_pending","unique_external","message_edits","message_deleted","telegram_sources","telegram_poll_ok")
DATA_TABLES=("external_entries","editorial_events","forum_details","knowledge_forum_observations","editorial_dirty","messages","external_sources","forum_calls","youtube_calls","vk_calls")

def snapshot(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as c:
        return {t:c.execute("SELECT * FROM "+t+" ORDER BY rowid").fetchall() for t in DATA_TABLES if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone()}
def backup(src,dst):
    with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro",uri=True)) as s,closing(sqlite3.connect(dst)) as d:s.backup(d)
def read_routes(m,*,candidate=False):
    http=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
    base=f"http://127.0.0.1:{http.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def get(path,status=200,*,authenticated=True,host=None,as_json=False):
        headers={"Authorization":auth} if authenticated else {}
        if host is not None:headers["Host"]=host
        try:
            with opener.open(urllib.request.Request(base+path,headers=headers),timeout=10) as r:
                if r.status!=status:raise AssertionError((path,r.status,status))
                raw=r.read(8*1024*1024+1);assert len(raw)<=8*1024*1024
                return json.loads(raw) if as_json else None
        except urllib.error.HTTPError as ex:
            if ex.code!=status:raise AssertionError((path,ex.code,status)) from ex
            return None
    try:
        # Legacy auth and local-only checks must behave identically.
        get("/",401,authenticated=False)
        get("/editorial-desk?format=json",401,authenticated=False)
        get("/healthz",403,authenticated=False)
        get("/healthz/editorial-diagnostics",403,authenticated=False)
        health=get("/healthz",authenticated=False,host="127.0.0.1:8788",as_json=True)
        diag=get("/healthz/editorial-diagnostics",authenticated=False,host="127.0.0.1:8788",as_json=True)
        desk=get("/editorial-desk?format=json",as_json=True)
        with m.db() as c:rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
        brief=get("/editorial-brief?"+urllib.parse.urlencode(dict(id="forum:9000",revision=rev,format="json")),as_json=True)
        get("/editorial-desk?unknown=1",400)
        get("/editorial-case-v1-preview",404);get("/editorial-radar-v1-preview",404)
        if candidate:
            get("/editorial-workspace-v1",404)
            get("/editorial-workspace-v1",401,authenticated=False)
            assert not (m.DATA/"workspace-observed-queue-fixture.db").exists()
            assert not (m.DATA/"workspace-review-fixture.db").exists()
        return dict(health={k:health[k] for k in LEGACY_STABLE_HEALTH},desk=desk,brief=brief,
                    diagnostic_keys=sorted(diag),diagnostic_method=diag.get("method"))
    finally:http.shutdown();http.server_close();t.join()

class LegacyRelease(unittest.TestCase):
 def test_historical_git_app_before_after_and_restore_same_fixture(self):
    base=os.environ.get("ARZ_TEST_BASE_APP")
    if not base:self.skipTest("historical Git app not provided")
    self.assertEqual(hashlib.sha256(Path(base).read_bytes()).hexdigest(),BASE_SHA)
    with tempfile.TemporaryDirectory() as td:
      root=Path(td);a=root/"a";b=root/"b";r=root/"r"
      for p in (a,b,r):p.mkdir()
      permitted=dict(os.environ)
      for k in list(permitted):
        if k.startswith("ARZPULSE_"):permitted.pop(k)
      # No provider fetch via this harness; even accidental socket connect
      # outside the dedicated loopback fixture is denied.
      original=socket.socket.connect
      def loopback_only(sock,address):
        if not isinstance(address,tuple) or address[0]!="127.0.0.1":raise AssertionError("external_socket_forbidden")
        return original(sock,address)
      with patch.dict(os.environ,permitted,clear=True),patch.object(socket.socket,"connect",loopback_only):
       old=F["fixture_app"](a,source=base);F["setup"](old,3,10)
       source=old.DATA/"pulse.db";saved=root/"baseline.db";backup(source,saved)
       source_before=snapshot(source);before=read_routes(old);old.c.close()
       self.assertEqual(snapshot(source),source_before)
       for target in (b,r):
        (target/"data").mkdir();backup(saved,target/"data/pulse.db")
        self.assertEqual(snapshot(target/"data/pulse.db"),source_before)
       new=F["fixture_app"](b);new_before=snapshot(new.DATA/"pulse.db");after=read_routes(new,candidate=True);new.c.close()
       self.assertEqual(snapshot(b/"data/pulse.db"),new_before)
       self.assertEqual(before["health"],after["health"])
       self.assertEqual(before["desk"],after["desk"])
       # Three previously implemented additive timeline fields and the per-post
       # conflict marker are permitted, but no legacy field may change.
       projected=copy.deepcopy(after["brief"]);timeline=projected["forum_case_timeline"]
       self.assertEqual(timeline.pop("review_checks"),[])
       self.assertIsNone(timeline.pop("selected_reply_change"))
       self.assertIs(timeline.pop("truncated"),False)
       for post in timeline["posts"]:self.assertIs(post.pop("duration_pair_conflict"),False)
       self.assertEqual(before["brief"],projected)
       self.assertTrue(set(before["diagnostic_keys"])<=set(after["diagnostic_keys"]))
       self.assertEqual(before["diagnostic_method"],after["diagnostic_method"])
       rolled=F["fixture_app"](r,source=base);restored=read_routes(rolled);rolled.c.close()
       self.assertEqual(restored,before)
       restored_rows=snapshot(r/"data/pulse.db")
       self.assertEqual(restored_rows,new_before)
       # fixture_app explicitly re-enables its forum source at startup. Both
       # versions reset exactly that source's mutable scheduling state; preserve
       # every other column/table and the original backup itself.
       self.assertEqual({k:v for k,v in restored_rows.items() if k!="external_sources"},{k:v for k,v in source_before.items() if k!="external_sources"})
       with closing(sqlite3.connect(source)) as c:fields=[row[1] for row in c.execute("PRAGMA table_info(external_sources)")]
       changed=[(a,b) for a,b in zip(source_before["external_sources"],restored_rows["external_sources"]) if a!=b]
       self.assertEqual(len(restored_rows["external_sources"]),len(source_before["external_sources"]))
       self.assertEqual(len(changed),1);prior,current=changed[0]
       self.assertEqual(prior[fields.index("id")],"forum.3630")
       self.assertEqual({fields[i] for i,(a,b) in enumerate(zip(prior,current)) if a!=b},{"status","next_due"})
       self.assertEqual((prior[fields.index("status")],current[fields.index("status")]),("OK","pending"))
       self.assertEqual(snapshot(saved),source_before)
       self.assertEqual(snapshot(source),source_before)
       for f in (source,b/"data/pulse.db",r/"data/pulse.db"):
        with closing(sqlite3.connect(f)) as c:self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")

if __name__=="__main__":unittest.main()
