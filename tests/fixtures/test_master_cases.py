import copy
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch

from master_cases import PATH, Clock, load_suite, replay_inputs, session


class TestMasterFixtures(unittest.TestCase):
    def setUp(self):
        self.epoch,self.cases=load_suite()

    def test_all_seven_required(self):
        self.assertEqual(len(self.cases),7)
        self.assertEqual({c["roadmap_example"] for c in self.cases.values()},set(range(1,8)))
        self.assertEqual(sum(len(c["steps"]) for c in self.cases.values()),26)

    def test_order_and_repeat_independence(self):
        ids=list(self.cases)
        a={k:replay_inputs(self.cases[k],self.epoch) for k in ids}
        b={k:replay_inputs(self.cases[k],self.epoch) for k in reversed(ids)}
        self.assertEqual(a,b)
        self.assertEqual(a[ids[0]],replay_inputs(self.cases[ids[0]],self.epoch))
        self.assertEqual(a["complaint_reversal"][-1][0],self.epoch+12600)

    def test_isolated_and_cleaned(self):
        with session(self.epoch) as (db,clock,path):
            db.execute("INSERT INTO observation VALUES('A',1,'{}')")
            self.assertTrue(path.exists())
        self.assertFalse(path.exists())
        with session(self.epoch) as (db,clock,path2):
            self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone()[0],0)
            self.assertNotEqual(path2,path)
        self.assertFalse(path2.exists())

    def test_network_guard(self):
        with session(self.epoch):
            with self.assertRaisesRegex(RuntimeError,"fixture_network_disabled"):
                socket.create_connection(("example.invalid",80))
        # Verify the original implementation is restored without accessing it.
        self.assertNotEqual(socket.create_connection.__name__,"_network_disabled")

    def test_clock_cannot_reverse(self):
        clock=Clock(self.epoch)
        clock.advance(self.epoch+2)
        with self.assertRaises(ValueError):
            clock.advance(self.epoch+1)

    def test_invalid_fixtures_rejected(self):
        original=json.loads(PATH.read_text(encoding="utf-8"))
        for change in ("synthetic","time","reference","duplicate"):
            d=copy.deepcopy(original)
            if change=="synthetic":d["synthetic"]=False
            if change=="time":d["scenarios"][0]["steps"][1]["at"]=-1
            if change=="reference":d["scenarios"][0]["steps"][1]["observations"][0]["relates_to"]="missing"
            if change=="duplicate":d["scenarios"][0]["steps"][1]["observations"][0]["ref"]="E1"
            with tempfile.TemporaryDirectory() as root:
                file=Path(root)/"case.json"
                file.write_text(json.dumps(d),encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_suite(file)

    def test_roadmap_numeric_expected_values(self):
        market=self.cases["market_median_vs_outlier"]["steps"]
        self.assertEqual(market[1]["expected"]["change_percent"],-25)
        self.assertIsNone(market[2]["expected"]["change_percent"])
        auction=self.cases["auction_rejected_bid_and_round"]["steps"]
        self.assertEqual(auction[2]["expected"]["result"],80000000)
        self.assertEqual(auction[2]["expected"]["growth_percent"],300)
        self.assertFalse(auction[2]["expected"]["ownership_verified"])
        self.assertEqual(self.cases["video_copies_cross_server"]["steps"][0]["expected"]["publications"],12)
        self.assertIsNone(self.cases["local_blacklist_scope_and_expiry"]["steps"][-1]["expected"]["entry_deleted"])


if __name__=="__main__":
    unittest.main()
