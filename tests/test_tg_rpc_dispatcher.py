import asyncio,sqlite3,unittest
from ops.tg_rpc_dispatcher import Dispatcher,Job
class GetHistoryRequest:pass
class GetRepliesRequest:pass
class GetMessagesViewsRequest:
    def __init__(self,increment):self.increment=increment
class SendMessageRequest:pass
class Flood(Exception):
    def __init__(self,seconds):self.seconds=seconds
class Gate(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db=sqlite3.connect(":memory:");self.now=1798182600;self.calls=[];self.flood=False
        async def send(request):
            self.calls.append(type(request).__name__)
            if self.flood:raise Flood(32991)
            return "page"
        self.send=send
        self.dispatch=Dispatcher(self.db,send,Flood,lambda:self.now)
    async def asyncTearDown(self):self.db.close()
    async def test_priority_pace_and_duplicate(self):
        j=Job("history","history",self.now,GetHistoryRequest())
        self.assertTrue(self.dispatch.submit(j));self.assertFalse(self.dispatch.submit(j))
        self.dispatch.submit(Job("live","live_high",self.now,GetHistoryRequest()))
        self.assertEqual((await self.dispatch.step())["key"],"live")
        self.assertEqual((await self.dispatch.step())["state"],"pace")
        self.assertEqual(len(self.calls),1)
        self.now+=8
        self.assertEqual((await self.dispatch.step())["key"],"history")
    async def test_flood_persist_across_dispatcher_restart(self):
        self.flood=True
        self.dispatch.submit(Job("live","live_high",self.now,GetHistoryRequest()))
        wait=await self.dispatch.step()
        self.assertEqual(wait["state"],"floodwait")
        restarted=Dispatcher(self.db,self.send,Flood,lambda:self.now)
        restarted.submit(Job("comments","comment",self.now,GetRepliesRequest()))
        self.assertEqual((await restarted.step())["state"],"floodwait")
        self.assertEqual(len(self.calls),1)
        self.now=wait["retry_at"];self.flood=False
        self.assertEqual((await restarted.step())["state"],"received")
    async def test_refuses_sensitive_and_wrong_request(self):
        for req,kind in [(GetMessagesViewsRequest(True),"stats"),(SendMessageRequest(),"history"),(GetRepliesRequest(),"live_high")]:
            with self.assertRaises(ValueError):self.dispatch.submit(Job("x",kind,self.now,req))
        self.assertEqual(len(self.calls),0)
        self.assertTrue(self.dispatch.submit(Job("views","stats",self.now,GetMessagesViewsRequest(False))))
    async def test_capacity_no_provider_call(self):
        d=Dispatcher(self.db,self.send,Flood,lambda:self.now,capacity=lambda:False)
        d.submit(Job("live","live_high",self.now,GetHistoryRequest()))
        self.assertEqual((await d.step())["state"],"capacity");self.assertEqual(len(self.calls),0)
    async def test_fairness_after_eight_live(self):
        for i in range(9):self.dispatch.submit(Job("l"+str(i),"live_high",self.now,GetHistoryRequest()))
        self.dispatch.submit(Job("older","history",self.now,GetHistoryRequest()))
        for i in range(8):
            r=await self.dispatch.step();self.assertEqual(r["kind"],"live_high");self.now+=60
        self.assertEqual((await self.dispatch.step())["key"],"older")
if __name__=="__main__":unittest.main()
