import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.context_notices import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,21)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
class Notice(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_G01_five(self):
  p=dict(vehicle_id="fixture:object",configuration="fixture:config",availability="announced",announcement_ref=ref(1),parameter_ref=ref(2),access_ref=ref(3),availability_ref=None,available_at=None)
  self.five("G01",[(p,{},"availability","announced","announcement"),(change(p,availability="available_observed",availability_ref=ref(4),available_at=N-1),{},"availability","available_observed","separate observation"),(change(p,availability="available_observed"),{},"rule",None,"availability absent"),(change(p,vehicle_id="fixture:other"),{},"rule",None,"wrong vehicle"),(change(p,access_ref="fixture:missing"),{},"rule",None,"access missing")])
 def test_I01_five(self):
  p=dict(announcement_ref=ref(1),responsible_role="game_staff",role_ref=ref(2),application_ref=ref(3),eligibility_ref=ref(4),deadline=N+100,region=S,timezone_offset_min=240)
  self.five("I01",[(p,{},"deadline",N+100,"open"),(change(p,deadline=N),{},"rule",None,"closed"),(change(p,region="pc:other"),{},"rule",None,"scope"),(change(p,eligibility_ref=ref(3)),{},"rule",None,"conditions absent"),(p,{"authority_ref":None},"rule",None,"role absent")])
 def test_K01_five(self):
  a=dict(scope=S,object_ref="fixture:object",claim_key="fixture:claim",field="fixture:field",value=10,date=N-100,source_ref=ref(1),revision=1,modality="reported");b=change(a,value=20,date=N-1,source_ref=ref(2),revision=2,modality="official_statement")
  p=dict(old=a,new=b,exact_relation_ref=ref(3))
  self.five("K01",[(p,{},"current_value",20,"followup"),(change(p,new=change(b,claim_key="fixture:other")),{},"rule",None,"different claim"),(change(p,new=change(b,date=N-200)),{},"rule",None,"stale"),(change(p,new=change(b,value=10)),{},"rule",None,"no change"),(change(p,exact_relation_ref="fixture:missing"),{},"rule",None,"relation absent")])
 def test_K08_five(self):
  a=dict(scope=S,object_ref="fixture:object",claim_key="fixture:claim",field="fixture:field",value=10,date=N-100,source_ref=ref(1),revision=1,modality="reported");b=change(a,value=20,date=N-1,source_ref=ref(2),revision=2,modality="correction")
  p=dict(old=a,new=b,exact_relation_ref=ref(3))
  self.five("K08",[(p,{},"previous_claim_suppressed",True,"correction"),(change(p,new=change(b,modality="reported")),{},"rule",None,"not correction"),(change(p,new=change(b,scope="pc:other")),{},"rule",None,"cross scope"),(change(p,new=change(b,revision=1)),{},"rule",None,"stale revision"),(change(p,exact_relation_ref=ref(1)),{},"rule",None,"same source")])
if __name__=="__main__":unittest.main()
