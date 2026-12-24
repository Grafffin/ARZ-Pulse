import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.official_extensions import evaluate
N=1798104600; S="pc:fixture"; A="fixture:a"; B="fixture:b"; C="fixture:c"; AUTH="fixture:authority"
REFS={A,B,C,AUTH}
def row(rule,payload,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=2,source_refs=[A,B,C],authority_ref=AUTH,payload=payload)
 d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"});return d
def run(rule,payload,**kw):return evaluate(row(rule,payload,**kw),now=N,current_refs=REFS)
def changed(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
class OfficialExtensionMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for payload,kwargs,field,expected,name in cases:
   with self.subTest(rule=rule,name=name):
    r=run(rule,payload,**kwargs)
    self.assertFalse(r["publication_ready"])
    self.assertEqual(r.get(field),expected)
 def test_F02_five(self):
  p=dict(name="Stage",status="exact_deadline",date=N+300,platform="pc",source_ref=A)
  def check(m,**kw):return run("F02",{"milestones":[m]},**kw)
  for m,expected,name in [(p,True,"exact future"),(changed(p,status="promise"),False,"promise only"),(changed(p,date=None),False,"missing exact date"),(changed(p,platform="mobile"),False,"other platform"),(changed(p,source_ref="fixture:unbound"),False,"unbound")]:
   with self.subTest(name=name):r=check(m);self.assertEqual(bool(r.get("milestones") and r["milestones"][0]["reminder_key"]),expected)
 def test_F04_five(self):
  p=dict(conditions=dict(level=dict(op=">=",value=10),inactive_days=dict(op=">",value=30)),example_level=10,example_inactive_days=31)
  self.five("F04",[(p,{},"eligible",True,"at level"),(changed(p,example_inactive_days=30),{},"eligible",False,"strict days"),(changed(p,example_level=9),{},"eligible",False,"below level"),(changed(p,example_level=None),{},"eligible",None,"unknown"),(changed(p,conditions=dict(level=dict(op="=",value=10),inactive_days=dict(op=">",value=30))),{},"rule",None,"invalid comparator")])
 def test_F06_five(self):
  a=dict(variant="fixture:item",conditions_key="fixture:conditions",build="fixture:old",scope=S,value=100,at=N-20,source_ref=A)
  b=changed(a,build="fixture:new",value=90,at=N-10,source_ref=B)
  p=dict(before=a,after=b,official_comment_ref=None)
  self.five("F06",[(p,{},"hidden_nerf_verified",False,"observed change"),(changed(p,after=changed(b,variant="fixture:other")),{},"rule",None,"different variant"),(changed(p,after=changed(b,conditions_key="fixture:other")),{},"rule",None,"conditions"),(changed(p,after=changed(b,value=100)),{},"rule",None,"unchanged"),(changed(p,after=changed(b,scope="pc:other")),{},"rule",None,"scope")])
 def test_F07_five(self):
  p=dict(other_project="fixture:other-project",analogy_ref=A,arizona_relation_ref=None)
  self.five("F07",[(p,{},"arizona_implementation_verified",False,"analogy"),(changed(p,arizona_relation_ref=B),{},"arizona_implementation_verified",False,"explicit relation still not proved"),(changed(p,other_project="fixture:arizona"),{},"rule",None,"not another project"),(changed(p,analogy_ref="fixture:unbound"),{},"rule",None,"unbound"),(p,{"authority_ref":"fixture:unbound"},"rule",None,"missing authority")])
 def test_F08_five(self):
  p=dict(reward_kind="promo",valid_until=N+100,platform="pc",limit=100,official_method="Внутриигровая форма",release_state="announced")
  self.five("F08",[(p,{},"receipt_verified",False,"announced"),(changed(p,release_state="issued_reported"),{},"release_state","issued_reported","reported only"),(changed(p,valid_until=N),{},"rule",None,"expired"),(changed(p,platform="mobile"),{},"rule",None,"wrong platform"),(changed(p,official_method="https://example.invalid"),{},"rule",None,"third party link")])
 def test_F09_five(self):
  p=dict(old_end=N+100,new_end=N+200,initial_ref=A,correction_ref=B,timezone_offset_min=240,region=S)
  self.five("F09",[(p,{},"old_reminder_invalidated",True,"extended"),(changed(p,new_end=N-1),{},"reminder_key",None,"expired replacement"),(changed(p,new_end=p["old_end"]),{},"rule",None,"same dates"),(changed(p,correction_ref=A),{},"rule",None,"same evidence"),(changed(p,region="pc:other"),{},"rule",None,"wrong scope")])
 def test_F10_five(self):
  x=dict(value=90,conditions_key="fixture:cnd",origin="fixture:o1",source_ref=A); y=changed(x,origin="fixture:o2",source_ref=B)
  p=dict(promised=100,observations=[x,y],correction_ref=None,conditions_key="fixture:cnd")
  self.five("F10",[(p,{},"independent_groups",2,"two origins"),(changed(p,observations=[x,changed(y,origin=x["origin"])]),{},"rule",None,"duplicate origin"),(changed(p,observations=[x,changed(y,conditions_key="fixture:other")]),{},"rule",None,"mismatch"),(changed(p,observations=[x],correction_ref=C),{},"independent_groups",1,"correction"),(changed(p,promised=90),{},"rule",None,"no difference")])
 def test_duplicate_evidence_is_not_independent(self):
  a=dict(value=90,conditions_key="fixture:cnd",origin="fixture:o1",source_ref=A);b=changed(a,origin="fixture:o2")
  self.assertIsNone(run("F10",dict(promised=100,observations=[a,b],correction_ref=None,conditions_key="fixture:cnd"))["rule"])
  a=dict(build="fixture:new",origin="fixture:o1",state="fixed_observed",source_ref=B);b=changed(a,origin="fixture:o2")
  self.assertEqual(run("F11",dict(before_build="fixture:old",after_build="fixture:new",patch_ref=A,result_checks=[a,b]))["result_state"],"not_independently_established")
 def test_F11_five(self):
  x=dict(build="fixture:new",origin="fixture:o1",state="fixed_observed",source_ref=B); y=changed(x,origin="fixture:o2",source_ref=C)
  p=dict(before_build="fixture:old",after_build="fixture:new",patch_ref=A,result_checks=[x,y])
  self.five("F11",[(p,{},"result_state","fixture_result_observed","two origins"),(changed(p,result_checks=[x]),{},"result_state","not_independently_established","single"),(changed(p,result_checks=[x,changed(y,state="issue_observed")]),{},"result_state","conflicting_observations","conflict"),(changed(p,result_checks=[x,changed(y,build="fixture:old")]),{},"result_state","not_independently_established","old build"),(changed(p,patch_ref="fixture:unbound"),{},"rule",None,"no patch source")])
 def test_F12_five(self):
  p=dict(end=N+3*86400,starting_points=100,daily_min=10,daily_max=20,daily_cap=20,points_per_level=10,timezone_offset_min=240)
  self.five("F12",[(p,{},"full_remaining_days",2,"two full days"),(changed(p,end=N+100),{},"full_remaining_days",0,"partial day"),(changed(p,daily_max=21),{},"rule",None,"daily cap"),(changed(p,points_per_level=0),{},"rule",None,"zero divisor"),(changed(p,timezone_offset_min=999),{},"rule",None,"invalid zone")])
  r=run("F12",p);self.assertEqual((r["low_level"],r["high_level"]),(12,14))
 def test_F13_five(self):
  p=dict(end=N+100,timezone_offset_min=240,eligibility_confirmed=True,latest_revision=2,source_complete=True)
  self.five("F13",[(p,{},"expires_at",N+100,"near future"),(changed(p,end=N),{},"rule",None,"expired"),(changed(p,end=N+86401),{},"rule",None,"too early"),(changed(p,eligibility_confirmed=False),{},"rule",None,"ineligible"),(changed(p,latest_revision=1),{},"rule",None,"stale revision")])
 def test_F14_five(self):
  p=dict(authorized=True,video_ref=A,question="Когда старт?",answer="Планируем позже",start_ms=1000,end_ms=3000,duration_ms=4000,modality="plan",answer_role="official_speaker")
  self.five("F14",[(p,{},"execution_verified",False,"plan not fact"),(changed(p,modality="promise"),{},"modality","promise","promise distinct"),(changed(p,authorized=False),{},"rule",None,"no rights"),(changed(p,answer_role="viewer"),{},"rule",None,"wrong speaker"),(changed(p,end_ms=5000),{},"rule",None,"outside duration")])
if __name__=="__main__":unittest.main()
