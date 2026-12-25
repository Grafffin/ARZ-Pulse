"""Actual fixture pilot with one separate local citation scan per cycle.

Simulated clock and static synthetic source rows, not continuous live coverage.
"""
import json,runpy,statistics,time
from collections import Counter
import sqlite3
from cases.research.observed_queue import ObservedQueue
from cases.research.reference_research_queue import ReferenceResearchQueue,work_reference_once
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_basis import read_current_basis
from cases.brief.observed_public_references import read_case_public_references
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

def run():
 x=P["Pilot"]("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();base=x.now;times=[];ref_times=[];refs=Counter();admissions=Counter();workers=Counter();refresh=Counter()
  def observation(key,now):
   with x.m.workspace_read_db() as c:
    x.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    b=read_current_basis(x.m,c,key,now)
    return (b,read_case_public_references(x.m,c,b["card"],b["dependencies"],now)) if b else (None,None)
  for i in range(288):
   now=base+i*300
   if i%12==0:q=ObservedQueue(x.path);rq=ReferenceResearchQueue(q)
   def reference_worker():
    t=time.perf_counter();result=work_reference_once(rq,observation,x.read,lambda:now);ref_times.append((time.perf_counter()-t)*1000);return result
   t=time.perf_counter();r=pilot_cycle(q,x.discover,x.read,lambda:now,worker_limit=5,read_admission=x.admission,reference_worker=reference_worker);times.append((time.perf_counter()-t)*1000)
   assert r["external_calls"]==0 and not r["publication_ready"];refs[r["reference_scan_state"]]+=1;admissions.update(r["admission_states"]);workers.update(r["worker_states"]);refresh.update(r["refresh_states"])
  assert before==x.counts();cases=q.cases(50);jobs=[row for c in cases for row in q.rows(c["case_key"])]
  assert len(cases)==28 and len({j["id"] for j in jobs})==len(jobs) and len([j for j in jobs if j["state"]=="done"])==28
  with sqlite3.connect(x.path) as c:
   n,distinct=c.execute("SELECT count(*),count(DISTINCT case_key) FROM observed_reference_runs").fetchone()
   coverage=c.execute("SELECT min(n),max(n) FROM (SELECT count(*) n FROM observed_reference_runs GROUP BY case_key)").fetchone()
   duplicate_starts=c.execute("SELECT count(*) FROM (SELECT case_key,generation,started,count(*) n FROM observed_reference_runs GROUP BY case_key,generation,started HAVING n>1)").fetchone()[0]
   count_with_result=c.execute("SELECT count(*) FROM observed_reference_runs WHERE result IS NOT NULL").fetchone()[0]
  diag=rq.diagnostics(base+86400)
  assert n<=288 and distinct==28 and duplicate_starts==0 and diag["active_generation_with_recorded_scan"]==28
  assert refs.get("failed",0)==0 and refs.get("local_unavailable",0)==0 and count_with_result==n
  return dict(mode="synthetic_observations_actual_local_sqlite",window_seconds=86400,interval_seconds=300,cycles=288,reconnects=24,
              admissions=dict(admissions),main_worker_states=dict(workers),main_refresh_states=dict(refresh),reference_scan_states=dict(refs),
              reference_attempts=n,distinct_cases_with_reference_attempt=distinct,attempts_per_case_min=coverage[0],attempts_per_case_max=coverage[1],duplicate_starts=duplicate_starts,
              valid_observation_rows=count_with_result,main_case_count=28,main_done_jobs=28,main_blocked_jobs=sum(j["state"]=="blocked" for j in jobs),
              median_cycle_ms=round(statistics.median(times),3),p95_cycle_ms=round(sorted(times)[int(len(times)*.95)-1],3),
              median_reference_step_ms=round(statistics.median(ref_times),3),p95_reference_step_ms=round(sorted(ref_times)[int(len(ref_times)*.95)-1],3),
              final_db_bytes=x.path.stat().st_size,reference_diagnostics=diag,source_counts_unchanged=True,external_calls=0,publication_ready=False,real_vps_measurement=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
