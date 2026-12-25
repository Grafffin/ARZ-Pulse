"""Cycle journal retention rehearsal on a NEW, self-created fixture copy only.
No input paths, no live data, no production rotation or deletion.
"""
import json,runpy,sqlite3,tempfile,os,hashlib,time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from cases.research.observed_queue import ObservedQueue,QueueLimit
from cases.research.local_pilot_runtime import run_local_pilot_cycle,FLAG
from cases.research.cycle_archive import select_historical_cycles,archive_historical_cycles,verify_cycle_archive,_wrappers
from storage.writer import _encode
from storage.policy import Snapshot,GIB
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

def run():
 x=P["Pilot"]("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();base=x.now
  def cycle(path,now):
   return run_local_pilot_cycle(x.m,x.m.workspace_read_db,x.m.workspace_read_yt_attach,path,lambda:now,minimum_interval=300)
  flags={"ARZPULSE_EDITORIAL_WORKSPACE":FLAG,"ARZPULSE_OBSERVED_QUEUE_PREVIEW":FLAG}
  with patch.dict(os.environ,flags):
   for i in range(288):assert cycle(x.path,base+i*300)["state"]=="completed"
  def read(path,table):
   with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as c:return c.execute("SELECT * FROM "+table+" ORDER BY rowid").fetchall()
  original=read(x.path,"observed_cycles");assert len(original)==288
  latest=ObservedQueue(x.path,initialize=False).last_cycle();cutoff=base+2*86400
  with patch.dict(os.environ,flags),patch("cases.research.observed_queue.MAX_CYCLES",288):
   try:cycle(x.path,cutoff)
   except QueueLimit:pass
   else:raise AssertionError("cycle capacity did not stop due-check")
  assert read(x.path,"observed_cycles")==original
  # Archive only terminal validated summaries older than 24h, retaining latest
  # scheduling anchor. Candidate records contain no URLs or source bodies.
  candidates=[r for r in original[:-1] if r[1]<=cutoff-86400]
  assert len(candidates)==287
  other={table:read(x.path,table) for table in ("observed_cases","observed_jobs","observed_queue_log","observed_admissions","observed_reference_runs")}
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);archive=root/"archive";archive.mkdir();(archive/".archive-fixture").touch()
   dest_dir=root/"copy";dest_dir.mkdir();dest=dest_dir/"workspace-observed-queue-fixture.db"
   with closing(sqlite3.connect(x.path.resolve().as_uri()+"?mode=ro",uri=True)) as src,closing(sqlite3.connect(dest)) as dst:src.backup(dst)
   receipts=[];cursor=None;seen=[];start=time.perf_counter()
   source=ObservedQueue(x.path,initialize=False);copy=ObservedQueue(dest,initialize=False)
   with patch("storage.writer.scan_data",return_value=Snapshot(1024,10*GIB)):
    while True:
     sample=select_historical_cycles(source,cutoff,after=cursor)
     assert sample==select_historical_cycles(copy,cutoff,after=cursor)
     result=archive_historical_cycles(source,archive,cutoff,mode="synthetic_fixture",after=cursor)
     receipt=result["receipt"]
     assert verify_cycle_archive(archive,receipt)["rows"]==len(sample["records"])
     assert hashlib.sha256(_encode(_wrappers(sample["records"]))).hexdigest()==receipt["sha256_uncompressed"]
     assert sample["anchor"]==result["anchor"] and sample["anchor"]["seq"]==288
     seen.extend(sample["records"]);receipts.append(receipt)
     if not result["more"]:break
     cursor=result["next_cursor"]
   elapsed=round((time.perf_counter()-start)*1000,3)
   assert [r["seq"] for r in seen]==[r[0] for r in candidates]
   assert all(r["source_summary_sha256"]==hashlib.sha256(raw[2].encode()).hexdigest() for r,raw in zip(seen,candidates))
   assert sum(r["rows"] for r in receipts)==len(candidates)
   # Exclusively modify the new disposable copy after exact archive checks.
   with closing(sqlite3.connect(dest)) as c:
    c.execute("BEGIN IMMEDIATE")
    for seq,ts,summary in candidates:
     assert c.execute("DELETE FROM observed_cycles WHERE seq=? AND ts=? AND summary=?",(seq,ts,summary)).rowcount==1
    c.commit();c.execute("VACUUM");assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
   assert read(dest,"observed_cycles")==[original[-1]]
   assert ObservedQueue(dest,initialize=False).last_cycle()==latest
   assert all(read(dest,t)==values for t,values in other.items())
   with patch.dict(os.environ,flags),patch("cases.research.observed_queue.MAX_CYCLES",288):
    resume=cycle(dest,cutoff);assert resume["state"]=="completed"
   after=read(dest,"observed_cycles");assert len(after)==2 and after[0]==original[-1] and after[1][0]>original[-1][0]
   assert read(x.path,"observed_cycles")==original and all(read(x.path,t)==values for t,values in other.items()) and before==x.counts()
   return dict(mode="disposable_synthetic_copy_only",source_cycles=288,simulated_cycle_cap=288,source_hit_capacity=True,
       archive_rows=len(candidates),archive_batches=len(receipts),archive_verified=True,archive_adapter='historical_local_cycle_archive.v1',archive_replay_ms=elapsed,copy_rows_before_resume=1,copy_rows_after_resume=2,
       latest_schedule_anchor_retained=True,new_cycle_sequence=after[-1][0],resume_state=resume["state"],
       source_cycles_deleted=0,copy_cycles_removed=len(candidates),source_tables_unchanged=True,other_copy_tables_preserved_before_resume=True,
       integrity_check="ok",reservation_snapshot_simulated=True,external_calls=0,publication_ready=False,production_deploy_authorized=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
