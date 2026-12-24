"""P27/P29 local actual fixture queue drain and source invalidation.

100 distinct synthetic forum topics, two workers, restart-safe local reads.
This is not live throughput or a measure of provider limits.
"""
import concurrent.futures,json,runpy,tempfile,time,statistics
from cases.research.observed_basis import read_current_basis
from cases.research.observed_queue import ObservedQueue,work_one,refresh_cases
F=runpy.run_path("tests/performance/bench_history.py")
def run():
 with tempfile.TemporaryDirectory() as root:
  m=F["fixture_app"](root);now=F["NOW"];F["setup"](m,100,10)
  # The existing reconciliation is deliberately batch limited. Drain only
  # this disposable fixture's existing dirty records before measuring.
  for _ in range(10):
   with m.db() as c:pending=c.execute("SELECT count(*) FROM editorial_dirty").fetchone()[0]
   if not pending:break
   m.editorial_reconcile(now)
  with m.db() as c:assert c.execute("SELECT count(*) FROM editorial_dirty").fetchone()[0]==0

  try:
   keys=["forum:"+str(9000+i) for i in range(100)];q=ObservedQueue(m.DATA/"workspace-observed-queue-fixture.db")
   def read(key,stamp):
    with m.db() as c:
     c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     return read_current_basis(m,c,key,stamp)
   t0=time.perf_counter()
   for key in keys:
    b=read(key,now);assert b and q.sync(b,now,0)["state"]=="queued"
   submit_ms=(time.perf_counter()-t0)*1000
   jobs=sum(len(q.rows(k)) for k in keys)
   def worker():
    instance=ObservedQueue(q.path,initialize=False);times=[];count=0
    while True:
     t=time.perf_counter();r=work_one(instance,read,lambda:now);ms=(time.perf_counter()-t)*1000
     if r["state"]=="idle":break
     assert r["state"]=="done" and r["external_calls"]==0,r
     times.append(ms);count+=1
    return count,times
   t0=time.perf_counter()
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda _:worker(),range(2)))
   drain_ms=(time.perf_counter()-t0)*1000
   all_rows=[row for key in keys for row in q.rows(key)]
   completed=[x for x in all_rows if x["state"]=="done"]
   assert len(completed)==100 and len({x["id"] for x in completed})==100 and all(x["attempts"]==1 for x in completed)
   assert work_one(q,read,lambda:now)["state"]=="idle"
   times=sorted([t for _,ts in results for t in ts]);assert len(times)==100
   with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
   t0=time.perf_counter();refresh=[]
   for _ in range(5):refresh.append(refresh_cases(q,read,lambda:now+1,limit=20)["counts"])
   invalidate_ms=(time.perf_counter()-t0)*1000
   assert all(q.current(k)["state"]=="unavailable" for k in keys)
   assert all(x["state"]=="superseded" and x["result"] is None for k in keys for x in q.rows(k))
   assert sum(x.get("source_unavailable",0) for x in refresh)==100
   return dict(mode="synthetic_ingest_actual_local_sqlite",case_count=100,queued_jobs=100,blocked_jobs=jobs-100,
               completed_unique=100,duplicate_results=0,workers=2,worker_completed_counts=[n for n,_ in results],
               submit_total_ms=round(submit_ms,3),drain_total_ms=round(drain_ms,3),
               p50_local_job_ms=round(statistics.median(times),3),p95_local_job_ms=round(times[94],3),
               source_invalidated_cases=100,superseded_jobs=jobs,retained_stale_results=0,refresh_total_ms=round(invalidate_ms,3),
               external_calls=0,production_data=False,publication_ready=False)
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
