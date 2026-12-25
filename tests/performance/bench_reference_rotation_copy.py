"""Rehearse restoration/headroom on a NEW disposable synthetic queue copy.

Never deletes source queue or archive. No caller path argument, no runtime
import, no production data/config. The removed rows exist only in the copy.
"""
import json,runpy,sqlite3,tempfile,time,hashlib
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from cases.research.observed_queue import ObservedQueue
from cases.research.reference_research_queue import ReferenceResearchQueue,work_reference_once
from cases.research.observed_basis import read_current_basis
from cases.brief.observed_public_references import read_case_public_references
from cases.research.local_pilot_runtime import run_local_pilot_cycle,FLAG
from cases.research.reference_archive import select_historical,archive_historical,verify_reference_archive,_wrappers
from storage.writer import _encode
from storage.policy import Snapshot,GIB
import os
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

def run():
 x=P["Pilot"]("test_integrated_discovery_admission_two_cycles");x.setUp()
 try:
  before=x.counts();base=x.now
  with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":FLAG,"ARZPULSE_OBSERVED_QUEUE_PREVIEW":FLAG}):
   for i in range(288):
    now=base+i*300
    r=run_local_pilot_cycle(x.m,x.m.workspace_read_db,x.m.workspace_read_yt_attach,x.path,lambda:now,minimum_interval=300)
    assert r["state"]=="completed"
  q=ObservedQueue(x.path,initialize=False);rq=ReferenceResearchQueue(q,initialize=False);cutoff=base+2*86400
  def rows(path):
   with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as c:
    return c.execute("SELECT * FROM observed_reference_runs ORDER BY id").fetchall()
  def other_tables(path):
   with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as c:
    return {t:c.execute("SELECT * FROM "+t+" ORDER BY rowid").fetchall() for t in ("observed_cases","observed_jobs","observed_queue_log","observed_admissions","observed_cycles")}
  def observation(key,now):
   with x.m.workspace_read_db() as c:
    x.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    b=read_current_basis(x.m,c,key,now)
    return (b,read_case_public_references(x.m,c,b["card"],b["dependencies"],now)) if b else (None,None)
  original=rows(x.path);other=other_tables(x.path);assert len(original)==288
  with patch("cases.research.reference_research_queue.MAX_RUNS",288):
   assert rq.lease_next(cutoff)["state"]=="capacity_blocked"
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);archive=root/"archive";archive.mkdir();(archive/".archive-fixture").touch()
   copy_dir=root/"copy";copy_dir.mkdir();dest=copy_dir/"workspace-observed-queue-fixture.db"
   # Only this new fixture copy is compacted; initial queue remains bit-for-bit logical.
   with closing(sqlite3.connect(x.path.resolve().as_uri()+"?mode=ro",uri=True)) as src,closing(sqlite3.connect(dest)) as dst:src.backup(dst)
   copy=ObservedQueue(dest,initialize=False);records=[];cursor=None;batches=0
   with patch("storage.writer.scan_data",return_value=Snapshot(1024,10*GIB)):
    while True:
     sample=select_historical(q,cutoff,after=cursor)
     same=select_historical(copy,cutoff,after=cursor);assert sample==same
     a=archive_historical(q,archive,cutoff,mode="synthetic_fixture",after=cursor)
     status=verify_reference_archive(archive,a["receipt"]);assert status["rows"]==len(sample["records"])
     assert hashlib.sha256(_encode(_wrappers(sample["records"]))).hexdigest()==a["receipt"]["sha256_uncompressed"]
     records.extend(sample["records"]);batches+=1
     if not a["more"]:break
     cursor=a["next_cursor"]
   ids={r["id"] for r in records};assert len(ids)==len(records)==260
   raw_by={r[0]:r for r in original}
   with closing(sqlite3.connect(dest)) as c:
    c.execute("BEGIN IMMEDIATE")
    for record in records:
     rid=record["id"];found=c.execute("SELECT * FROM observed_reference_runs WHERE id=?",(rid,)).fetchone()
     assert found==raw_by[rid]
     cur=c.execute("DELETE FROM observed_reference_runs WHERE id=? AND generation=? AND fingerprint=? AND state=? AND finished=?",
         (rid,record["generation"],record["fingerprint"],record["state"],record["finished"]))
     assert cur.rowcount==1
    c.commit();c.execute("VACUUM");assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
   after=rows(dest);assert after==[r for r in original if r[0] not in ids];assert len(after)==28
   assert other_tables(dest)==other and other_tables(x.path)==other and rows(x.path)==original
   rr=ReferenceResearchQueue(copy,initialize=False)
   with patch("cases.research.reference_research_queue.MAX_RUNS",288):
    resumed=work_reference_once(rr,observation,x.read,lambda:cutoff)
    assert resumed["state"]=="observed",resumed
   new=rows(dest);assert len(new)==29 and new[-1][0]>max(raw_by)
   assert rows(x.path)==original and before==x.counts()
   return dict(mode="disposable_synthetic_copy_only",source_rows=len(original),source_capacity_simulated=288,
        source_hit_capacity=True,archived_rows=len(ids),archive_batches=batches,copy_rows_before_resume=len(after),
        copy_rows_after_resume=len(new),new_run_id=new[-1][0],resume_state=resumed["state"],
        source_rows_deleted=0,copy_rows_removed=len(ids),source_tables_unchanged=True,other_copy_tables_unchanged=True,
        original_db_bytes=x.path.stat().st_size,compacted_copy_bytes=dest.stat().st_size,integrity_check="ok",
        reservation_snapshot_simulated=True,external_calls=0,publication_ready=False,production_deploy_authorized=False)
 finally:x.tearDown()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
