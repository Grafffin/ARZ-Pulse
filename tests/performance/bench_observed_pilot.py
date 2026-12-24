"""Local actual fixture end-to-end admission and worker cycle benchmark."""
import json,runpy,time,statistics
from cases.research.observed_queue import ObservedQueue
from cases.research.observed_pilot import pilot_cycle
T=runpy.run_path("tests/test_workspace_observed_pilot.py")["Pilot"]
def run():
 x=T("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();q=ObservedQueue(x.path);cycles=[];times=[]
  for _ in range(7):
   t=time.perf_counter();r=pilot_cycle(q,x.discover,x.read,lambda:x.now,worker_limit=5,read_admission=x.admission);times.append((time.perf_counter()-t)*1000);cycles.append(r)
  cases=q.cases(50);jobs=[row for c in cases for row in q.rows(c["case_key"])]
  done=[j for j in jobs if j["state"]=="done"];assert len(cases)==28 and len(done)==28
  assert len({j["id"] for j in done})==28 and sum(c["admitted"] for c in cycles)==28
  assert all(r["external_calls"]==0 and not r["publication_ready"] for r in cycles)
  assert cycles[-1]["admitted"]==0 and cycles[-1]["worker_states"]=={"idle":1}
  assert before==x.counts()
  return dict(mode="synthetic_ingest_actual_local_sqlite",case_count=len(cases),cycles=len(cycles),
              admissions_per_cycle=[r["admitted"] for r in cycles],local_completed_per_cycle=[r["worker_states"].get("done",0) for r in cycles],
              complete_unique=len(done),duplicates=0,blocked_jobs=sum(j["state"]=="blocked" for j in jobs),
              median_cycle_ms=round(statistics.median(times),3),p95_cycle_ms=round(max(times),3),
              main_source_counts_unchanged=True,external_calls=0,publication_ready=False,real_vps_measurement=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
