import unittest
import sqlite3
import tempfile
from pathlib import Path
from quality.sample_plan import export,_fact,_date

class Sample(unittest.TestCase):
    def test_query_only_required(self):
        c=sqlite3.connect(":memory:")
        with self.assertRaises(ValueError):export(c,now=3000000)
        c.execute("PRAGMA query_only=ON")
        with self.assertRaises(ValueError):export(c,now=3000000)
        c.close()
    def test_allowed_types_only(self):
        self.assertIsNone(_fact("game_amount_mentioned","99999999:USD"))
        self.assertIsNone(_fact("nickname","Example_Player"))
        self.assertIsNone(_fact("rule_reference_mentioned","3.1; personal info"))
        self.assertEqual(_fact("game_amount_mentioned","100:SA$")["value"],"100:SA$")
        self.assertIsNone(_date("2026-12-99"));self.assertEqual(_date("2026-12-24"),"2026-12-24")
    def test_bound(self):
        c=sqlite3.connect(":memory:")
        c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
        with self.assertRaises(ValueError):export(c,now=3000000,limit=61)
        c.close()

if __name__=="__main__":unittest.main()
