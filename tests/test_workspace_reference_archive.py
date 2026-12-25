"""P61: bounded, archive-only synthetic queue data; never archive live DB."""
import json,runpy,sqlite3,tempfile,unittest,gzip,hashlib
from pathlib import Path
from unittest.mock import patch
from cases.research.reference_archive import (select_superseded,archive_superseded,verify_reference_archive,
     validate_record,MIN_AGE,MAX_BATCH,select_historical,archive_historical)
from cases.research.reference_research_queue import ReferenceResearchQueue
from cases.brief.dependencies import digest
from storage.writer import ArchiveError,_encode
from storage.policy import Snapshot,GIB

S=runpy.run_path("tests/test_workspace_reference_research_queue.py")
class ReferenceArchive(unittest.TestCase):
 def setUp(self):
  self.f=S["ReferenceResearch"]("test_history_is_not_current_pointer_validation");self.f.setUp()
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);(self.root/".archive-fixture").touch()
  self.q=self.f.q;self.now=self.f.now;self.rq=ReferenceResearchQueue(self.q)
  self.guard=patch("storage.writer.scan_data",return_value=Snapshot(1024,10*GIB));self.guard.start()
 def tearDown(self):
  self.guard.stop();self.temp.cleanup();self.f.tearDown()
 def advance(self):
  self.assertTrue(self.q.unavailable(self.f.key,self.now,1));self.assertEqual(self.q.sync(self.f.b,self.now,2)["generation"],3)
 def work(self):
  self.assertEqual(self.f.work(self.rq)["state"],"observed")
 def batch(self,now=None,**kwargs):return select_superseded(self.q,self.now+MIN_AGE if now is None else now,**kwargs)
 def export(self,**kwargs):return archive_superseded(self.q,self.root,self.now+MIN_AGE,mode="synthetic_fixture",**kwargs)
 def alter_result(self,mutator):
  with sqlite3.connect(self.f.path) as c:
   r=json.loads(c.execute("SELECT result FROM observed_reference_runs WHERE id=1").fetchone()[0]);mutator(r)
   r["digest"]=digest({k:v for k,v in r.items() if k!="digest"})
   c.execute("UPDATE observed_reference_runs SET result=? WHERE id=1",(json.dumps(r),))
 def test_archive_only_superseded_and_old_enough_replay_idempotent(self):
  self.work();self.assertEqual(self.batch()["records"],[])
  self.advance();self.work()
  self.assertEqual(self.batch(self.now+MIN_AGE-1)["records"],[])
  records=self.batch()["records"];self.assertEqual(len(records),1);self.assertEqual(records[0]["generation"],1)
  self.assertNotIn("lease",records[0]);self.assertNotIn("lease_until",records[0])
  self.assertFalse(records[0]["current_reference_state_verified"]);self.assertFalse(records[0]["target_membership_reverified"])
  before=self.f.rows();a=self.export();b=self.export()
  self.assertEqual(a["state"],"verified_archive_candidate");self.assertFalse(a["receipt"]["reused"]);self.assertTrue(b["receipt"]["reused"])
  self.assertEqual(a["receipt"]["archive"],b["receipt"]["archive"]);self.assertEqual(len(list(self.root.glob("*.gz"))),1)
  self.assertEqual(verify_reference_archive(self.root,a["receipt"])["rows"],1);self.assertEqual(self.f.rows(),before)
  self.assertEqual(self.rq.case_history(self.f.b,self.now)["matching_generation_runs"],1)
 def test_failed_and_superseded_terminal_rows_no_results(self):
  job=self.rq.lease_next(self.now)["run"];self.rq.fail(job,self.now)
  self.advance();job2=self.rq.lease_next(self.now)["run"]
  self.q.unavailable(self.f.key,self.now,3);self.q.sync(self.f.b,self.now,4);self.rq.fail(job2,self.now,changed=True)
  records=self.batch()["records"]
  self.assertEqual([x["state"] for x in records],["failed","superseded"])
  self.assertTrue(all(x["result"] is None for x in records));self.assertEqual(self.export()["rows"],2)
 def test_bounded_batch_and_running_excluded(self):
  self.work();self.advance();self.work()
  self.q.unavailable(self.f.key,self.now,3);self.q.sync(self.f.b,self.now,4)
  job=self.rq.lease_next(self.now)["run"]
  self.q.unavailable(self.f.key,self.now,5);self.q.sync(self.f.b,self.now,6)
  selection=self.batch(limit=1)
  self.assertTrue(selection["more"]);self.assertEqual(selection["records"][0]["id"],1)
  a=self.export(limit=1);self.assertTrue(a["more"])
  b=self.export(limit=1,after=a["next_cursor"]);self.assertFalse(b["more"]);self.assertIsNone(b["next_cursor"]);self.assertNotEqual(a["receipt"]["archive"],b["receipt"]["archive"])
  self.assertEqual([x["id"] for x in self.batch()["records"]],[1,2])
  self.assertEqual(self.f.rows()[-1]["state"],"running")
 def test_historical_same_generation_preserves_latest_attempt_and_observation(self):
  self.work()
  self.assertEqual(self.f.work(self.rq,self.now+3600)["state"],"observed")
  def broken(key,now):raise sqlite3.OperationalError("fixture")
  self.assertEqual(self.f.work(self.rq,self.now+7200,reader=broken)["state"],"failed")
  cutoff=self.now+MIN_AGE+7200
  self.assertEqual(self.batch(cutoff)["records"],[])
  r=select_historical(self.q,cutoff)["records"]
  self.assertEqual([x["id"] for x in r],[1])
  before=self.f.rows();a=archive_historical(self.q,self.root,cutoff,mode="synthetic_fixture")
  self.assertEqual(a["rows"],1);self.assertEqual(self.f.rows(),before)
  self.assertEqual(self.f.work(self.rq,self.now+7260,reader=broken)["state"],"failed")
  # Latest successful observation (2) and latest failed attempt (4) retained.
  r=select_historical(self.q,cutoff+60)["records"];self.assertEqual([x["id"] for x in r],[1,3])
 def test_historical_corrupt_replacement_cannot_hide_last_valid_scan(self):
  self.work();self.assertEqual(self.f.work(self.rq,self.now+3600)["state"],"observed")
  with sqlite3.connect(self.f.path) as c:c.execute("UPDATE observed_reference_runs SET result='{}' WHERE id=2")
  with self.assertRaises(ArchiveError):select_historical(self.q,self.now+MIN_AGE+3600)
 def test_invalid_result_and_digest_rejected_without_partial_archive(self):
  self.work();self.advance();self.work();self.q.unavailable(self.f.key,self.now,3);self.q.sync(self.f.b,self.now,4)
  with sqlite3.connect(self.f.path) as c:c.execute("UPDATE observed_reference_runs SET result='{}' WHERE id=2")
  with self.assertRaises(ArchiveError):self.export()
  self.assertEqual(list(self.root.glob("*.gz")),[])
 def test_invalid_target_scope_even_with_recomputed_digest(self):
  self.work();self.advance()
  self.alter_result(lambda r:r["pointers"][0].update(target_urls=["https://forum.arizona-rp.com/threads/9999/post-123"]))
  with self.assertRaises(ArchiveError):self.export()
 def test_corrupt_fingerprint_terminal_without_result_rejected(self):
  job=self.rq.lease_next(self.now)["run"];self.rq.fail(job,self.now);self.advance()
  with sqlite3.connect(self.f.path) as c:c.execute("UPDATE observed_reference_runs SET fingerprint=?",("a"*64,))
  with self.assertRaises(ArchiveError):self.export()
 def test_marker_mode_and_storage_guard(self):
  self.work();self.advance();(self.root/".archive-fixture").unlink()
  with self.assertRaises(ArchiveError):self.export()
  (self.root/".archive-fixture").touch()
  with self.assertRaises(ArchiveError):archive_superseded(self.q,self.root,self.now+MIN_AGE,mode="production")
  with patch("storage.writer.scan_data",return_value=Snapshot(GIB,4*GIB)):
   with self.assertRaises(ArchiveError):self.export()
  self.assertEqual(list(self.root.glob("*.gz")),[])
 def test_tampered_archive_and_receipt_rejected(self):
  self.work();self.advance();a=self.export()["receipt"];p=self.root/a["archive"]
  with self.assertRaises(ArchiveError):verify_reference_archive(self.root,dict(a,archive="../bad"))
  with self.assertRaises(ArchiveError):verify_reference_archive(self.root,dict(a,raw_bytes=a["raw_bytes"]+1))
  p.write_bytes(b"not gzip")
  with self.assertRaises(ArchiveError):verify_reference_archive(self.root,a)
 def test_correct_hash_but_forged_record_cannot_pass(self):
  self.work();self.advance();r=self.batch()["records"][0];r["publication_ready"]=True
  raw=_encode([dict(mode="synthetic_fixture",fixture_id="fixture-reference-run-1",revision=r["generation"],payload=json.dumps(r,sort_keys=True,separators=(",",":")))])
  sha=hashlib.sha256(raw).hexdigest();name="archive-fixture-"+sha+".jsonl.gz";(self.root/name).write_bytes(gzip.compress(raw))
  receipt=dict(archive=name,sha256_uncompressed=sha,raw_bytes=len(raw),rows=1,durable=True,reused=False,database_rows_deleted=0,authorization="fixture_only")
  with self.assertRaises(ArchiveError):verify_reference_archive(self.root,receipt)
 def test_invalid_bounds_and_oversize_result(self):
  self.work();self.advance()
  for args in (dict(limit=0),dict(limit=MAX_BATCH+1),dict(age=MIN_AGE-1)):
   with self.assertRaises(ValueError):self.batch(**args)
  with sqlite3.connect(self.f.path) as c:c.execute("UPDATE observed_reference_runs SET result=? WHERE id=1",("x"*16001,))
  with self.assertRaises(ArchiveError):self.export()

if __name__=="__main__":unittest.main()
