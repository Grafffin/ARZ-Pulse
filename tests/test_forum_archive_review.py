import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cases.brief.forum_archive_review import render_known_forum_case
from test_forum_case_packet import case

class ArchiveReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.raw=json.dumps({"status":"complete","finished":200,"results":[case(12)]}).encode()
        self.sha=hashlib.sha256(self.raw).hexdigest()
        self.path=self.root/"case.json"
        self.path.write_bytes(self.raw)
        self.patch=patch("cases.brief.forum_archive_review.CASE_ARCHIVES",
                         {"allowed":(("12",),(("case.json",self.sha),))})
        self.patch.start()
        self.addCleanup(self.patch.stop)
    def test_verified_bytes_to_html(self):
        self.assertIn(self.sha,render_known_forum_case(self.root,"allowed"))
        self.assertEqual(self.path.read_bytes(),self.raw)
    def test_changed_bytes_fail_closed(self):
        self.path.write_bytes(self.raw+b" ")
        with self.assertRaisesRegex(ValueError,"archive_integrity"):
            render_known_forum_case(self.root,"allowed")
    def test_unknown_key_before_open(self):
        with self.assertRaisesRegex(ValueError,"unknown_review_case"):
            render_known_forum_case("/nonexistent","../case.json")
    def test_symlink_no_read(self):
        self.path.unlink()
        target=self.root/"target.json"
        target.write_bytes(self.raw)
        self.path.symlink_to(target)
        with self.assertRaises(OSError):render_known_forum_case(self.root,"allowed")
    def test_fifo_no_block(self):
        self.path.unlink()
        os.mkfifo(self.path)
        with self.assertRaisesRegex(ValueError,"archive_shape"):
            render_known_forum_case(self.root,"allowed")
    def test_missing_fails_closed(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):render_known_forum_case(self.root,"allowed")
    def test_directory_symlink_no_read(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"archive"
            p.symlink_to(self.root,target_is_directory=True)
            with self.assertRaises(OSError):render_known_forum_case(p,"allowed")

if __name__=="__main__":
    unittest.main()
