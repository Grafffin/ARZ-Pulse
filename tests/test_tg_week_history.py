import asyncio
import datetime
import sqlite3
import types
import unittest
from ops import tg_week_history as h

NOW=1798180000
PEER=-1000000000011
def msg(mid, ts, **kw):
    return types.SimpleNamespace(id=mid,date=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc),raw_text="public game post",**kw)

class FakeFlood(Exception):
    seconds=30

class History(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        h.begin(self.db,[("public_one",PEER),("public_two",PEER-1)],NOW)
    def tearDown(self):self.db.close()
    def test_cutoff_future_metrics_and_resume(self):
        row=h.claim(self.db)
        result=h.ingest_page(self.db,row,[msg(101,NOW+1),msg(100,NOW-1,views=10),msg(99,NOW-7*86400-1)],NOW+3)
        self.assertEqual(result,("complete",1))
        self.assertEqual(self.db.execute("SELECT mid,views,published_ts,observed_ts FROM post").fetchall(),[(100,10,NOW-1,NOW+3)])
        h.begin(self.db,[("public_one",PEER),("public_two",PEER-1)],NOW+100)
        self.assertEqual(h.status(self.db)["until_ts"],NOW)
        with self.assertRaises(ValueError):h.ingest_page(self.db,row,[],NOW+4)
        self.assertEqual(h.claim(self.db)[0],"public_two")
    def test_empty_and_incorrect_order(self):
        row=h.claim(self.db)
        with self.assertRaises(ValueError):h.ingest_page(self.db,row,[msg(1,NOW-3),msg(2,NOW-1)],NOW+4)
        self.assertEqual(h.ingest_page(self.db,row,[],NOW+4),("complete",0))
    def test_cap_not_complete(self):
        old=h.MAX_PER_SOURCE
        try:
            h.MAX_PER_SOURCE=2
            self.assertEqual(h.ingest_page(self.db,h.claim(self.db),[msg(3,NOW-1),msg(2,NOW-2),msg(1,NOW-3)],NOW+4),("cap",2))
        finally:h.MAX_PER_SOURCE=old
    def test_private_and_alias_rejection(self):
        with self.assertRaises(ValueError):h.begin(sqlite3.connect(":memory:"),[("private_one",123)],NOW)
        class Client:
            async def get_entity(self, handle):return types.SimpleNamespace(broadcast=False,username=handle)
            async def get_messages(self,*a,**kw):raise AssertionError("must not request private")
        async def wait():pass
        result=asyncio.run(h.step(self.db,Client(),lambda name:PEER,wait,lambda n:None,lambda:True,lambda e:PEER,FakeFlood,NOW))
        self.assertEqual(result,("access_changed",0))
    def test_floodwait_no_cursor_progress(self):
        pauses=[]
        class Client:
            async def get_entity(self, handle):return types.SimpleNamespace(broadcast=True,username=handle)
            async def get_messages(self,*a,**kw):raise FakeFlood()
        async def wait():pass
        result=asyncio.run(h.step(self.db,Client(),lambda name:PEER,wait,pauses.append,lambda:True,lambda e:PEER,FakeFlood,NOW))
        self.assertEqual(result,("floodwait",0))
        self.assertEqual(pauses,[35])
        self.assertEqual(h.claim(self.db)[2:4],(0,0))
    def test_capacity_no_network(self):
        class Client:
            async def get_entity(self,handle):raise AssertionError("no network")
        async def wait():pass
        result=asyncio.run(h.step(self.db,Client(),lambda n:PEER,wait,lambda n:None,lambda:False,lambda e:PEER,FakeFlood,NOW))
        self.assertEqual(result,("capacity",0))

if __name__=="__main__":unittest.main()
