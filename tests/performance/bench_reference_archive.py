"""One-day local fixture queue; archive paged old attempts and replay in memory.
Real compression/verification; disk reservation free-space snapshot simulated
because this cloud workspace has less than the production 8 GiB safety floor.
"""
import json,runpy,sqlite3,tempfile,time
from pathlib import Path
from unittest.mock import patch
from cases.research.observed_queue import ObservedQueue
from cases.research.reference_research_queue import ReferenceResearchQueue,work_reference_once
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_basis import read_current_basis
from cases.brief.observed_public_references import read_case_public_references
from cases.research.reference_archive import select_historical,archive_historical,verify_reference_archive
from storage.policy import Snapshot,GIB,scan_data
from storage.writer import ArchiveError
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

def run():
 x=P["Pilot"]("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();q=ObservedQueue(x.path);rq=ReferenceResearchQueue(q);base=x.now
  def observation(key,now):
   with x.m.workspace_read_db() as c:
    x.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    b=read_current_basis(x.m,c,key,now)
    return (b,read_case_public_references(x.m,c,b["card"],b["dependencies"],now)) if b else (None,None)
  for i in range(288):
   now=base+i*300
   r=pilot_cycle(q,x.discover,x.read,lambda:now,worker_limit=5,read_admission=x.admission,reference_worker=lambda:work_reference_once(rq,observation,x.read,lambda:now))
   assert r["reference_scan_state"]=="observed"
  cutoff=base+2*86400
  with sqlite3.connect(x.path) as c:
   original=c.execute("SELECT id,case_key,generation,state,result FROM observed_reference_runs ORDER BY id").fetchall()
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/".archive-fixture").touch();actual=scan_data(root)
   actual_blocked=False
   # Deliberately test real free-space safety; no bypass in runtime.
   if actual.free_bytes is not None and actual.free_bytes<8*GIB:
    try:archive_historical(q,root,cutoff,mode="synthetic_fixture")
    except ArchiveError:actual_blocked=True
    assert actual_blocked
   ids=set();cursor=None;batches=[];t=time.perf_counter()
   with patch("storage.writer.scan_data",return_value=Snapshot(1024,10*GIB)):
    while True:
     selection=select_historical(q,cutoff,after=cursor)
     for r in selection["records"]:
      assert r["id"] not in ids;ids.add(r["id"])
     a=archive_historical(q,root,cutoff,mode="synthetic_fixture",after=cursor)
     assert a["rows"]==len(selection["records"]);assert a["receipt"]
     replay=verify_reference_archive(root,a["receipt"]);assert replay["rows"]==a["rows"]
     batches.append(dict(rows=a["rows"],raw_bytes=a["receipt"]["raw_bytes"],compressed_bytes=(root/a["receipt"]["archive"]).stat().st_size))
     if not a["more"]:break
     cursor=a["next_cursor"]
   elapsed=round((time.perf_counter()-t)*1000,3)
   assert len(ids)==len(original)-28 and sum(b["rows"] for b in batches)==len(ids)
   with sqlite3.connect(x.path) as c:assert original==c.execute("SELECT id,case_key,generation,state,result FROM observed_reference_runs ORDER BY id").fetchall()
   assert before==x.counts()
   return dict(mode="synthetic_observations_actual_local_sqlite_archive_only",source_cycles=288,retained_records=len(original),
       archived_candidates=len(ids),active_anchors=len(original)-len(ids),batches=batches,duplicate_ids=0,local_archive_replay_verified=True,
       total_archive_and_replay_ms=elapsed,source_counts_unchanged=True,queue_records_unchanged=True,db_bytes=x.path.stat().st_size,
       reservation_snapshot_simulated=True,real_free_bytes=actual.free_bytes,real_free_floor_block_verified=actual_blocked,
       database_rows_deleted=0,external_calls=0,publication_ready=False,real_vps_measurement=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
