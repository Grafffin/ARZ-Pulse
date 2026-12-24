"""Paired overhead of current-reference recurrence on synthetic local DB.
Baseline omits only recurrence; both retain same pointer admission and evidence.
"""
import json,runpy,tempfile,time,statistics
from unittest.mock import patch
from editorial_ui.radar_intake import read_radar_intake
F=runpy.run_path("tests/test_workspace_radar_intake.py")
B=runpy.run_path("tests/performance/bench_history.py")
def run():
 with tempfile.TemporaryDirectory() as root:
  m=B["fixture_app"](root);now=B["NOW"]
  try:
   B["setup"](m,2,10)
   with m.db() as c:
    for i in range(128):
     peer=-1002000000000-i
     F["source"](m,c,f"fixture_chan_{i:03}",peer,now)
     for j in range(12):
      text="https://forum.arizona-rp.com/threads/9000/post-910009" if j%3!=0 else "https://forum.arizona-rp.com/threads/999999999/"
      F["message"](c,peer,j+1,now-(j%10)*70,text)
   def once():
    with m.db() as c:
     c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     return read_radar_intake(m,c,now)
   warm=once();group=warm["reference_activity"]["groups"][0]
   assert warm["examined"]==1000 and group["message_count"]>500 and group["channel_count"]==128
   expected={k:v for k,v in warm.items() if k!="reference_activity"}
   baseline=[];candidate=[]
   for i in range(8):
    for enable in (bool(i%2),not bool(i%2)):
     if enable:
      t=time.perf_counter();v=once();candidate.append((time.perf_counter()-t)*1000);assert v==warm
     else:
      with patch("editorial_ui.radar_intake.activity",lambda *a,**kw:None):
       t=time.perf_counter();v=once();baseline.append((time.perf_counter()-t)*1000)
      assert {k:v for k,v in v.items() if k!="reference_activity"}==expected
   return dict(mode="synthetic_local_read",stored_posts=1536,examined=1000,channels=128,group_messages=group["message_count"],group_channels=group["channel_count"],same_admission=True,old_median_ms=round(statistics.median(baseline),3),new_median_ms=round(statistics.median(candidate),3),runs_each=8,publication_ready=False,proof_count=None,real_vps_measurement=False)
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
