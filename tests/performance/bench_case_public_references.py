"""Case card response with and without new read-only citation context.
Already-ingested synthetic metadata; no remote reads.
"""
import json,runpy,statistics,time,tracemalloc
from unittest.mock import patch
from editorial_ui.read import read_workspace
S=runpy.run_path("tests/test_workspace_observed_selection.py")
F=runpy.run_path("tests/test_workspace_radar_intake.py")
def run():
 x=S["ObservedSelection"]("test_rare_edit_and_genre_diversity");x.setUp()
 try:
  m=x.m;now=x.now;target="https://forum.arizona-rp.com/threads/9025/post-912509"
  with m.db() as c:
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9025'").fetchone()[0]
   for i in range(128):
    peer=-1002000000000-i;F["source"](m,c,f"fixture_chan_{i:03}",peer,now)
    for j in range(40):
     text=target if j>=38 else "https://forum.arizona-rp.com/threads/9025/" if j==37 else "Наблюдение"
     F["message"](c,peer,j+1,now-(40-j),text)
  params=dict(id="forum:9025",revision=str(rev),entry="radar",lane="all")
  def one(new):
   t=time.perf_counter()
   with m.workspace_read_db() as c:
    m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    if new:r=read_workspace(m,c,params,now)
    else:
     with patch("cases.brief.observed_public_references.read_case_public_references",return_value=None):r=read_workspace(m,c,params,now)
   return r,(time.perf_counter()-t)*1000
  baseline,_=one(False);first,_=one(True);old=[];new=[]
  for i in range(8):
   for mode in (bool(i%2),not bool(i%2)):
    r,ms=one(mode);assert r==(first if mode else baseline);(new if mode else old).append(ms)
  v=first["case_public_references"]
  assert baseline["dependencies"]==first["dependencies"] and baseline["research_plan"]==first["research_plan"] and baseline["draft"]==first["draft"]
  assert v["inspected_rows"]==4000 and v["matching_messages"]==384 and v["exact_source_messages"]==256 and v["thread_only_messages"]==128 and v["channels_with_pointers"]==128
  assert len(v["rows"])==20 and v["display_limited"] and v["per_peer_cap_reached"]==128
  tracemalloc.start();one(True);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
  return dict(mode="synthetic_local_sqlite_current_card",sources=128,stored_posts=5120,inspected=v["inspected_rows"],exact_messages=v["exact_source_messages"],
              thread_only_messages=v["thread_only_messages"],matched_channels=v["channels_with_pointers"],displayed=len(v["rows"]),
              baseline_card_median_ms=round(statistics.median(old),3),card_with_citations_median_ms=round(statistics.median(new),3),
              card_with_citations_max_ms=round(max(new),3),peak_python_bytes=peak,unchanged_projection_plan_draft=True,external_calls=0,real_vps_measurement=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
