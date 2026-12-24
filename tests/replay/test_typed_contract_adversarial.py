"""Mutation holdout over all 70 typed-rule entry points.
Seed each positive from its qualification test, then perturb independently.
"""
import copy,runpy,unittest,time
from cases.brief.dependencies import digest
from radar_v1.rules.fixture_dispatch import evaluate_batch,ROUTES
MODULES=("context_notice_rules","community_extension_matrix","media_extension_matrix","analysis_extension_matrix","auction_extension_matrix","market_extension_matrix","official_extension_matrix","gameplay_extension_matrix","incident_extension_matrix")
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def collect_positive():
 captured={}
 for mod in MODULES:
  ns=runpy.run_path("tests/replay/test_"+mod+".py")
  cls=next(v for v in ns.values() if isinstance(v,type) and issubclass(v,unittest.TestCase) and v is not unittest.TestCase)
  names=[n for n in dir(cls) if n.startswith("test_")]
  gl=getattr(cls,names[0]).__globals__;name="run" if mod=="official_extension_matrix" else "result";original=gl[name]
  def hook(rule,payload,**kw):
   v=original(rule,payload,**kw)
   if v.get("rule")==rule and v.get("state")=="research" and rule not in captured:
    if name=="run":
     row=gl["row"](rule,payload,**kw);refs=gl["REFS"]
    else:
     row=dict(mode="synthetic",rule=rule,scope=gl["S"],object_ref="fixture:object",revision=1,source_refs=sorted(gl["R"]),authority_ref=gl["AUTH"],payload=copy.deepcopy(payload));row.update(copy.deepcopy(kw));seal(row);refs=gl["R"]|{gl["AUTH"]}
    captured[rule]=(copy.deepcopy(row),set(refs),gl["N"])
   return v
  gl[name]=hook
  try:
   for method in names:getattr(cls(method),method)()
  finally:gl[name]=original
 return captured
def request(row,refs,now,other=None):
 return evaluate_batch([row]+(other or []),now=now,current_refs=refs,mode="synthetic")["results"][0]["decision"]
def mutate(row):
 # Replace entire payload fields; nested representative leaves also receive
 # mismatched JSON types. Optional fields may legitimately remain valid.
 p=row["payload"]
 for key in p:
  for bad in (None,[],{},True,"__invalid_fixture__"):
   q=copy.deepcopy(row);q["payload"][key]=bad;yield seal(q)
  v=p[key]
  if isinstance(v,dict) and v:
   for sub in list(v)[:4]:
    q=copy.deepcopy(row);q["payload"][key][sub]=[];yield seal(q)
  elif isinstance(v,list) and v:
   q=copy.deepcopy(row);q["payload"][key][0]=None;yield seal(q)
   if isinstance(v[0],dict) and v[0]:
    for sub in list(v[0])[:3]:
     q=copy.deepcopy(row);q["payload"][key][0][sub]={};yield seal(q)
def sweep(captured):
 total=blocked=accepted=0;t=time.perf_counter()
 for rule,(row,refs,now) in sorted(captured.items()):
  for q in mutate(row):
   result=request(q,refs,now)
   assert result.get("rule") in (None,rule),(rule,result)
   assert result["publication_ready"] is False
   total+=1
   if result.get("rule") is None:blocked+=1
   else:accepted+=1
 return dict(total=total,withheld=blocked,still_well_formed_or_partial=accepted,elapsed_ms=round((time.perf_counter()-t)*1000,3))
class Adversarial(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.captured=collect_positive()
 def test_all_typed_positive_and_envelope_gates(self):
  self.assertEqual(set(self.captured),set(ROUTES))
  for rule,(row,refs,now) in self.captured.items():
   with self.subTest(rule=rule):
    self.assertEqual(request(row,refs,now)["rule"],rule)
    q=copy.deepcopy(row);q["digest"]="0"*64;self.assertIsNone(request(q,refs,now)["rule"])
    missing=set(refs);missing.remove(row["source_refs"][0]);self.assertIsNone(request(row,missing,now)["rule"])
    bad=copy.deepcopy(row);bad["payload"]=None;seal(bad);self.assertIsNone(request(bad,refs,now)["rule"])
    bad["revision"]+=1;seal(bad);r=request(row,refs,now,other=[bad]);self.assertIsNone(r["rule"])
 def test_optional_proof_fields_cannot_be_invalid(self):
  for rule,field in (("F10","correction_ref"),("G07","decision_ref"),("H08","support_ref"),("H09","launch_ref"),("H10","support_ref"),("K11","disjoint_group_proof_ref")):
   row,refs,now=self.captured[rule];q=copy.deepcopy(row);q["payload"][field]={};seal(q)
   with self.subTest(rule=rule):self.assertIsNone(request(q,refs,now)["rule"])
 def test_nested_mutation_sweep(self):
  r=sweep(self.captured);self.assertGreater(r["total"],2000);self.assertEqual(r["withheld"]+r["still_well_formed_or_partial"],r["total"])
if __name__=="__main__":unittest.main()
