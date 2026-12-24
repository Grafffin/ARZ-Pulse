import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.rule_documents import document_policy
N=1798104600;S="pc:fixture"
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def doc(rev,kind,payload,*,start=None,previous=None,scope=S,document="fixture:rules",clause="2.3",authority="fixture:role",end=None):
 return seal(dict(mode="synthetic",scope=scope,document_id=document,rule_key="fixture:rule1",clause_id=clause,version=f"fixture:v{rev}",kind=kind,announced_at=N-100+rev,effective_from=start if start is not None else N-100+rev,effective_to=end,authority_ref=authority,source_ref=f"fixture:doc:{document}:{rev}",previous_ref=previous,payload=payload))
def rule(rev,text,**kw):return doc(rev,"rule_text",dict(text=text,transition_end=kw.pop("transition_end",None)),**kw)
def run(rows,**kw):return document_policy(rows,now=N,**kw)
def get(rows,code,**kw):return next((r for c in run(rows,**kw)["cards"] for r in c["events"] if r["rule"]==code),None)
class DocumentMatrix(unittest.TestCase):
 def five(self,code,scenarios):
  for rows,kw,expected,name in scenarios:
   with self.subTest(rule=code,name=name):self.assertEqual(get(rows,code,**kw) is not None,expected)
 def test_E01_five(self):
  a=rule(1,"Срок 3 дня");linked=lambda text,**kw:rule(2,text,previous=a["source_ref"],**kw)
  self.five("E01",[([a,linked("Срок 7 дней")],{},True,"actual text change"),([a,linked("<b>Срок</b> 3 дня")],{},False,"formatting only"),([a,linked("Срок 3 дня",clause="2.4")],{},False,"renumber only"),([a,rule(2,"Срок 7 дней")],{},False,"no link"),([a,linked("Срок 7 дней",scope="pc:other")],{},False,"other scope")])
  self.assertFalse(get([a,linked("Срок 7 дней")],"E01")["harsher_inferred"])
 def test_E02_five(self):
  def exception(level=3,age=10,**kw):return doc(1,"exception",dict(category="Игровая категория",conditions=dict(level=dict(op=">=",value=3),account_days=dict(op=">",value=10)),example_level=level,example_account_days=age),**kw)
  for row,expected,name in [(exception(3,11),True,"boundary"),(exception(2,11),False,"level low"),(exception(3,10),False,"strict age"),(exception(None,11),None,"unknown"),(exception(3,11,start=N+10),None,"future not active")]:
   with self.subTest(name=name):
    x=get([row],"E02");self.assertEqual(x["eligible"] if x else None,expected)
 def test_E03_five(self):
  a=rule(1,"Срок 3 дня")
  def clarification(ref=a["source_ref"],status="interpretation",**kw):return doc(2,"clarification",dict(target_ref=ref,text="Разъяснение в игре",status=status),**kw)
  self.five("E03",[([a,clarification()],{},True,"bound interpretation"),([a,clarification(status="amendment_announced")],{},True,"announced amendment"),([a,clarification("fixture:other")],{},False,"wrong target"),([a,clarification(authority="")],{},False,"no role"),([a,clarification(scope="pc:other")],{},False,"other scope")])
  self.assertFalse(get([a,clarification()],"E03")["rule_replaced"])
 def test_E04_five(self):
  a=doc(1,"application",dict(min_level={"op":">=","value":3},min_account_days={"op":">","value":10},region=S,deadline=N+100,application_ref="fixture:form"))
  for ex,expected,name in [(dict(level=3,account_days=11,region=S),True,"eligible"),(dict(level=2,account_days=11,region=S),False,"low level"),(dict(level=3,account_days=10,region=S),False,"strict boundary"),(dict(level=3,account_days=11,region="pc:other"),False,"region"),(dict(level=3),None,"unknown")]:
   with self.subTest(name=name):self.assertEqual(get([a],"E04",example=ex)["eligible"],expected)
 def test_E05_five(self):
  a=rule(1,"Срок 3 дня",start=N+100,transition_end=N+200)
  self.five("E05",[([a],{},True,"future"),([rule(1,"Срок 3 дня",start=N)],{},False,"effective now"),([rule(1,"Срок 3 дня",start=N-1)],{},False,"past"),([rule(1,"Срок 3 дня",start=N+100,authority="")],{},False,"authority"),([rule(1,"Срок 3 дня",start=N+100,transition_end=N+1)],{},False,"invalid transition")])
  self.assertEqual(get([a],"E05")["transition_end"],N+200)
  self.assertEqual(get([a,a],"E05")["reminder_key"],get([a],"E05")["reminder_key"])
 def test_E06_five(self):
  a=rule(1,"Срок 3 дня")
  self.five("E06",[([a,rule(2,"Срок 7 дней")],{},True,"overlapping documents"),([a,rule(2,"Срок 7 дней",previous=a["source_ref"])],{},False,"explicit replacement"),([a,rule(2,"Срок 3 дня")],{},False,"same meaning exact"),([a,rule(2,"Срок 7 дней",scope="pc:other")],{},False,"other scope"),([a,rule(2,"Срок 7 дней",start=N+100)],{},False,"not effective yet")])
 def test_E07_five(self):
  def procedure(rev,fields,**kw):return doc(rev,"procedure",dict(fields=fields,deadline_days=7,section_ref="fixture:section"),**kw)
  a=procedure(1,["Описание"]);b=procedure(2,["Описание","Игровая дата"],previous=a["source_ref"])
  self.five("E07",[([a,b],{},True,"changed procedure"),([a,procedure(2,["Описание"],previous=a["source_ref"])],{},False,"unchanged"),([a,procedure(2,["Описание","Дата"])],{},False,"no exact prior"),([a,procedure(2,["Описание","Дата"],previous=a["source_ref"],authority="")],{},False,"authority"),([a,procedure(2,["Описание","Дата"],previous=a["source_ref"],start=N+100)],{},True,"future announced")])
  self.assertEqual(get([a,b],"E07")["fields"],["Описание","Игровая дата"])
 def test_E08_five(self):
  def sample(i,after=False,**kw):
   d=dict(mode="synthetic",scope=S,rule_key="fixture:rule1",version="fixture:v1",case_ref=f"fixture:case:{after}:{i}",conditions_key="fixture:conditions1",at=N-(100+i if after else 8*86400+i),outcome="changed" if after else "upheld",independent_origin=f"fixture:origin:{after}:{i}",source_ref=f"fixture:decision:{after}:{i}");d.update(kw);return seal(d)
  a=[sample(i) for i in range(10)];b=[sample(i,True) for i in range(10)]
  for rows,expected,name in [(a+b,True,"comparable windows"),(a+b[:9],False,"insufficient"),(a+[sample(i,True,version="fixture:v2") for i in range(10)],False,"new rule version"),(a+[sample(i,True,conditions_key="fixture:other") for i in range(10)],False,"different conditions"),(a+[sample(i,True,outcome="upheld") for i in range(10)],False,"no change")]:
   with self.subTest(name=name):self.assertEqual(bool(run([],decision_samples=rows)["trends"]),expected)
  self.assertFalse(run([],decision_samples=a+b)["trends"][0]["hidden_order_verified"])
if __name__=="__main__":unittest.main()
