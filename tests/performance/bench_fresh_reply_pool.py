"""Bounded recent observation pool from actual synthetic SQLite history."""
import json,runpy,tempfile,time,statistics
from quality.observed_ranking import read_observed_ranking,EDIT_OBSERVATION_SCAN
F=runpy.run_path("tests/performance/bench_history.py")
def run():
 with tempfile.TemporaryDirectory() as td:
  m=F["fixture_app"](td);now=F["NOW"];count=250
  try:
   F["setup"](m,count,10);tid="9025";pid="912509";key="forum:"+tid
   text="Наказание снято.";data=dict(text_content=text,html_content="<p>"+text+"</p>",create_date=now-991)
   with m.db() as c:
    token=m.knowledge_forum_ingest(c,"forum_thread",tid,pid,1,"reply_statement",data,now+1)
    m.forum_case_reply_store(c,token,data,"same","same_label",now+1);m.editorial_mark_post(c,"forum_thread",tid,now+1)
   end=now+1
   for _ in range(12):
    m.editorial_reconcile(end)
    with m.db() as c:
     if not c.execute("SELECT 1 FROM editorial_dirty WHERE event_id=?",(key,)).fetchone():break
   with m.db() as c:
    c.execute("UPDATE editorial_events SET updated=? WHERE event_id=?",(end-8*86400,key))
    c.execute("UPDATE forum_details SET updated=? WHERE thread_id=?",(end-8*86400,tid))
    rows=c.execute("SELECT count(*) FROM knowledge_forum_observations").fetchone()[0]
   elapsed=[]
   for _ in range(7):
    with m.workspace_read_db() as c:
     m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     t=time.perf_counter();v=read_observed_ranking(m,c,end,include_pool=True);elapsed.append((time.perf_counter()-t)*1000)
     found=next((x for x in v["top"] if x["event_id"]==key),None)
     assert found and found["priority"]=="correction_review" and v["pool_limited"]["edit_observation_scan"]
   return dict(mode="synthetic_local_actual_ingest",retained_observations=rows,observation_scan_limit=EDIT_OBSERVATION_SCAN,
     cap_explicit=v["pool_limited"]["edit_observation_scan"],old_listing_outside_window=True,fresh_exact_semantic_change_selected=True,
     candidate_pool=v["candidate_pool"],qualified=v["qualified"],top_count=len(v["top"]),median_selection_ms=round(statistics.median(elapsed),3),
     max_selection_ms=round(max(elapsed),3),repeats=len(elapsed),external_calls=0,real_vps_measurement=False,publication_ready=False)
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
