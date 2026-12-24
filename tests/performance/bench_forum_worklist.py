"""Local actual SQLite worklist timing on synthetic data, not VPS."""
import json,runpy,tempfile,time,statistics,tracemalloc,os,hashlib
from pathlib import Path
from editorial_ui.forum_worklist import read_forum_worklist
from editorial_ui.read import read_workspace
b=runpy.run_path("tests/performance/bench_history.py")
def run():
 with tempfile.TemporaryDirectory() as root:
  m=b["fixture_app"](root);now=b["NOW"]
  try:
   b["setup"](m,220,10)
   with m.db() as c:
    # Vary current phases, no source changes beyond disposable fixture.
    c.execute("UPDATE forum_details SET status='Открыта' WHERE CAST(thread_id AS INTEGER)%5=0")
    c.execute("UPDATE forum_details SET post_id='',phase='posts' WHERE CAST(thread_id AS INTEGER)%7=0")
   old_fn=None
   old_path=os.environ.get("ARZ_TEST_PREVIOUS_READ")
   if old_path:
    old=Path(old_path).read_bytes()
    if hashlib.sha1(b"blob "+str(len(old)).encode()+b"\0"+old).hexdigest()!="1f9550ed29357e330f44fb5b437bbc5adbcebcc3":raise ValueError("unexpected previous Git blob")
    ns={"__name__":"editorial_ui.previous_read_fixture","__package__":"editorial_ui"};exec(compile(old,old_path,"exec"),ns);old_fn=ns["read_workspace"]
   def once(full=False,old=False):
    with m.db() as c:
     c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     return (old_fn if old else read_workspace)(m,c,{"section":"checks"},now)["forum_worklist"] if full else read_forum_worklist(m,c,now)
   warm=once();assert warm["examined"]==200 and warm["scan_limit_reached"]
   direct=[];full=[];previous=[]
   for i in range(7):
    t=time.perf_counter();r=once();direct.append((time.perf_counter()-t)*1000);assert r==warm
    order=(False,True) if i%2==0 else (True,False)
    for is_old in order:
     if is_old and old_fn is None:continue
     t=time.perf_counter();r=once(True,old=is_old);(previous if is_old else full).append((time.perf_counter()-t)*1000);assert r==warm
   tracemalloc.start();once();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
   return dict(mode="synthetic_local",fixture_cases=220,posts_per_case=10,examined=warm["examined"],rows_returned=len(warm["rows"]),direct_median_ms=round(statistics.median(direct),3),direct_p95_ms=round(max(direct),3),full_workspace_median_ms=round(statistics.median(full),3),full_workspace_p95_ms=round(max(full),3),peak_python_bytes=peak,previous_paired_median_ms=round(statistics.median(previous),3) if previous else None,previous_paired_p95_ms=round(max(previous),3) if previous else None,no_production_claim=True)
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
