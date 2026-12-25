"""P61: bounded archive-only history, no source modification."""
import gzip,hashlib,json,os,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from cases.research.observed_queue import ObservedQueue
from cases.research.cycle_archive import (select_historical_cycles,archive_historical_cycles,verify_cycle_archive,validate_record,MIN_AGE,MAX_BATCH,_canonical)
from storage.writer import ArchiveError,_encode
from storage.policy import Snapshot,GIB

NOW=1798104600
def summary(n=0):
    return dict(schema="local_investigation_cycle.v1",discovered=n,examined=n,admitted=n,admission_states={"queued":n} if n else {},
                worker_states={"done":1} if n else {"idle":1},refresh_states={},reference_scan_state="observed",
                external_calls=0,publication_ready=False)

class CycleArchive(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.archive=self.root/"archive";self.archive.mkdir();(self.archive/".archive-fixture").touch()
  self.q=ObservedQueue(self.root/"workspace-observed-queue-fixture.db")
  self.guard=patch("storage.writer.scan_data",return_value=Snapshot(1024,10*GIB));self.guard.start()
 def tearDown(self):
  self.guard.stop();self.temp.cleanup()
 def rows(self):
  with sqlite3.connect(self.q.path) as c:return c.execute("SELECT * FROM observed_cycles ORDER BY seq").fetchall()
 def record(self,stamp=NOW,n=0):self.q.record_cycle(summary(n),stamp)
 def select(self,now=NOW+MIN_AGE,**kwargs):return select_historical_cycles(self.q,now,**kwargs)
 def export(self,now=NOW+MIN_AGE,**kwargs):return archive_historical_cycles(self.q,self.archive,now,mode="synthetic_fixture",**kwargs)
 def test_empty_and_latest_always_retained(self):
  self.assertEqual(self.select()["state"],"empty");self.record()
  r=self.select();self.assertEqual(r["records"],[]);self.assertEqual(r["anchor"]["seq"],1)
  self.record(NOW+1);self.assertEqual(self.select(NOW+MIN_AGE-1)["records"],[])
  r=self.select();self.assertEqual([x["seq"] for x in r["records"]],[1]);self.assertEqual(r["anchor"]["seq"],2)
 def test_exact_pagination_and_current_anchor_does_not_change_archive(self):
  for i in range(102):self.record(NOW+i)
  a=self.select(NOW+MIN_AGE+102);self.assertEqual(len(a["records"]),MAX_BATCH);self.assertTrue(a["more"])
  self.assertEqual(a["next_cursor"],100);b=self.select(NOW+MIN_AGE+102,after=a["next_cursor"])
  self.assertEqual([x["seq"] for x in b["records"]],[101]);self.assertFalse(b["more"]);self.assertEqual(b["anchor"],a["anchor"])
  old=self.export(NOW+MIN_AGE+102,limit=1);self.record(NOW+102)
  retry=self.export(NOW+MIN_AGE+102,limit=1);self.assertTrue(retry["receipt"]["reused"]);self.assertEqual(old["receipt"]["archive"],retry["receipt"]["archive"])
  self.assertNotEqual(old["anchor"],retry["anchor"])
 def test_snapshot_source_unchanged_idempotent_exact_replay(self):
  self.record(n=1);self.record(NOW+1,n=2);before=self.rows();r=self.export()
  self.assertEqual(r["state"],"verified_archive_candidate");self.assertFalse(r["receipt"]["reused"]);self.assertEqual(r["rows"],1)
  check=verify_cycle_archive(self.archive,r["receipt"]);self.assertEqual(check["rows"],1);self.assertFalse(check["latest_current_cycle_verified"])
  self.assertEqual(r["database_rows_deleted"],0);self.assertTrue(self.export()["receipt"]["reused"])
  self.assertEqual(self.rows(),before);self.assertEqual(self.q.last_cycle()["ts"],NOW+1)
  rec=self.select()["records"][0];self.assertEqual(rec["source_summary_sha256"],hashlib.sha256(before[0][2].encode()).hexdigest());self.assertTrue(validate_record(rec))
 def test_latest_corruption_fails_closed_even_when_no_candidates(self):
  self.record();self.record(NOW+1)
  with sqlite3.connect(self.q.path) as c:c.execute("UPDATE observed_cycles SET summary='{}' WHERE seq=2")
  with self.assertRaises(ArchiveError):self.select(NOW+1)
  with self.assertRaises(ArchiveError):self.export()
  self.assertEqual(list(self.archive.glob("*.gz")),[])
 def test_invalid_state_vocab_counts_and_exact_raw_rejected(self):
  for i in range(2):self.record(NOW+i)
  for change in (lambda s:s["worker_states"].update(private_nickname=1),lambda s:s.update(admitted=1,examined=1,discovered=1),lambda s:s.update(worker_states={})):
   s=summary();change(s)
   with sqlite3.connect(self.q.path) as c:c.execute("UPDATE observed_cycles SET summary=? WHERE seq=1",(json.dumps(s,sort_keys=True),))
   with self.assertRaises(ArchiveError):self.select()
  with sqlite3.connect(self.q.path) as c:c.execute("UPDATE observed_cycles SET summary=? WHERE seq=1",(json.dumps(summary(),sort_keys=False),))
  with self.assertRaises(ArchiveError):self.select()
 def test_future_regression_and_oversize_metadata_rejected(self):
  self.record();self.record(NOW+1)
  with self.assertRaises(ArchiveError):self.select(NOW)
  with sqlite3.connect(self.q.path) as c:c.execute("UPDATE observed_cycles SET ts=? WHERE seq=2",(NOW-1,))
  with self.assertRaises(ArchiveError):self.select()
  with sqlite3.connect(self.q.path) as c:c.execute("UPDATE observed_cycles SET ts=?,summary=? WHERE seq=2",(NOW+1,"x"*4097))
  with self.assertRaises(ArchiveError):self.select()
 def test_bounds_and_wrong_mode(self):
  self.record();self.record(NOW+1)
  for p in ({"limit":0},{"limit":101},{"after":True},{"after":3},{"age":MIN_AGE-1}):
   with self.assertRaises(ValueError):self.select(**p)
  with self.assertRaises(ArchiveError):archive_historical_cycles(self.q,self.root,NOW+MIN_AGE,mode="synthetic_fixture")
  with self.assertRaises(ArchiveError):archive_historical_cycles(self.q,self.archive,NOW+MIN_AGE,mode="production")
  with patch("cases.research.cycle_archive.MAX_CYCLES",1):
   with self.assertRaises(ArchiveError):self.select()
 def test_storage_guard_denied_no_write(self):
  self.record();self.record(NOW+1)
  with patch("storage.writer.scan_data",return_value=Snapshot(1024,4*GIB)):
   with self.assertRaises(ArchiveError):self.export()
  self.assertEqual(list(self.archive.glob("*.gz")),[])
 def test_tamper_and_receipt_paths_rejected(self):
  self.record();self.record(NOW+1);receipt=self.export()["receipt"];p=self.archive/receipt["archive"]
  with self.assertRaises(ArchiveError):verify_cycle_archive(self.archive,dict(receipt,archive="../bad.gz"))
  p.write_bytes(gzip.compress(b"not_the_expected_data"))
  with self.assertRaises(ArchiveError):verify_cycle_archive(self.archive,receipt)
 def test_forged_digest_and_wrong_wrapper_rejected(self):
  self.record();self.record(NOW+1);r=self.select()["records"][0]
  r["summary"]["worker_states"]={"private_name":1}
  r["source_summary_sha256"]=hashlib.sha256(json.dumps(r["summary"],sort_keys=True).encode()).hexdigest()
  r["record_sha256"]=hashlib.sha256(_canonical({k:v for k,v in r.items() if k!="record_sha256"}).encode()).hexdigest()
  self.assertFalse(validate_record(r))
  record=self.select()["records"][0];bad=_encode([dict(mode="synthetic_fixture",fixture_id="fixture-cycle-999",revision=1,payload=_canonical(record))])
  sha=hashlib.sha256(bad).hexdigest();name="archive-fixture-"+sha+".jsonl.gz";(self.archive/name).write_bytes(gzip.compress(bad))
  receipt=dict(archive=name,sha256_uncompressed=sha,raw_bytes=len(bad),rows=1,durable=True,reused=False,database_rows_deleted=0,authorization="fixture_only")
  with self.assertRaises(ArchiveError):verify_cycle_archive(self.archive,receipt)
 @unittest.skipUnless(hasattr(os,"mkfifo"),"POSIX fixture required")
 def test_special_archive_path_cannot_block(self):
  self.record();self.record(NOW+1);receipt=self.export()["receipt"];p=self.archive/receipt["archive"];p.unlink();os.mkfifo(p)
  with self.assertRaises(ArchiveError):verify_cycle_archive(self.archive,receipt)
if __name__=="__main__":unittest.main()
