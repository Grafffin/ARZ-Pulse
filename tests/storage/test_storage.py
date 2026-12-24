import gzip
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
from storage import (Snapshot, Reservation, scan_data, archive_reservation, decide,
                     retention_candidates, ArchiveError, write_fixture_archive)
from storage.policy import GIB, MIB, DATA_CAP, FREE_FLOOR, HIGH_WATER, LOW_WATER

def manifest(i="a", **kw):
    result = {"archive_id": i, "bytes": 42, "created_at": 100, "verified": True,
              "backup_verified": True, "backup_outside_data": True,
              "backup_proof": "fixture-proof", "pinned": False}
    result.update(kw)
    return result

def rows():
    return [{"mode": "synthetic_fixture", "fixture_id": "fixture-a", "revision": 1, "payload": "fixture\nтест"},
            {"mode": "synthetic_fixture", "fixture_id": "fixture-b", "revision": 2, "payload": "test"}]

class Policy(unittest.TestCase):
    def test_counts_all_files_including_temp_wal_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"media").mkdir()
            for key in ("db.sqlite", "db.sqlite-wal", "db.sqlite-shm", "archive.gz", ".stale.tmp", "media/clip"):
                (root/key).write_bytes(b"x"*123)
            expected=sum(max(p.stat().st_size, p.stat().st_blocks*512) for p in root.rglob("*") if p.is_file())
            self.assertEqual(scan_data(root).data_bytes,expected)

    def test_symlink_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"link").symlink_to("/tmp")
            self.assertIsNone(scan_data(root).data_bytes)
            self.assertEqual(scan_data(root).issues,("unsupported_entry",))

    def test_missing_inventory_closed(self):
        self.assertEqual(scan_data(Path("/tmp/fixture-absent-azrtest")).issues,("inventory_incomplete",))
        self.assertFalse(decide(Snapshot(None, None),Reservation(100,0,0))["archive_allowed"])

    def test_data_cap_reservation(self):
        r=Reservation(50,30,20)
        self.assertTrue(decide(Snapshot(DATA_CAP-100, 10*GIB), r)["archive_allowed"])
        self.assertFalse(decide(Snapshot(DATA_CAP-99, 10*GIB), r)["archive_allowed"])

    def test_free_floor_after_write(self):
        r=Reservation(100,0,0)
        self.assertTrue(decide(Snapshot(GIB,FREE_FLOOR+100),r)["archive_allowed"])
        self.assertFalse(decide(Snapshot(GIB,FREE_FLOOR+99),r)["archive_allowed"])

    def test_hysteresis(self):
        r=Reservation(0,0,0)
        self.assertFalse(decide(Snapshot(HIGH_WATER, 10*GIB),r)["ingest_allowed"])
        mid=(HIGH_WATER+LOW_WATER)//2
        self.assertTrue(decide(Snapshot(mid, 10*GIB),r)["ingest_allowed"])
        self.assertFalse(decide(Snapshot(mid, 10*GIB),r,previously_paused=True)["ingest_allowed"])
        self.assertTrue(decide(Snapshot(LOW_WATER, 10*GIB),r,previously_paused=True)["ingest_allowed"])

    def test_free_watermark_archive_still_allowed(self):
        v=decide(Snapshot(GIB,FREE_FLOOR+128*MIB),Reservation(0,0,0))
        self.assertTrue(v["archive_allowed"])
        self.assertFalse(v["ingest_allowed"])
        self.assertIn("filesystem_watermark",v["reasons"])

    def test_reservation_accounts_db_and_parallel_growth(self):
        r=archive_reservation(1000,1,db_growth_bytes=50*MIB,other_inflight_bytes=3*MIB)
        self.assertGreater(r.total,55*MIB)
        self.assertFalse(decide(Snapshot(DATA_CAP-10*MIB,10*GIB),r)["archive_allowed"])

    def test_batch_bounds(self):
        for n, count in ((0,1),(16*MIB+1,1),(10,0),(10,2001)):
            with self.assertRaises(ValueError): archive_reservation(n,count,db_growth_bytes=0)

    def test_retention_never_delete_even_verified_backup(self):
        r=retention_candidates([manifest(), manifest("b",backup_verified=False), manifest("c",pinned=True),
                                manifest("d",backup_outside_data=False), manifest("e",created_at=999)],
                               now=1000,age_seconds=200)
        self.assertTrue(r["dry_run"])
        self.assertEqual(r["potential_bytes"],42)
        self.assertTrue(r["candidates"][0]["candidate"])
        self.assertTrue(all(not c["deletion_allowed"] for c in r["candidates"]))

    def test_retention_duplicates_rejected(self):
        with self.assertRaises(ValueError): retention_candidates([manifest(),manifest()],now=1000,age_seconds=1)

