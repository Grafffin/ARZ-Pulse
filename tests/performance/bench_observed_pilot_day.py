"""Simulated 24 h on the actual local observed-queue implementation.
No provider transport, no production data, no scheduling or publication.
"""
import json,runpy,time,statistics
from collections import Counter
from cases.research.observed_queue import ObservedQueue,QueueLimit
from cases.research.observed_pilot import pilot_cycle
T=runpy.run_path("tests/test_workspace_observed_pilot.py")["Pilot"]

def run():
 x=T("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();base=x.now;times=[];admissions=Counter();workers=Counter();refresh=Counter();checkpoints=[]
  for i in range(288):
   now=base+i*300
   # Explicit clean reconnect of queue object every hour, not a new DB.
   if i%12==0:q=ObservedQueue(x.path)
   start=time.perf_counter()
   r=pilot_cycle(q,x.discover,x.read,lambda:now,worker_limit=5,read_admission=x.admission)
   times.append((time.perf_counter()-start)*1000)
   admissions.update(r["admission_states"]);workers.update(r["worker_states"]);refresh.update(r["refresh_states"])
   assert r["external_calls"]==0 and not r["publication_ready"]
   if i in (0,6,71,143,215,287):
    cs=q.cases(50);jobs=[row for case in cs for row in q.rows(case["case_key"])]
    assert len({j["id"] for j in jobs})==len(jobs)
    assert all(j["result"] is None for j in jobs if j["state"]=="superseded")
    checkpoints.append(dict(cycle=i+1,cases=len(cs),case_states=dict(Counter(c["state"] for c in cs)),job_states=dict(Counter(j["state"] for j in jobs))))
  assert before==x.counts()
  cs=q.cases(50);alljobs=[row for case in cs for row in q.rows(case["case_key"])]
  assert len({j["id"] for j in alljobs})==len(alljobs)
  caps=q.capacity()
  assert caps["cycles"]["count"]==288 and not caps["cycles"]["full"]
  assert not any(caps[k]["full"] for k in caps)
  # On a simulated full cycle journal, do not discover or mutate anything.
  from unittest.mock import patch
  prior=q.last_cycle();prior_cases=q.cases(50)
  with patch("cases.research.observed_queue.MAX_CYCLES",288):
   try:pilot_cycle(q,lambda *a: (_ for _ in ()).throw(AssertionError("discovery after capacity")),x.read,lambda:base+86400,read_admission=x.admission)
   except QueueLimit:pass
   else:raise AssertionError("cycle limit not enforced")
  assert q.last_cycle()==prior and q.cases(50)==prior_cases
  return dict(mode="synthetic_observations_actual_local_sqlite",window_seconds=86400,interval_seconds=300,cycles=288,
              reconnects=24,source_counts_unchanged=True,admissions=dict(admissions),workers=dict(workers),refresh=dict(refresh),
              checkpoints=checkpoints,final_capacity=caps,median_cycle_ms=round(statistics.median(times),3),
              p95_cycle_ms=round(sorted(times)[int(len(times)*.95)-1],3),max_cycle_ms=round(max(times),3),
              final_db_bytes=x.path.stat().st_size,cycle_limit_no_mutation=True,duplicate_job_ids=0,external_calls=0,
              publication_ready=False,real_vps_measurement=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
