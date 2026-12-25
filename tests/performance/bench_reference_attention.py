"""Actual local exact reference selection; no external competitor data."""
import json,runpy,statistics,time
from quality.observed_ranking import read_observed_ranking
from editorial_ui.radar_intake import read_radar_intake
R=runpy.run_path("tests/test_workspace_reference_attention.py")
F=R["F"]
def run(posts_per_channel):
 t=R["ReferenceAttention"]("test_exact_citation_admits_case_outside_regular_pool");t.setUp()
 try:
  m=t.m;now=t.now;base,_=t.read();known={r["event_id"] for r in base["internal_qualified_pool"]}
  missing=next("forum:"+str(i) for i in range(9039,8999,-1) if "forum:"+str(i) not in known)
  with m.db() as c:
   for i in range(128):
    peer=-1002000000000-i;F["source"](m,c,f"fixture_chan_{i:03}",peer,now)
    for j in range(posts_per_channel):
     body=R["native"]("forum:9000")
     # One quieter reference survives the full bounded sample but not top 100.
     if i==127 and j==0:body=R["native"](missing);stamp=now-500
     else:stamp=now if i<40 else now-700
     F["message"](c,peer,j+1,stamp,body)
  def one(new):
   start=time.perf_counter()
   with m.workspace_read_db() as c:
    m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    intake=read_radar_intake(m,c,now)
    if not new:intake=dict(intake,case_reference_activity=None)
    rank=read_observed_ranking(m,c,now,include_pool=True,intake=intake)
   return rank,intake,1000*(time.perf_counter()-start)
  before,_,_=one(False);after,intake,_=one(True);a=[];b=[]
  for i in range(8):
   for mode in (bool(i%2),not bool(i%2)):
    r,_,ms=one(mode);assert r==(after if mode else before);(b if mode else a).append(ms)
  v=after["reference_attention"];cap=128*posts_per_channel>1000
  assert intake["examined_limit_reached"]==cap
  activity=intake["case_reference_activity"]
  assert missing in {g["case_key"] for g in activity["rows"]} and missing not in {r["event_id"] for r in before["internal_qualified_pool"]}
  assert missing in {r["event_id"] for r in after["internal_qualified_pool"]}
  assert all(r["H"] is None and not r["confirmed_event"] for r in after["internal_qualified_pool"])
  if cap:assert v["tie_break_eligible"]==0
  return dict(mode="synthetic_observations_actual_local_sqlite",sources=128,stored_posts=128*posts_per_channel,inspected=intake["examined"],cap=cap,
              prior_pool=before["candidate_pool"],new_pool=after["candidate_pool"],qualified_before=before["qualified"],qualified_after=after["qualified"],
              cited_case_count=activity["case_count"],cited_case_outside_prior_pool_added=True,tie_break_eligible=v["tie_break_eligible"],
              baseline_median_ms=round(statistics.median(a),3),new_median_ms=round(statistics.median(b),3),new_max_ms=round(max(b),3),external_calls=0,live_accuracy_known=False)
 finally:t.tearDown()
if __name__=="__main__":print(json.dumps([run(3),run(12)],ensure_ascii=False,indent=2))
