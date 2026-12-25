import sqlite3,unittest
from ops import tg_post_observations as o
P=-1000000000001
D=-1000000000002
NOW=1798182600
class Observations(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:");o.init(self.db)
        self.kw=dict(peer=P,post_mid=11,channel_handle="public_news",discussion_peer=D,thread_mid=12,discussion_handle="public_forum",observed_at=NOW,verified_public_channel=True,verified_public_discussion=True,verified_thread_link=True)
    def tearDown(self):self.db.close()
    def row(self,i,text,**kw):
        r=dict(id=i,discussion_peer=D,thread_mid=12,published_at=NOW-60,text=text);r.update(kw);return r
    def test_metric(self):
        self.assertTrue(o.save_metric(self.db,peer=P,mid=11,published_at=NOW-60,measurement=dict(observed_at=NOW,views=3,replies=0),verified_public_channel=True))
        self.assertFalse(o.save_metric(self.db,peer=P,mid=11,published_at=NOW-60,measurement=dict(observed_at=NOW),verified_public_channel=False))
        self.assertEqual(o.snapshots(self.db,P,11)[0]["replies"],0)
        self.assertIsNone(o.snapshots(self.db,P,11)[0]["forwards"])
    def test_pagination_and_selective_lead(self):
        r=o.ingest_comments(self.db,**self.kw,rows=[self.row(20,"привет"),self.row(21,"исправили выдачу предметов")],page_size=2)
        self.assertEqual((r["state"],r["saved"],r["last_mid"]),("continuation",1,21))
        r=o.ingest_comments(self.db,**self.kw,rows=[self.row(22,"фикс бага")],page_size=2)
        self.assertEqual((r["state"],r["saved"],r["last_mid"]),("complete",1,22))
        self.assertEqual(o.lead_inventory(self.db)["comments_observed"],3)
        self.assertEqual(o.lead_inventory(self.db)["comment_leads"],2)
        with self.assertRaises(ValueError):
            o.ingest_comments(self.db,**self.kw,rows=[self.row(21,"фикс")])
    def test_scope_and_atomic_cursor(self):
        r=o.ingest_comments(self.db,**dict(self.kw,verified_public_discussion=False),rows=[self.row(20,"фикс")])
        self.assertEqual(r["saved"],0)
        with self.assertRaises(ValueError):
            o.ingest_comments(self.db,**self.kw,rows=[self.row(20,"фикс"),self.row(21,"фикс",thread_mid=999)])
        self.assertEqual(o.lead_inventory(self.db)["comment_leads"],0)
        self.assertEqual(o.lead_inventory(self.db)["comments_observed"],0)
    def test_thread_change(self):
        o.ingest_comments(self.db,**self.kw,rows=[self.row(20,"фикс")])
        r=o.ingest_comments(self.db,**dict(self.kw,thread_mid=13),rows=[])
        self.assertEqual(r["state"],"thread_changed")
if __name__=="__main__":unittest.main()