class Writer(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/".archive-fixture").write_text("fixture")
        # /tmp is a 4.9 GiB mount: only synthetic capacity is mocked.
        self.mock=patch("storage.writer.scan_data",return_value=Snapshot(GIB,10*GIB))
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def write(self, data=None, **kw):
        return write_fixture_archive(self.root, rows() if data is None else data, mode="synthetic_fixture",db_growth_bytes=0,**kw)

    def test_replay_idempotent_order_independent(self):
        r=self.write()
        self.assertTrue(r["durable"])
        self.assertFalse(r["reused"])
        self.assertEqual(r["database_rows_deleted"],0)
        p=self.root/r["archive"]
        before=p.stat().st_mtime_ns
        r2=self.write(list(reversed(rows())))
        self.assertTrue(r2["reused"])
        self.assertEqual(r2["sha256_uncompressed"],r["sha256_uncompressed"])
        self.assertEqual(p.stat().st_mtime_ns,before)
        self.assertEqual(len(list(self.root.glob("*.gz"))),1)
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_exact_roundtrip_and_crc(self):
        import json
        r=self.write()
        p=self.root/r["archive"]
        with gzip.open(p,"rt") as f: self.assertEqual([json.loads(line) for line in f],rows())
        data=p.read_bytes()
        p.write_bytes(data[:-4]+b"x"*4)
        with self.assertRaises((ArchiveError,OSError,EOFError)): self.write()
        self.assertEqual(p.read_bytes(),data[:-4]+b"x"*4)

    def test_wrong_content_target_not_overwritten(self):
        r=self.write()
        p=self.root/r["archive"]
        p.write_bytes(gzip.compress(b"wrong"))
        before=p.read_bytes()
        with self.assertRaises(ArchiveError): self.write()
        self.assertEqual(p.read_bytes(),before)

    def test_extra_decompressed_payload_rejected(self):
        r=self.write()
        p=self.root/r["archive"]
        with gzip.open(p,"rb") as f: data=f.read()
        p.write_bytes(gzip.compress(data+b"extra"))
        with self.assertRaises(ArchiveError): self.write()

    def test_crash_faults_before_publish_leave_no_receipt(self):
        for point in ("before_write","after_file_fsync","after_temp_verify"):
            def fail(p):
                if p == point: raise RuntimeError("synthetic fault")
            with self.assertRaises(RuntimeError): self.write(fault=fail)
            self.assertFalse(list(self.root.glob("*.gz")))
            self.assertFalse(list(self.root.glob("*.tmp")))
        self.assertTrue(self.write()["durable"])

    def test_crash_after_publish_replay_recovers(self):
        for point in ("after_publish_before_dirsync","after_publish_dirsync","after_final_verify"):
            data=rows()
            data[0]["payload"]=point
            def fail(p):
                if p == point: raise RuntimeError("synthetic fault")
            with self.assertRaises(RuntimeError): self.write(data, fault=fail)
            self.assertTrue(self.write(data)["reused"])
        self.assertEqual(len(list(self.root.glob("*.gz"))),3)

    def test_directory_sync_error_no_receipt(self):
        with patch("storage.writer._sync_dir",side_effect=OSError("fixture fsync failure")):
            with self.assertRaises(OSError): self.write()
        self.assertTrue(self.write()["durable"])

    def test_disk_block_before_temp(self):
        with patch("storage.writer.scan_data",return_value=Snapshot(DATA_CAP,10*GIB)):
            with self.assertRaises(ArchiveError): self.write()
        self.assertFalse(list(self.root.glob("*.gz")))
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_invalid_fixture_refused(self):
        for invalid in ([], [{"mode":"live"}], [dict(rows()[0], fixture_id="real")], rows()+[rows()[0]],
                        [dict(rows()[0],payload="a"*300000)]):
            with self.assertRaises(ArchiveError): self.write(invalid)
        self.assertFalse(list(self.root.glob("*.gz")))

    def test_root_marker_required(self):
        (self.root/".archive-fixture").unlink()
        with self.assertRaises(ArchiveError): self.write()

    def test_nonfixture_mode_rejected(self):
        with self.assertRaises(ArchiveError):
            write_fixture_archive(self.root,rows(),mode="live",db_growth_bytes=0)

    def test_symlink_final_not_followed(self):
        r=self.write()
        p=self.root/r["archive"]
        p.unlink()
        p.symlink_to("/dev/null")
        with self.assertRaises(OSError): self.write()
        self.assertTrue(p.is_symlink())

if __name__ == "__main__": unittest.main()
