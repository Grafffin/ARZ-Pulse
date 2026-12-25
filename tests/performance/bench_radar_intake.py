"""Bounded local read benchmark; synthetic data, not VPS measurements."""
import json,runpy,tempfile,time,tracemalloc,statistics
from editorial_ui.radar_intake import read_radar_intake
f=runpy.run_path("tests/test_workspace_radar_intake.py");b=runpy.run_path("tests/performance/bench_history.py")
def run():
 with tempfile.TemporaryDirectory() as root:
  m=b["fixture_app"](root);now=b["NOW"]
  try:
   with m.db() as c:
    for i in range(128):
     peer=-1002000000000-i;name=f"fixture_chan_{i:03}"
     f["source"](m,c,name,peer,now)
     for j in range(12):f["message"](c,peer,j+1,now-(j%10)*20,("Бан" if j%3==0 else "Аукцион "+str(j) if j%3==1 else "Не новость"))
    c.execute("CREATE TABLE radar_events(key TEXT PRIMARY KEY,score INTEGER,category TEXT,summary TEXT,members TEXT,updated INTEGER)")
    for i in range(50):
     ids=[[-1002000000000-(i+j)%128,(j%12)+1] for j in range(40)]
     f["group"](c,str(i),ids,now-1)
   def once():
    with m.db() as c:
     c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     return read_radar_intake(m,c,now)
   warm=once();times=[]
   for _ in range(10):
    t=time.perf_counter();r=once();times.append((time.perf_counter()-t)*1000);assert r==warm
   tracemalloc.start();r=once();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
   assert r["examined"]==1000 and r["examined_limit_reached"] and len(r["rows"])<=100
   return dict(mode="synthetic_local",configured_sources=128,stored_posts=1536,legacy_groups=50,examined=r["examined"],lead_count=r["lead_count"],short_leads=r["short_leads"],observed_topics={x["topic"]:{k:x[k] for k in ("messages","channels","distinct_exact_texts","exact_copy_excess")} for x in r["topic_activity"]["rows"]},median_ms=round(statistics.median(times),3),p95_ms=round(sorted(times)[9],3),peak_python_bytes=peak,no_production_claim=True)
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
