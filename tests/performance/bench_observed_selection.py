"""Paired local old desk / new read-only ranking, same fixture snapshots.
Different bounded pools and workloads; timing and composition, not accuracy.
"""
import json,runpy,tempfile,time,statistics
from quality.observed_ranking import read_observed_ranking
T=runpy.run_path("tests/test_workspace_observed_selection.py")["ObservedSelection"]
F=runpy.run_path("tests/performance/bench_history.py")
def measure(m,now,repeats=8):
 def one(new):
  t=time.perf_counter()
  with m.workspace_read_db() as c:
   m.workspace_read_yt_attach(c)
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   v=read_observed_ranking(m,c,now) if new else m.editorial_newsdesk_read(c,now)
  return v,(time.perf_counter()-t)*1000
 a,_=one(False);b,_=one(True);old=[];new=[]
 for i in range(repeats):
  for mode in (bool(i%2),not bool(i%2)):
   v,ms=one(mode);assert v==(b if mode else a)
   (new if mode else old).append(ms)
 return dict(old_visible_rows=sum(len(a[k]) for k in ("primary","research")),new_pool=b["candidate_pool"],new_qualified=b["qualified"],
             new_top=len(b["top"]),common_current_versions=b["legacy_common_count"],new_only_top=len(b["new_only_top"]),
             new_corrections=b["selected_corrections"],old_correction_position=[dict(lane=x["lane"],position=x["position"]) for x in b["legacy_visible"] if any(r["event_id"]==x["event_id"] and r["revision"]==x["revision"] and r["priority"]=="correction_review" for r in b["top"])],
             new_correction_position=[i for i,r in enumerate(b["top"],1) if r["priority"]=="correction_review"],
             new_kinds=[r["kind"] for r in b["top"]],pool_limited=b["pool_limited"],old_median_ms=round(statistics.median(old),3),new_median_ms=round(statistics.median(new),3),
             runs_each=repeats,same_db_snapshot=True,new_includes_old_desk=True,accuracy_claim=False,production_selection_changed=False)
def run():
 x=T("test_rare_edit_and_genre_diversity");x.setUp()
 try:first=measure(x.m,x.now)
 finally:x.tearDown()
 with tempfile.TemporaryDirectory() as root:
  m=F["fixture_app"](root);F["setup"](m,220,10)
  try:second=measure(m,F["NOW"])
  finally:m.c.close()
 return dict(mode="synthetic_ingest_actual_local_sqlite",mixed_28=first,homogeneous_220=second,publication_ready=False,model_used=False,real_vps_measurement=False)
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
