"""Actual local synthetic adjacent windows, same underlying SQLite snapshot."""
import json,runpy,tempfile,time,statistics,tracemalloc
from editorial_ui.radar_intake import read_radar_intake
F=runpy.run_path("tests/test_workspace_radar_intake.py")
B=runpy.run_path("tests/performance/bench_history.py")
def run(posts_per_channel):
 with tempfile.TemporaryDirectory() as root:
  app=B["fixture_app"](root);now=B["NOW"]
  try:
   with app.db() as c:
    for i in range(128):
     peer=-1002000000000-i;F["source"](app,c,f"fixture_chan_{i:03}",peer,now)
     for j in range(posts_per_channel):
      text="Бан" if j%2==0 else "Аукцион "+str(j)
      F["message"](c,peer,j+1,now-(j%10)*20,text)
      F["message"](c,peer,100+j,now-900-(j%10)*20,text)
   def once(compare):
    t=time.perf_counter()
    with app.workspace_read_db() as c:
     c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     r=read_radar_intake(app,c,now,compare=compare)
    return r,(time.perf_counter()-t)*1000
   baseline,_=once(False);first,_=once(True);a=[];b=[]
   for i in range(8):
    for mode in (bool(i%2),not bool(i%2)):
     r,ms=once(mode);assert r==(first if mode else baseline)
     (b if mode else a).append(ms)
   v=first["topic_comparison"];expected=min(128*posts_per_channel,1000);cap=128*posts_per_channel>1000
   assert v["current"]["inspected"]==expected and v["previous"]["inspected"]==expected
   assert v["local_count_difference_available"] is not cap and all(x["delta_observed_messages"]==(None if cap else 0) for x in v["rows"])
   assert baseline["rows"]==first["rows"] and baseline["topic_activity"]==first["topic_activity"]
   tracemalloc.start();once(True);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
   return dict(mode="synthetic_observations_actual_local_sqlite",sources=128,posts_per_window=128*posts_per_channel,inspected_per_window=expected,
               capped=cap,comparison_available=v["local_count_difference_available"],reasons=v["reasons"],topic_count=len(v["rows"]),
               baseline_current_only_median_ms=round(statistics.median(a),3),comparison_median_ms=round(statistics.median(b),3),
               comparison_max_ms=round(max(b),3),peak_python_bytes=peak,current_rows_unchanged=True,external_calls=0,real_vps_measurement=False)
  finally:app.c.close()
if __name__=="__main__":print(json.dumps([run(6),run(12)],ensure_ascii=False,indent=2))
