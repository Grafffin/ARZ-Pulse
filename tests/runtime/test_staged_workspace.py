"""P60 isolated candidate acceptance: start actual staged app on fixture DB.
No real dependencies/services started, no production data, no fetch, $0.
The Python subprocess imports runtime packages only from the staged tree.
"""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from ops.build_local_candidate import build,stage
HARNESS=r'''
import base64,json,os,runpy,threading,urllib.request,urllib.error,urllib.parse
from pathlib import Path
from unittest.mock import patch
from editorial_ui import workspace,review_targets,radar_reference_activity
from cases.brief import observed_drafts,observed_context
from cases.research import observed_plan
from radar_v1 import rules
root=Path.cwd().resolve()
for mod in (workspace,review_targets,radar_reference_activity,observed_drafts,observed_context,observed_plan,rules):
 assert Path(mod.__file__).resolve().is_relative_to(root),(mod.__name__,mod.__file__)
F=runpy.run_path(os.environ.pop("FIXTURE_HARNESS"));fixture=Path(os.environ.pop("FIXTURE_DATA"))
m=F["fixture_app"](fixture,source=root/"app.py");F["setup"](m,2,10)
assert (fixture/"app.py").read_bytes()==(root/"app.py").read_bytes()
with m.db() as c:
 rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0]
 before=tuple(c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("external_entries","editorial_events","knowledge_forum_observations","forum_details"))
server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
def request(path,status=200,body=None,authenticated=True):
 try:
  with urllib.request.urlopen(urllib.request.Request(base+path,data=body,headers={"Authorization":auth} if authenticated else {}),timeout=10) as r:
   assert r.status==status
   return r.read().decode()
 except urllib.error.HTTPError as ex:assert ex.code==status,(ex.code,status)
try:
 request("/editorial-workspace-v1",401,authenticated=False)
 request("/editorial-workspace-v1",404)
 with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
  q="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id="forum:9000",revision=rev,entry="radar"))
  data=json.loads(request(q+"&format=json"))
  assert data["card"]["event_id"]=="forum:9000" and data["draft"]["sentences"] and data["research_plan"]["tasks"]
  assert not data["publication_ready"] and not data["draft"]["publication_ready"]
  assert "Сохранить заметку" in request(q)
  fields=dict(csrf=m.CSRF,id="forum:9000",revision=rev,projection=data["dependencies"]["projection_token"],seq=0,action="note",text="staged fixture note",entry="radar")
  assert "staged fixture note" in request("/editorial-workspace-review",body=urllib.parse.urlencode(fields).encode())
  radar=json.loads(request("/editorial-workspace-v1?section=radar&format=json"))["intake"]
  assert radar["reference_activity"]["groups"]==[] and not radar["available"]
  request("/editorial-workspace-queue",404,body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="tick")).encode())
  with patch.dict(os.environ,{"ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
   fields=dict(csrf=m.CSRF,action="enqueue",id="forum:9000",revision=rev,projection=data["dependencies"]["projection_token"],plan_digest=data["research_plan"]["digest"],generation=0)
   assert "Локальная очередь расследований" in request("/editorial-workspace-queue",body=urllib.parse.urlencode(fields).encode())
   assert "Локальная очередь расследований" in request("/editorial-workspace-queue",body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="tick")).encode())
   qview=json.loads(request("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
   assert qview["cases"][0]["source_check"]=="current"
   assert any(j["state"]=="done" and j["operation"]=="revalidate_case_projection" for j in qview["cases"][0]["jobs"])
   assert "Последний локальный цикл" in request("/editorial-workspace-queue",body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode())
   cycle=json.loads(request("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]["last_cycle"]["summary"]
   assert cycle["admitted"]==1 and cycle["external_calls"]==0 and not cycle["publication_ready"]
   analytics=json.loads(request("/editorial-workspace-v1?section=analytics&format=json"))["observed_analytics"]
   assert analytics["mode"]=="local_fixture_snapshot" and analytics["investigations"]["recorded_case_count"]==2
   assert analytics["investigations"]["current_completed_local_jobs"]==2 and analytics["cost"]["live_24h_usd"] is None
   assert not analytics["live_accuracy_known"] and not analytics["publication_ready"]
 with m.db() as c:
  after=tuple(c.execute("SELECT count(*) FROM "+name).fetchone()[0] for name in ("external_entries","editorial_events","knowledge_forum_observations","forum_details"))
  assert before==after and c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
 assert (m.DATA/"workspace-review-fixture.db").exists()
 print(json.dumps(dict(staged_imports=True,default_off=True,authenticated_actual_http=True,fixture_notes_only=True,main_counts_unchanged=True,integrity="ok",publication_ready=False)))
finally:server.shutdown();server.server_close();t.join();m.c.close()
'''
class StagedWorkspace(unittest.TestCase):
 def test_candidate_actual_staged_http(self):
  with tempfile.TemporaryDirectory() as root:
   root=Path(root);archive=root/"candidate.zip";dest=root/"stage";fixture=root/"fixture";fixture.mkdir()
   build(".", "research/local-release-manifest.json", archive);stage(archive,dest)
   env=dict(os.environ)
   for key in list(env):
    if key.startswith(("ARZPULSE_","PYTHONPATH","PYTHONHOME")):env.pop(key,None)
   env.update(PYTHONPATH=str(dest),FIXTURE_HARNESS=str(Path("tests/performance/bench_history.py").resolve()),FIXTURE_DATA=str(fixture))
   proc=subprocess.run([sys.executable,"-c",HARNESS],cwd=dest,env=env,capture_output=True,text=True,timeout=45)
   self.assertEqual(proc.returncode,0,proc.stderr[-4000:])
   report=json.loads(proc.stdout.strip().splitlines()[-1])
   self.assertTrue(report["staged_imports"]);self.assertTrue(report["main_counts_unchanged"]);self.assertFalse(report["publication_ready"])
if __name__=="__main__":unittest.main()
