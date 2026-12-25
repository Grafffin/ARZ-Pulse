"""Bounded missing-exact-reference workload, synthetic local DB only."""
import json,runpy,tempfile,time,statistics
from editorial_ui.radar_intake import read_radar_intake
F=runpy.run_path("tests/test_workspace_radar_intake.py")
B=runpy.run_path("tests/performance/bench_history.py")
def run():
 with tempfile.TemporaryDirectory() as root:
  app=B["fixture_app"](root);now=B["NOW"]
  try:
   with app.db() as c:
    for i in range(128):
     peer=-1002000000000-i;F["source"](app,c,f"fixture_chan_{i:03}",peer,now)
     for j in range(12):
      F["message"](c,peer,j+1,now-(j%10)*20,"https://forum.arizona-rp.com/threads/"+str(70000000+(i*12+j)%100)+"/")
   def once():
    with app.workspace_read_db() as c:
     c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     return read_radar_intake(app,c,now)
   warm=once();times=[]
   for _ in range(10):
    t=time.perf_counter();r=once();times.append((time.perf_counter()-t)*1000);assert r==warm
   g=warm["missing_exact_refs"]
   assert warm["examined"]==1000 and g["target_count"]==80 and g["source_sample_limited"] and g["display_limited"] and len(g["rows"])==20
   assert all(not x["case_created"] and not x["event_merge_allowed"] for x in g["rows"])
   return dict(mode="synthetic_observations_actual_local_sqlite",sources=128,stored_posts=1536,examined=1000,known_bounded_missing_targets=g["target_count"],
               displayed=len(g["rows"]),skipped=g["skipped"],median_ms=round(statistics.median(times),3),max_ms=round(max(times),3),external_calls=0,publication_ready=False,real_vps_measurement=False)
  finally:app.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
