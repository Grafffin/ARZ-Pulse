import types,unittest
from ops.tg_live_catchup import history_request,apply_page
P=-1000000000011
NOW=1798183800
class Catchup(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.saved=[];self.metrics=[];self.cursor=100;self.fail_at=None
    def rows(self,ids,peer=P):
        return [types.SimpleNamespace(id=i,peer_id=peer,views=i,forwards=0) for i in ids]
    async def store(self,peer,m):
        if m.id==self.fail_at:return False
        if m.id not in self.saved:self.saved.append(m.id)
        return True
    async def metric(self,peer,mid,m):
        self.metrics.append(mid);return True
    async def advance(self,peer,old,new):
        if old!=self.cursor:return False
        self.cursor=new;return True
    async def apply(self,ids,peer=P,limit=100):
        return await apply_page(messages=self.rows(ids,peer),peer=P,cursor=self.cursor,limit=limit,verify_peer=lambda x:x,public_gate=lambda x:x==P,normalize=lambda x:x,store=self.store,advance=self.advance,metric=self.metric,observed_at=NOW)
    def test_request_exact_cursor(self):
        d=history_request(lambda **kw:kw,P,P,100,lambda x:x,lambda x:x==P)
        self.assertEqual((d['offset_id'],d['add_offset'],d['min_id'],d['limit']),(100,-100,100,100))
        with self.assertRaises(ValueError):history_request(lambda **kw:kw,P,P,100,lambda x:x,lambda x:False)
    async def test_250_messages_no_loss(self):
        for lo,hi in [(101,200),(201,300),(301,350)]:
            r=await self.apply(list(range(hi,lo-1,-1)))
            self.assertEqual(r['state'],'continuation' if hi-lo+1==100 else 'complete')
        self.assertEqual(self.saved,list(range(101,351)))
        self.assertEqual(self.cursor,350);self.assertEqual(len(self.metrics),250)
    async def test_partial_commit_resume(self):
        self.fail_at=103
        r=await self.apply([104,103,102,101])
        self.assertEqual((r['state'],r['cursor']),('store_pending',102))
        self.fail_at=None
        await self.apply([104,103])
        self.assertEqual(self.saved,[101,102,103,104])
    async def test_foreign_and_out_of_order_reject(self):
        with self.assertRaises(ValueError):await self.apply([102,101],peer=P-1)
        with self.assertRaises(ValueError):await self.apply([101,102])
        self.assertEqual(self.saved,[])
    async def test_empty(self):
        r=await self.apply([]);self.assertEqual((r['state'],r['cursor']),('complete',100))
if __name__=="__main__":unittest.main()
