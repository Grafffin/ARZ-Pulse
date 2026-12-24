import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.incident_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,25)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:event",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
class IncidentMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_H07_five(self):
  def sample(i,v):return dict(metric="online_players",provider="fixture:p",scope=S,at=N-100+i,count=v,ref=ref(i),complete=True)
  a,b,c=sample(1,100),sample(2,120),sample(3,150)
  p=dict(metric="online_players",provider="fixture:p",capacity=200,window_start=N-100,window_end=N,samples=[a,b,c])
  self.five("H07",[(p,{},"peak",150,"bounded peak"),(change(p,samples=[a,b,change(c,metric="login_queue")]),{},"rule",None,"queue not online"),(change(p,samples=[a,b,change(c,complete=False)]),{},"rule",None,"missed collection"),(change(p,samples=[a,b,change(c,provider="fixture:q")]),{},"rule",None,"other provider"),(change(p,samples=[a,b,change(c,count=300)]),{},"rule",None,"invalid capacity")])
 def test_H08_five(self):
  a=dict(build="fixture:v1",scope=S,symptom_code="crash",origin="fixture:o1",ref=ref(1),at=N-100,reproduced=True);b=change(a,origin="fixture:o2",ref=ref(2))
  p=dict(build="fixture:v1",platform="pc",symptom_code="crash",reports=[a,b],support_ref=ref(3))
  self.five("H08",[(p,{},"support_statement_observed",True,"independent and support"),(change(p,reports=[a,change(b,origin=a["origin"])]),{},"rule",None,"same origin"),(change(p,reports=[a,change(b,build="fixture:v2")]),{},"rule",None,"other version"),(change(p,platform="mobile"),{},"rule",None,"other platform"),(change(p,support_ref=None),{},"support_statement_observed",False,"support not observed")])
 def test_H09_five(self):
  p=dict(operation="merge",from_scopes=[S,"pc:other"],to_scopes=["pc:new"],scheduled_at=N+100,timezone_offset_min=240,property_policy="migration_rules_announced",announcement_ref=ref(1),launch_ref=None,launched_at=None)
  self.five("H09",[(p,{},"launch_state","announced_only","upcoming merge"),(change(p,launch_ref=ref(2),launched_at=N-1),{},"launch_state","fixture_launch_observed","separate observation"),(change(p,launch_ref=ref(1),launched_at=N-1),{},"launch_state","announced_only","same announcement"),(change(p,from_scopes=[S]),{},"rule",None,"invalid merge"),(p,{"authority_ref":None},"rule",None,"missing authority")])
  self.assertFalse(result("H09",p)["actual_property_preservation_verified"])
 def test_H10_five(self):
  def case(i):return dict(case_ref=f"fixture:case{i}",scope=S,at=N-i,event_key="fixture:event",asset_kind="vehicle",statement_ref=ref(i),independent_proof_ref=ref(i+10),origin=f"fixture:origin{i}",state="fixture_case_confirmed")
  a,b,c=case(1),case(2),case(3)
  p=dict(event_key="fixture:event",window_start=N-100,window_end=N,asset_kind="vehicle",cases=[a,b,c],support_ref=ref(4))
  self.five("H10",[(p,{},"unique_confirmed_cases",3,"three unique"),(change(p,cases=[a,b,a]),{},"rule",None,"duplicate case"),(change(p,cases=[a,b,change(c,event_key="fixture:other")]),{},"rule",None,"other event"),(change(p,cases=[a,b,change(c,independent_proof_ref=c["statement_ref"])]),{},"rule",None,"no independent evidence"),(change(p,cases=[a,b,change(c,origin=a["origin"])]),{},"rule",None,"same origin")])
  r=result("H10",p);self.assertFalse(r["common_cause_verified"]);self.assertNotIn("case_refs",r)
if __name__=="__main__":unittest.main()
