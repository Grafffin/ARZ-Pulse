import unittest,copy
from cases.brief.dependencies import digest
from radar_v1.rules.auction_evidence import auction_policy
N=1798104600
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def row(rev,kind,payload,*,at=N-100,round_=1,authority=True,scope="pc:fixture",currency="VC$",lot="fixture:lot"):
 return seal(dict(mode="synthetic",scope=scope,lot_id=lot,round=round_,revision=rev,kind=kind,observed_at=at,currency=currency,source_ref=f"fixture:r{round_}:{rev}",authority_ref=f"fixture:role:{rev}" if authority else None,payload=payload))
def opening(*,start=N-1000,end=N+100,rare=True,round_=1,previous=None,authority=True,scope="pc:fixture",**kw):
 p=dict(object_id="fixture:object",address="Игровая улица 1",start=start,end=end,timezone_offset_min=180,minimum_step=1,price=20,rare=rare,eligibility="Игровой уровень 3+",previous_round_ref=previous);p.update(kw)
 return row(1,"opening",p,at=min(N-100,start),round_=round_,authority=authority,scope=scope)
def bid(rev,amount,at=N-10,**kw):return row(rev,"bid",dict(bid_id=f"fixture:bid{rev}",amount=amount),at=at,authority=False,**kw)
def result(rev,amount,at=N-5,**kw):return row(rev,"result",dict(amount=amount,winner_game_ref="fixture:game-id"),at=at,**kw)
def cancel(rev,**kw):return row(rev,"cancelled",dict(reason="Итог отменён"),at=N-5,**kw)
def cards(rows,**kw):return auction_policy(rows,now=N,**kw)["cards"]
def has(rows,code):return any(code in c.get("rules",[]) for c in cards(rows))
class AuctionMatrix(unittest.TestCase):
 def test_C01_five(self):
  base=opening()
  scenarios=[
   ([base],True,"rare valid"),
   ([opening(rare=False)],False,"ordinary"),
   ([opening(authority=False)],False,"authority missing"),
   ([opening(address="")],False,"game address missing"),
   ([opening(end=N-1)],False,"expired"),
  ]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"C01"),expected)
  self.assertEqual(cards([base])[0]["timezone_offset_min"],180)
  self.assertIn("уровень",cards([base])[0]["eligibility"])
 def test_C02_five(self):
  base=opening()
  moved=row(2,"rescheduled",dict(end=N+7200,reason="Перенос"),at=N-9)
  scenarios=[
   ([base],True,"deadline"),
   ([opening(end=N+3601)],False,"outside horizon"),
   ([base,moved],False,"postponed"),
   ([opening(end=N-1)],False,"closed"),
   ([base,cancel(2)],False,"cancelled"),
  ]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"C02"),expected)
  self.assertEqual(cards([base])[0]["reminder_key"],cards([base,base])[0]["reminder_key"])
 def test_C03_five(self):
  base=opening();a=bid(2,25,N-80);b=bid(3,40,N-10)
  reject=row(4,"rejected",dict(bid_id="fixture:bid3",reason="Отклонена"),at=N-1)
  scenarios=[
   ([base,a,b],True,"two recent bids"),
   ([base,a],False,"one bid"),
   ([base,a,b,reject],False,"rejected high"),
   ([base,a,bid(3,25)],False,"invalid step"),
   ([base,bid(2,25,N-500),b],False,"old bid"),
  ]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"C03"),expected)
  self.assertEqual(cards([base,a,b])[0]["growth"]["start_delta"],20)
  self.assertIsNone(cards([base,a,b])[0]["winner_game_ref"])
 def test_C04_five(self):
  base=opening(end=N-20);b=bid(2,30,N-40)
  scenarios=[
   ([base,b,result(3,30)],True,"official matching result"),
   ([base,b,result(3,31)],False,"amount conflict"),
   ([base,b,result(3,30,authority=False)],False,"no authority"),
   ([base,b,result(3,30,at=N-30)],False,"before close"),
   ([base,b,result(3,30,currency="SA$")],False,"currency mismatch"),
  ]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"C04"),expected)
  x=cards(scenarios[0][0])[0]
  self.assertEqual(x["result_ratio"],[30,20]);self.assertFalse(x["ownership_verified"])
 def test_C05_five(self):
  base=opening(end=N-20);b=bid(2,30,N-40);r=result(3,30)
  c=cancel(4)
  def reopened(previous,**kw):
   return opening(round_=2,previous=previous,start=N,end=N+100,**kw)
  scenarios=[
   ([base,b,r,c],True,"cancel exact"),
   ([base,b,r,reopened(r["source_ref"])],True,"linked round"),
   ([base,b,r,reopened("fixture:other")],False,"wrong link"),
   ([base,b,r,reopened(r["source_ref"],object_id="fixture:other")],False,"wrong object"),
   ([base,b,r,reopened(r["source_ref"],scope="pc:other")],False,"wrong scope"),
  ]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"C05"),expected)
  out=cards(scenarios[1][0]);self.assertEqual(len(out),2);self.assertTrue(out[0]["historical_round"]);self.assertNotIn("C04",out[0]["rules"]);self.assertIsNone(out[1]["result_amount"])
 def test_conflicting_order_and_gap(self):
  a=opening();b=bid(2,25,N-1);c=bid(3,40,N-5)
  self.assertEqual(cards([a,b,c])[0]["state"],"conflict")
  self.assertEqual(cards([a,b,b])[0]["state"],"open")

if __name__=="__main__":unittest.main()
