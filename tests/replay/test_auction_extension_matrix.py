import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.auction_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,101)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
def complete(i,amount=100):
 return dict(lot_ref=f"fixture:lot{i}",object_ref="fixture:object" if i==1 else f"fixture:object{i}",class_ref="fixture:class",scope=S,currency="VC$",amount=amount,at=N-i,status="final_observed",result_ref=ref(i))
class AuctionMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_C06_five(self):
  h=[complete(i,100+i) for i in range(2,12)];p=dict(target=complete(1,90),history=h,window_start=N-100,window_end=N,coverage="bounded_observed")
  self.five("C06",[(p,{},"percentile_fraction",[0,10],"low percentile"),(change(p,history=h[:-1]),{},"rule",None,"insufficient"),(change(p,history=h[:-1]+[change(h[-1],class_ref="fixture:other")]),{},"rule",None,"incomparable"),(change(p,target=complete(1,200)),{},"rule",None,"not low"),(change(p,history=h[:-1]+[change(h[-1],status="cancelled")]),{},"rule",None,"not final")])
 def test_C07_five(self):
  h=[complete(i,100+i) for i in range(2,5)];p=dict(target=complete(1,200),history=h,window_start=N-100,window_end=N,coverage="bounded_complete")
  self.five("C07",[(p,{},"comparison_count",4,"bounded known max"),(change(p,target=complete(1,104)),{},"rule",None,"tie"),(change(p,history=h[:-1]),{},"rule",None,"too few"),(change(p,history=h[:-1]+[change(h[-1],currency="SA$")]),{},"rule",None,"currency mismatch"),(change(p,window_end=N-2),{},"rule",None,"target outside window")])
  self.assertFalse(result("C07",p)["all_time_record"])
 def test_C08_five(self):
  a=dict(lot_ref="fixture:l1",object_ref="fixture:o1",scope=S,result_ref=ref(1),case_ref="fixture:object",status="final_observed");b=change(a,lot_ref="fixture:l2",object_ref="fixture:o2",result_ref=ref(2))
  p=dict(case_ref="fixture:object",relation_ref=ref(3),wins=[a,b],return_refs=[dict(result_ref=ref(1),return_act_ref=ref(4))])
  self.five("C08",[(p,{},"final_wins",2,"two case-bound wins"),(change(p,wins=[a,change(b,object_ref=a["object_ref"])]),{},"rule",None,"same object"),(change(p,wins=[a,change(b,status="cancelled")]),{},"rule",None,"cancelled"),(change(p,wins=[a,change(b,scope="pc:other")]),{},"rule",None,"other scope"),(change(p,relation_ref="fixture:missing"),{},"rule",None,"no relation")])
  self.assertFalse(result("C08",p)["current_ownership_verified"]);self.assertEqual(result("C08",p)["returned_results"],1)
 def test_C09_five(self):
  a=dict(object_ref="fixture:o1",scope=S,kind="business",status="state_owned_observed",at=N-10,ref=ref(1),previous_status="privately_held_observed",previous_at=N-20,previous_ref=ref(11));b=change(a,object_ref="fixture:o2",ref=ref(2),previous_ref=ref(12));c=change(a,object_ref="fixture:o3",scope="pc:other",ref=ref(3),previous_ref=ref(13))
  p=dict(scope_set=[S,"pc:other"],observations=[a,b,c],window_start=N-100,window_end=N)
  self.five("C09",[(p,{},"unique_objects",3,"three objects"),(change(p,observations=[a,b]),{},"rule",None,"insufficient"),(change(p,observations=[a,b,change(c,scope="pc:unknown")]),{},"rule",None,"out of scope"),(change(p,observations=[a,b,change(c,status="rumor")]),{},"rule",None,"unverified"),(change(p,observations=[a,b,change(c,at=N-1000)]),{},"rule",None,"outside period")])
 def test_unproven_return_and_prior_state(self):
  a=dict(lot_ref="fixture:l1",object_ref="fixture:o1",scope=S,result_ref=ref(1),case_ref="fixture:object",status="final_observed");b=change(a,lot_ref="fixture:l2",object_ref="fixture:o2",result_ref=ref(2))
  self.assertIsNone(result("C08",dict(case_ref="fixture:object",relation_ref=ref(3),wins=[a,b],return_refs=[dict(result_ref=ref(1),return_act_ref=ref(2))]))["rule"])
 def test_C10_five(self):
  p=dict(currency="AZ",amount=100,conditions_ref=ref(1),unit_label="AZ",conversion=None)
  self.five("C10",[(p,{},"original_unit","AZ","original unit"),(change(p,currency="TOKEN",unit_label="TOKEN"),{},"original_unit","TOKEN","token"),(change(p,conversion=1000),{},"rule",None,"arbitrary conversion"),(change(p,unit_label="VC$"),{},"rule",None,"mismatch"),(change(p,conditions_ref="fixture:unknown"),{},"rule",None,"missing conditions")])
 def test_C11_five(self):
  p=dict(round=2,lot_ref="fixture:object",opening_ref=ref(1),bid_ref=ref(2),appeal_ref=ref(3),decision_ref=None,start=N-100,end=N-10,bid_at=N-50,timezone_offset_min=240,minimum_step=10,previous_bid=100,amount=110,decision="pending")
  self.five("C11",[(p,{},"attributed_decision","pending","pending"),(change(p,bid_at=N-10),{},"timing_consistent",False,"at close"),(change(p,amount=109),{},"step_consistent",False,"short step"),(change(p,decision="reversed"),{},"rule",None,"decision missing proof"),(change(p,decision="reversed",decision_ref=ref(4)),{},"attributed_decision","reversed","exact decision")])
  self.assertFalse(result("C11",p)["result_cancelled_by_system"])
 def test_C12_five(self):
  p=dict(act_ref=ref(1),action="transfer",effective_at=N-10,objects=["fixture:object","fixture:other"],scope=S,basis_ref=ref(2))
  self.five("C12",[(p,{},"explicit_asset_count",2,"explicit assets"),(change(p,action="return"),{},"action","return","return"),(change(p,objects=["fixture:other"]),{},"rule",None,"no case asset"),(change(p,act_ref="fixture:missing"),{},"rule",None,"no act"),(change(p,scope="pc:other"),{},"rule",None,"wrong scope")])
  self.assertFalse(result("C12",p)["other_assets_inferred"])
if __name__=="__main__":unittest.main()
