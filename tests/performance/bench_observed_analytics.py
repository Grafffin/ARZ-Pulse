"""P56 local operational measurement; bounded synthetic-ingest fixture only."""
import json,runpy,statistics,time
from cases.research.observed_queue import ObservedQueue
from cases.research.observed_pilot import pilot_cycle
from quality.observed_analytics import read_observed_analytics
P=runpy.run_path("tests/test_workspace_observed_pilot.py")
S=runpy.run_path("tests/test_workspace_radar_intake.py")
def run():
 x=P["Pilot"]("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  m=x.m;now=x.now;q=ObservedQueue(x.path)
  for _ in range(7):pilot_cycle(q,x.discover,x.read,lambda:now,worker_limit=5,read_admission=x.admission)
  # Saturate the bounded radar input independently of queue work.
  with m.db() as c:
   for i in range(1200):
    body=("Бан" if i%3==0 else P["TARGET"] if i%3==1 else "Куплю предмет, цена 10")
    S["message"](c,P["PEER"],1000+i,now-(i%10),body)
  def one(new):
   t=time.perf_counter()
   with m.workspace_read_db() as c:
    m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    v=read_observed_analytics(m,c,now,x.path,True) if new else m.editorial_newsdesk_read(c,now)
   return v,(time.perf_counter()-t)*1000
  baseline,_=one(False);first,_=one(True);old=[];new=[]
  before=q.analytics_snapshot([],20);main=x.counts()
  for i in range(8):
   for mode in (bool(i%2),not bool(i%2)):
    v,ms=one(mode);assert v==(first if mode else baseline)
    (new if mode else old).append(ms)
  assert q.analytics_snapshot([],20)==before and x.counts()==main
  r=first["radar"];s=first["ranking"];i=first["investigations"]
  assert r["inspected_messages"]==1000 and r["bounded_scan"] and i["current_case_sample"]["sampled"]==20
  return dict(mode="synthetic_ingest_actual_local_sqlite",radar_inspected=r["inspected_messages"],radar_admitted=r["admitted_pointers"],radar_displayed=r["displayed_pointer_count"],displayed_exact=r["displayed_exact_reference_messages"],
              ranking_pool=s["candidate_pool"],qualified=s["qualified"],top=s["top_count"],recorded_queue_cases=i["recorded_case_count"],queue_sample=i["current_case_sample"]["sampled"],current_local_done=i["current_completed_local_jobs"],matched_selection=i["selected_case_queue_match"]["states"].get("current_exact_match",0),
              old_desk_median_ms=round(statistics.median(old),3),observed_analytics_median_ms=round(statistics.median(new),3),observed_analytics_max_ms=round(max(new),3),
              repeats_each=8,new_includes_old_desk=True,workloads_differ=True,main_and_queue_unchanged=True,external_calls=0,live_precision_known=False,publication_ready=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
