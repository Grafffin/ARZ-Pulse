import sqlite3,unittest
from ops.tg_week_inventory import merged_inventory
class TestInventory(unittest.TestCase):
    def setUp(self):
        self.p=-1000000000041;self.q=-1000000000042
        self.a=sqlite3.connect(":memory:");self.b=sqlite3.connect(":memory:")
        self.a.executescript("CREATE TABLE messages(chat,id,ts,text,media); CREATE TABLE message_lifecycle(chat,id,deleted);")
        self.b.execute("CREATE TABLE post(peer,mid,published_ts)")
        self.a.executemany("INSERT INTO messages VALUES(?,?,?,'',0)",[(self.p,1,100),(self.p,2,101),(self.q,9,102)])
        self.a.execute("INSERT INTO message_lifecycle VALUES(?,?,1)",(self.p,3))
        self.b.executemany("INSERT INTO post VALUES(?,?,?)",[(self.p,2,101),(self.p,3,102),(self.p,4,103),(self.q,10,104)])
    def tearDown(self):self.a.close();self.b.close()
    def test_union(self):
        r=merged_inventory(self.a,self.b,[self.p],90,110)
        self.assertEqual((r['exact_union'],r['overlap'],r['historical_extra'],r['excluded_deleted']),(3,1,1,1))
    def test_cap(self):
        self.assertEqual(merged_inventory(self.a,self.b,[self.p],90,110,cap=1)['status'],'capped')
    def test_scope(self):
        with self.assertRaises(ValueError):merged_inventory(self.a,self.b,[2],90,110)
if __name__=="__main__":unittest.main()
