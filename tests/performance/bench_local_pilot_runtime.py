"""Simulated day through exact guarded HTTP/runtime adapter, no timer or network."""
import json,os,runpy,statistics,time
from collections import Counter
from unittest.mock import patch
from cases.research.local_pilot_runtime import run_local_pilot_cycle,FLAG
from cases.research.observed_queue import ObservedQueue
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

def run():
 x=P["Pilot"]("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();base=x.now;times=[];skips=[];counts=Counter();scans=Counter()
  with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":FLAG,"ARZPULSE_OBSERVED_QUEUE_PREVIEW":FLAG}):
   for i in range(288):
    now=base+i*300
    def cycle(stamp):return run_local_pilot_cycle(x.m,x.m.workspace_read_db,x.m.workspace_read_yt_attach,x.path,lambda:stamp,minimum_interval=300)
    t=time.perf_counter();a=cycle(now);times.append((time.perf_counter()-t)*1000)
    assert a["state"]=="completed" and not a["publication_ready"] and a["external_calls"]==0
    counts.update(a["summary"]["worker_states"]);scans[a["summary"]["reference_scan_state"]]+=1
    t=time.perf_counter();b=cycle(now+1);skips.append((time.perf_counter()-t)*1000);assert b["state"]=="not_due" and b["summary"] is None
  q=ObservedQueue(x.path,initialize=False);assert q.capacity()["cycles"]["count"]==288 and counts["done"]==28 and scans["observed"]==288
  assert before==x.counts()
  return dict(mode="synthetic_observations_exact_guarded_runtime",scheduled_due_cycles=288,not_due_checks=288,recorded_cycles=288,
       main_worker_states=dict(counts),reference_scan_states=dict(scans),median_cycle_ms=round(statistics.median(times),3),
       p95_cycle_ms=round(sorted(times)[int(len(times)*.95)-1],3),median_not_due_ms=round(statistics.median(skips),3),
       p95_not_due_ms=round(sorted(skips)[int(len(skips)*.95)-1],3),source_counts_unchanged=True,external_calls=0,
       publication_ready=False,background_timer_enabled=False,real_vps_measurement=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
