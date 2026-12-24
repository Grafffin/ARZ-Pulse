import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.gameplay_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,101)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
def board(**kw):
 d=dict(season="fixture:season",board="fixture:board",scope=S,at=N-10,complete=True,state="interim",ref=ref(1),rows=[dict(case_member="fixture:object",rank=1,score=100),dict(case_member="fixture:other",rank=2,score=90)],tie_rule="shared_rank");d.update(kw);return d
class GameplayMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_G02_five(self):
  a=dict(track="fixture:t",build="fixture:b",modifications="fixture:m",speed=190,ref=ref(2),origin="fixture:o1");b=change(a,speed=200,ref=ref(3),origin="fixture:o2")
  p=dict(track="fixture:t",build="fixture:b",modifications="fixture:m",unit="km/h",runs=[a,b],claim_ref=ref(1))
  self.five("G02",[(p,{},"speed_range",[190,200],"repeat"),(change(p,runs=[a]),{},"claim_state","author_claim_only","single"),(change(p,runs=[a,change(b,track="fixture:other")]),{},"claim_state","author_claim_only","different track"),(change(p,runs=[a,change(b,origin=a["origin"])]),{},"claim_state","author_claim_only","same origin"),(change(p,claim_ref="fixture:missing"),{},"rule",None,"claim absent")])
 def test_G03_five(self):
  p=dict(old_version="fixture:old",new_version="fixture:new",old_property="fixture:p1",new_property="fixture:p2",activation_ref=ref(1),restriction_ref=ref(2),old_ref=ref(3),new_ref=ref(4),practical_scenario=ref(5))
  self.five("G03",[(p,{},"effect_guaranteed",False,"bounded property"),(change(p,new_version=p["old_version"]),{},"rule",None,"same version"),(change(p,new_property=p["old_property"]),{},"rule",None,"same property"),(change(p,restriction_ref="fixture:missing"),{},"rule",None,"restriction missing"),(p,{"authority_ref":None},"rule",None,"no authority")])
 def test_G04_five(self):
  a=dict(draw_ref="fixture:d1",reward="fixture:reward",source_ref=ref(2));b=change(a,draw_ref="fixture:d2",source_ref=ref(3))
  p=dict(official_ref=ref(1),possible_rewards=["fixture:reward","fixture:other"],observed=[a,b],draw_count=20,denominator_ref=ref(4))
  self.five("G04",[(p,{},"observed_denominator",20,"bounded denominator"),(change(p,draw_count=None,denominator_ref=None),{},"observed_denominator",None,"unknown denominator"),(change(p,observed=[a,a]),{},"rule",None,"duplicate"),(change(p,observed=[a,change(b,reward="fixture:unknown")]),{},"rule",None,"unknown reward"),(change(p,draw_count=1),{},"rule",None,"bad denominator")])
  self.assertFalse(result("G04",p)["probability_verified"])
 def test_G05_five(self):
  a=board();p=dict(ranking=a,target_member="fixture:object",achievement_ref=ref(2))
  self.five("G05",[(p,{},"stage","interim","interim rank"),(change(p,ranking=change(a,state="final")),{},"stage","final","final table"),(change(p,ranking=change(a,complete=False)),{},"rule",None,"partial"),(change(p,target_member="fixture:other"),{},"rule",None,"other member"),(change(p,ranking=change(a,scope="pc:other")),{},"rule",None,"scope")])
 def test_G06_five(self):
  a=board();b=board(at=N-1,ref=ref(2),rows=[dict(case_member="fixture:object",rank=2,score=90),dict(case_member="fixture:other",rank=1,score=100)])
  p=dict(old=a,new=b,tie_rule_ref=ref(3))
  self.five("G06",[(p,{},"leader_changed",True,"change"),(change(p,new=change(b,season="fixture:other")),{},"rule",None,"other season"),(change(p,new=change(b,rows=a["rows"])),{},"rule",None,"same leader"),(change(p,new=change(b,tie_rule="unknown")),{},"rule",None,"unknown ties"),(change(p,new=change(b,at=N-20)),{},"rule",None,"stale")])
 def test_G07_five(self):
  p=dict(ranking=board(state="final"),target_member="fixture:object",criteria_ref=ref(2),applicability="ineligible",applicability_ref=ref(3),decision="pending",decision_ref=None)
  self.five("G07",[(p,{},"prize_denial_observed",False,"pending"),(change(p,decision="denied",decision_ref=ref(4)),{},"prize_denial_observed",True,"explicit decision"),(change(p,decision="denied",decision_ref=None),{},"rule",None,"no decision"),(change(p,applicability="unknown",decision="denied",decision_ref=ref(4)),{},"state","conflict","unknown eligibility"),(change(p,ranking=board(),decision="denied",decision_ref=ref(4)),{},"rule",None,"interim")])
 def test_G08_five(self):
  def r(i,condition,value):return dict(build="fixture:b",condition=condition,origin=f"fixture:o{i}",ref=ref(i),value=value)
  a=[r(1,"fixture:s",100),r(2,"fixture:s",101),r(3,"fixture:c",95),r(4,"fixture:c",96)]
  p=dict(build="fixture:b",scenario="fixture:s",control="fixture:c",runs=a,expected=100)
  self.five("G08",[(p,{},"scenario_range",[100,101],"controlled repeat"),(change(p,runs=a[:-1]),{},"rule",None,"missing control"),(change(p,runs=a[:-1]+[change(a[-1],build="fixture:other")]),{},"rule",None,"different version"),(change(p,runs=[a[0],change(a[1],origin=a[0]["origin"]),a[2],a[3]]),{},"rule",None,"same origin"),(change(p,control=p["scenario"]),{},"rule",None,"no control")])
 def test_G09_five(self):
  p=dict(old_item="fixture:object",new_item="fixture:object",old_variant="fixture:v",new_variant="fixture:v",historical_ref=ref(1),release_ref=ref(2),availability="observed",availability_ref=ref(3))
  self.five("G09",[(p,{},"full_return_observed",True,"same item"),(change(p,new_variant="fixture:other"),{},"relation","analogue_only","visual analogue"),(change(p,availability="announced"),{},"full_return_observed",False,"not available yet"),(change(p,historical_ref="fixture:missing"),{},"rule",None,"history missing"),(change(p,availability_ref="fixture:missing"),{},"rule",None,"availability missing")])
 def test_G10_five(self):
  a=dict(build="fixture:old",kit="fixture:kit",conditions="fixture:cnd",value=10,ref=ref(1),compatible=True);b=change(a,build="fixture:new",value=15,ref=ref(2))
  p=dict(before=a,after=b,compatibility_ref=ref(3),property_ref=ref(4))
  self.five("G10",[(p,{},"difference",5,"same kit"),(change(p,after=change(b,kit="fixture:other")),{},"rule",None,"different kit"),(change(p,after=change(b,conditions="fixture:other")),{},"rule",None,"different conditions"),(change(p,after=change(b,compatible=False)),{},"rule",None,"incompatible"),(change(p,property_ref="fixture:missing"),{},"rule",None,"source missing")])
if __name__=="__main__":unittest.main()
