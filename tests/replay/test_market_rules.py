import unittest,copy
from radar_v1.rules.market import market_trend,DAY
from cases.brief.dependencies import digest
NOW=1798104600;D=NOW//DAY*DAY
KEY=dict(scope="pc:fixture",currency="SA$",side="sell",item_id="item1",variant="base")
def snap(id,at,prices,**kw):
    d=dict(KEY,snapshot_id=id,observed_at=at,complete=True,offers=[dict(offer_id=id+str(i),price=p) for i,p in enumerate(prices)],mode="synthetic");d.update(kw);d["digest"]=digest(d);return d
def rows():
    return [snap("b"+str(i),D-i*DAY,[10_000_000,10_000_000]) for i in range(1,8)]+[snap("a",D+5,[7_500_000]*3),snap("z",D+10,[7_500_000]*3)]
class Market(unittest.TestCase):
    def test_scenario3(self):
        x=market_trend(rows(),now=NOW,key=KEY)
        self.assertEqual(x["state"],"trend_candidate");self.assertEqual(x["change_pct"],-25)
    def test_single_offer_and_repeat(self):
        r=rows();r[-1]=snap("z",D+10,[7_500_000]);self.assertEqual(market_trend(r,now=NOW,key=KEY)["state"],"watch")
        r=rows();r[-1]=snap("z",D+10,[7_500_000]*3,offers=r[-2]["offers"]);self.assertEqual(market_trend(r,now=NOW,key=KEY)["reason"],"insufficient_independent_offers")
    def test_partial_and_currency(self):
        r=rows();r[-1]=snap("z",D+10,[7_500_000]*3,complete=False)
        self.assertEqual(market_trend(r,now=NOW,key=KEY)["reason"],"two_complete_snapshots_required")
        r=rows();r[-1]=snap("z",D+10,[7_500_000]*3,currency="VC$")
        self.assertEqual(market_trend(r,now=NOW,key=KEY)["state"],"watch")
    def test_reissue_not_causation(self):
        a=dict(mode="synthetic",scope=KEY["scope"],item_id=KEY["item_id"],variant=KEY["variant"],kind="reissue_announced",date=D+1,source_ref="fixture:announcement");a["digest"]=digest(a)
        x=market_trend(rows(),now=NOW,key=KEY,announcement=a)
        self.assertFalse(x["coincident_announcement"]["causation_verified"])
if __name__=="__main__":unittest.main()
