import copy,unittest,runpy
from cases.brief.dependencies import digest
from radar_v1.rules.market import market_trend,compare_reissue
f=runpy.run_path("tests/replay/test_market_rules.py");NOW=f["NOW"];D=f["D"];KEY=f["KEY"];snap=f["snap"];rows=f["rows"]
def seal(d):d["digest"]=digest({k:v for k,v in d.items() if k!="digest"});return d
def control_rows(main):
 result=[]
 for r in main:
  c=copy.deepcopy(r);c["item_id"]="control1";c["snapshot_id"]="control:"+r["snapshot_id"];c["offers"]=[dict(offer_id="control:"+x["offer_id"],price=10_000_000) for x in r["offers"]];result.append(seal(c))
 return result
def announcement(**kw):
 x=dict(mode="synthetic",scope=KEY["scope"],item_id=KEY["item_id"],variant=KEY["variant"],kind="reissue_announced",date=D+7,source_ref="fixture:announcement");x.update(kw);return seal(x)
CONTROL=dict(KEY,item_id="control1")
class MarketMatrix(unittest.TestCase):
 def test_D01_five(self):
  good=rows()
  single=rows();single[-1]=snap("z",D+10,[7_500_000])
  repeated=rows();repeated[-1]=snap("z",D+10,[7_500_000]*3,offers=repeated[-2]["offers"])
  wrong=rows();wrong[-1]=snap("z",D+10,[7_500_000]*3,currency="VC$")
  invalid=rows()+[snap("bad",D+11,[1],offers=[dict(offer_id="bad",price=-1)])]
  for r,expected,name in [(good,True,"paired trend"),(single,False,"single offer"),(repeated,False,"copies"),(wrong,False,"currency"),(invalid,False,"latest invalid")]:
   with self.subTest(name=name):self.assertEqual(market_trend(r,now=NOW,key=KEY)["state"]=="trend_candidate",expected)
  self.assertEqual(market_trend(good,now=NOW,key=KEY)["change_ratio"],[-1,4])
 def test_D04_five(self):
  main=rows();control=control_rows(main)
  def result(a,cs=control):return compare_reissue(main,cs,now=NOW,key=KEY,control_key=CONTROL,announcement=a)
  scenarios=[(announcement(),control,True,"before and after on both"),(announcement(date=D+11),control,False,"after missing"),(announcement(scope="pc:other"),control,False,"wrong scope"),(announcement(),control[:-1],False,"control after missing"),(announcement(),control[:-1]+[seal(dict(control[-1],complete=False))],False,"partial control")]
  for a,cs,expected,name in scenarios:
   with self.subTest(name=name):
    r=result(a,cs);self.assertEqual(r["comparison_available"],expected);self.assertFalse(r["causation_verified"])
  with self.assertRaises(ValueError):compare_reissue(main,control,now=NOW,key=KEY,control_key=dict(CONTROL,currency="VC$"),announcement=announcement())
 def test_large_integer_precision(self):
  r=rows()
  for s in r:
   for x in s["offers"]:x["price"]+=10**17
   seal(s)
  x=market_trend(r,now=NOW,key=KEY)
  self.assertEqual(x["absolute_change"],-2500000)
  self.assertEqual(x["baseline"],100000000010000000)
if __name__=="__main__":unittest.main()
