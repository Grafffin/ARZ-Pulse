import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.market_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,101)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
def snap(i,price=100,count=4,**kw):
 d=dict(scope=S,item="fixture:object",variant="fixture:base",conditions="fixture:cnd",currency="VC$",side="sell",at=N-100+i,complete=True,ref=ref(i),offers=[dict(id=f"fixture:o{i}:{j}",seller=f"fixture:s{i}:{j}",price=price,quantity=2) for j in range(count)])
 d.update(kw);return d
class MarketExtensions(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_D02_five(self):
  a=[snap(i) for i in (1,2,3)];b=snap(4,count=1)
  p=dict(history=a,latest=b)
  self.five("D02",[(p,{},"current_sellers",1,"offers and sellers down"),(change(p,latest=change(b,complete=False)),{},"rule",None,"incomplete"),(change(p,latest=snap(4,count=3)),{},"rule",None,"not significant"),(change(p,history=a[:2]),{},"rule",None,"short history"),(change(p,latest=change(b,currency="SA$")),{},"rule",None,"other currency")])
  self.assertFalse(result("D02",p)["shortage_confirmed"])
 def test_D03_five(self):
  a=snap(1,90,side="buy");b=snap(2,100);c=snap(3,80,side="buy");d=snap(4,110)
  p=dict(previous_buy=a,previous_sell=b,current_buy=c,current_sell=d)
  self.five("D03",[(p,{},"new_spread",[30,1],"wider"),(change(p,current_sell=snap(4,85)),{},"rule",None,"narrower"),(change(p,current_sell=change(d,at=N-1000)),{},"rule",None,"out of sync"),(change(p,current_buy=change(c,currency="SA$")),{},"rule",None,"currency mismatch"),(change(p,current_buy=snap(3,80,count=1,side="buy")),{},"rule",None,"insufficient depth")])
 def test_D05_five(self):
  a=snap(1,100);b=snap(2,150,scope="pc:other")
  p=dict(snapshots=[a,b],exchange_terms=ref(9))
  self.five("D05",[(p,{},"currency","VC$","comparable cross-server"),(change(p,snapshots=[a,change(b,scope="mobile:other")]),{},"rule",None,"other platform"),(change(p,snapshots=[a,change(b,currency="SA$")]),{},"rule",None,"other currency"),(change(p,snapshots=[a,snap(2,105,scope="pc:other")]),{},"rule",None,"small gap"),(change(p,snapshots=[a,change(b,at=N-1000)]),{},"rule",None,"different collection time")])
 def test_D06_five(self):
  a,b=snap(1,100),snap(2,120)
  p=dict(catalog_ref=ref(4),catalog_at=N-200,samples=[a,b],prior_coverage="catalog_new_observed")
  self.five("D06",[(p,{},"asking_range",[100,120],"initial range"),(change(p,catalog_at=N-98),{},"rule",None,"pre catalog"),(change(p,samples=[a]),{},"rule",None,"one snapshot"),(change(p,samples=[a,change(b,offers=a["offers"][:1])],prior_coverage="unknown"),{},"rule",None,"history missing"),(change(p,samples=[a,change(b,variant="fixture:other")]),{},"rule",None,"other variant")])
 def test_D07_five(self):
  x=dict(upgrade=0,level=1,wear=0,kit="standard",binding=False,modification=0);y=change(x,upgrade=1);a=snap(1,100);b=snap(2,130,variant="fixture:up")
  p=dict(base=a,variant=b,base_modifiers=x,variant_modifiers=y,changed_field="upgrade")
  self.five("D07",[(p,{},"difference",[30,1],"one changed property"),(change(p,variant_modifiers=change(y,wear=1)),{},"rule",None,"multiple changes"),(change(p,variant=snap(2,90,variant="fixture:up")),{},"rule",None,"not premium"),(change(p,variant=change(b,currency="SA$")),{},"rule",None,"different currency"),(change(p,variant=change(b,complete=False)),{},"rule",None,"partial")])
 def test_D08_five(self):
  a=dict(item_ref="fixture:ingredient",quantity=4,unit_price=10,return_on_failure=2,price_ref=ref(2),currency="VC$")
  p=dict(recipe_version="fixture:version",recipe_ref=ref(1),currency="VC$",ingredients=[a],chance_ppm=500000,fee=5)
  self.five("D08",[(p,{},"expected_cost_to_success",[70,1],"expected with returns"),(change(p,chance_ppm=None),{},"expected_cost_to_success",None,"unknown chance"),(change(p,ingredients=[change(a,return_on_failure=5)]),{},"rule",None,"invalid returns"),(change(p,chance_ppm=0),{},"rule",None,"zero chance"),(change(p,recipe_ref="fixture:missing"),{},"rule",None,"no recipe")])
 def test_recipe_mixed_currency(self):
  a=dict(item_ref="fixture:ingredient",quantity=4,unit_price=10,return_on_failure=2,price_ref=ref(2),currency="SA$")
  self.assertIsNone(result("D08",dict(recipe_version="fixture:version",recipe_ref=ref(1),currency="VC$",ingredients=[a],chance_ppm=500000,fee=5))["rule"])
 def test_D09_five(self):
  p=dict(deadline=N+100,timezone_offset_min=240,region=S,rewards=["fixture:reward"],account_limit=3,revision_ref=ref(1),latest_revision=1)
  self.five("D09",[(p,{},"expires_at",N+100,"active"),(change(p,deadline=N),{},"rule",None,"expired"),(change(p,region="pc:other"),{},"rule",None,"other region"),(change(p,latest_revision=0),{},"rule",None,"stale revision"),(change(p,rewards=[]),{},"rule",None,"unknown rewards")])
 def test_D10_five(self):
  p=dict(old=100,new=150,old_ref=ref(1),new_ref=ref(2),conditions_key="fixture:cnd",currency="VC$",kind="reward")
  self.five("D10",[(p,{},"difference_for_ten",500,"increase"),(change(p,new=10,kind="commission"),{},"difference_per_operation",-90,"decrease"),(change(p,new=100),{},"rule",None,"unchanged"),(change(p,new_ref=ref(1)),{},"rule",None,"same source"),(change(p,conditions_key=None),{},"rule",None,"unknown conditions")])
 def test_D11_five(self):
  a=[snap(i) for i in (1,2,3)];b=snap(4,200,count=1)
  p=dict(candidate=b,comparables=a,listing_ref=ref(4),active=True,rare_class_ref=ref(9))
  self.five("D11",[(p,{},"asking_price",200,"unusual asking price"),(change(p,active=False),{},"rule",None,"inactive"),(change(p,candidate=snap(4,110,count=1)),{},"rule",None,"ordinary"),(change(p,comparables=a[:2]),{},"rule",None,"too few"),(change(p,comparables=a[:2]+[change(a[-1],variant="fixture:other")]),{},"rule",None,"incomparable")])
  self.assertFalse(result("D11",p)["sold_verified"])
 def test_D12_five(self):
  def tr(i,at,qty,price=100,metric="executed_trade"):return dict(id=f"fixture:id{i}",ref=ref(i),scope=S,variant="fixture:base",currency="VC$",metric=metric,price=price,quantity=qty,at=at)
  a=[tr(i,N-100-i,2) for i in (1,2,3)];b=[tr(i,N-(i-4),4) for i in (4,5,6)]
  p=dict(before=a,after=b,currency="VC$",variant="fixture:base",metric="executed_trade",window_seconds=100,complete=True)
  self.five("D12",[(p,{},"metric","executed_trade_volume","executed volume"),(change(p,metric="listing",before=[change(x,metric="listing") for x in a],after=[change(x,metric="listing") for x in b]),{},"metric","listing_activity_only","listing distinction"),(change(p,after=[b[0],b[1],b[1]]),{},"rule",None,"duplicate"),(change(p,after=[change(x,price=200) for x in b]),{},"rule",None,"price unstable"),(change(p,complete=False),{},"rule",None,"incomplete")])
if __name__=="__main__":unittest.main()
