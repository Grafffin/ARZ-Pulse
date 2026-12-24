import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from storage import ArchiveError, Snapshot
from storage.policy import GIB
from storage.fixture_db import archive_and_prune_fixture

class FixtureDatabase(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
          CREATE TABLE fixture_messages(fixture_id TEXT PRIMARY KEY, revision INTEGER NOT NULL,
                                        payload TEXT NOT NULL, deleted INTEGER NOT NULL);
          CREATE TABLE fixture_archive_receipts(digest TEXT PRIMARY KEY,count_deleted INTEGER NOT NULL);
        """)
        self.rows=[{"mode":"synthetic_fixture","fixture_id":"fixture-"+str(i),"revision":1,"payload":"fixture"} for i in range(3)]
        self.conn.executemany("INSERT INTO fixture_messages VALUES(?,?,?,0)",[(r["fixture_id"],r["revision"],r["payload"]) for r in self.rows])
        self.conn.commit()
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        (self.root/".archive-fixture").write_text("fixture")
        self.mock=patch("storage.writer.scan_data", return_value=Snapshot(GIB,10*GIB))
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def run_archive(self, **kw):
        return archive_and_prune_fixture(self.conn,self.root,self.rows, db_growth_bytes=1024**2,**kw)

    def count(self):
        return self.conn.execute("SELECT count(*) FROM fixture_messages").fetchone()[0]

    def receipt_count(self):
        return self.conn.execute("SELECT count(*) FROM fixture_archive_receipts").fetchone()[0]

    def test_preserve_later_edit_and_tombstone(self):
        def edit(point):
            if point == "after_archive_before_transaction":
                self.conn.execute("UPDATE fixture_messages SET revision=2,payload='new' WHERE fixture_id='fixture-1'")
                self.conn.execute("UPDATE fixture_messages SET revision=2,deleted=1 WHERE fixture_id='fixture-2'")
                self.conn.commit()
        result=self.run_archive(fault=edit)
        self.assertEqual(result["new_rows_deleted"],1)
        self.assertEqual(result["reasons"]["tombstoned"],1)
        self.assertEqual(result["reasons"]["revision_changed"],1)
        self.assertEqual(self.count(),2)
        self.assertEqual(self.receipt_count(),1)
        self.assertEqual(self.run_archive()["new_rows_deleted"],0)

    def test_same_revision_changed_content_not_removed(self):
        def edit(point):
            if point == "after_archive_before_transaction":
                self.conn.execute("UPDATE fixture_messages SET payload='different' WHERE fixture_id='fixture-0'")
                self.conn.commit()
        r=self.run_archive(fault=edit)
        self.assertEqual(r["reasons"]["content_changed"],1)
        self.assertEqual(self.count(),1)

    def test_crash_inside_transaction_rolls_back(self):
        for phase in ("after_delete_before_receipt","after_receipt_before_commit"):
            def fail(point):
                if point == phase: raise RuntimeError("fixture")
            with self.assertRaises(RuntimeError): self.run_archive(fault=fail)
            self.assertEqual(self.count(),3)
            self.assertEqual(self.receipt_count(),0)
        self.assertEqual(len(list(self.root.glob("*.gz"))),1)
        self.assertEqual(self.run_archive()["new_rows_deleted"],3)

    def test_crash_after_commit_replay_no_double_count(self):
        def fail(point):
            if point == "after_commit": raise RuntimeError("fixture")
        with self.assertRaises(RuntimeError): self.run_archive(fault=fail)
        self.assertEqual(self.count(),0)
        self.assertEqual(self.receipt_count(),1)
        self.assertEqual(self.run_archive()["reasons"]["receipt_replay"],1)

    def test_failed_archive_preserves_rows(self):
        with patch("storage.fixture_db.write_fixture_archive",side_effect=ArchiveError("fixture failure")):
            with self.assertRaises(ArchiveError): self.run_archive()
        self.assertEqual(self.count(),3)
        self.assertEqual(self.receipt_count(),0)

    def test_file_db_refused(self):
        with sqlite3.connect(self.root/"fixture.db") as conn:
            conn.executescript("CREATE TABLE fixture_messages(id TEXT); CREATE TABLE fixture_archive_receipts(id TEXT);")
            with self.assertRaises(ArchiveError): archive_and_prune_fixture(conn,self.root,self.rows,db_growth_bytes=0)

if __name__ == "__main__": unittest.main()
