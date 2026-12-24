import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.analysis_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,151)};AUTH="fixture:authority";W=7*86400
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
class AnalysisMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_K02_five(self):
  def case(i,t,seconds):return dict(case_ref=f"fixture:case{i}",scope=S,rule_version="fixture:version",case_type="moderation_sanction",decision_ref=ref(i),at=t,duration_seconds=seconds,state="fixture_final_decision")
  a=[case(i,N-W-i,100+i) for i in range(1,6)];b=[case(i,N-i,200+i) for i in range(6,11)]
  p=dict(rule_ref=ref(20),rule_version="fixture:version",case_type="moderation_sanction",start=N-2*W,middle=N-W,end=N,complete=True,before=a,after=b)
  self.five("K02",[(p,{},"after_median_seconds",[208,1],"comparable periods"),(change(p,after=b[:-1]),{},"rule",None,"insufficient"),(change(p,after=[change(b[0],rule_version="fixture:other")]+b[1:]),{},"rule",None,"different version"),(change(p,complete=False),{},"rule",None,"incomplete"),(change(p,after=[change(b[0],scope="pc:other")]+b[1:]),{},"rule",None,"other scope")])
 def test_K03_five(self):
  def lot(i,amount):return dict(lot_ref=f"fixture:lot{i}",round=1,scope=S,currency="VC$",asset_class="fixture:class",status="final",at=N-i,amount=amount,start_price=100,result_ref=ref(i))
  a=[lot(i,100*i) for i in range(1,5)];p=dict(currency="VC$",asset_class="fixture:class",week_start=N-W,week_end=N,coverage="bounded_observed",lots=a)
  self.five("K03",[(p,{},"known_comparable_count",4,"four final"),(change(p,lots=a[:3]+[change(a[3],status="cancelled",amount=None)]),{},"excluded",{"cancelled":1,"older_round":0},"cancelled excluded"),(change(p,lots=a[:2]),{},"rule",None,"too few"),(change(p,lots=a[:2]+[change(a[2],currency="SA$"),change(a[3],asset_class="fixture:other")]),{},"rule",None,"not comparable"),(change(p,lots=a+[change(a[-1],round=2,status="cancelled",amount=None,result_ref=ref(5))]),{},"known_comparable_count",3,"new round cancels older")])
  self.assertEqual(result("K03",p)["top"][0]["ratio"],[4,1])
 def test_K04_five(self):
  a=dict(scope=S,version="fixture:v",state="observed_live",at=N-10,ref=ref(1));b=change(a,scope="pc:other",state="announced",ref=ref(2))
  p=dict(feature="fixture:object",version="fixture:v",configured_scopes=[S,"pc:other","pc:third"],observations=[a,b],as_of=N,coverage_ref=ref(3))
  self.five("K04",[(p,{},"coverage_count",2,"two known one unknown"),(change(p,observations=[a,change(b,version="fixture:other")]),{},"coverage_count",1,"other version unknown"),(change(p,observations=[a,change(b,scope="pc:missing")]),{},"rule",None,"unknown server"),(change(p,observations=[a,change(a,state="announced",ref=ref(4))]),{},"state","conflict","same timestamp"),(change(p,configured_scopes=[S,"pc:other"],observations=[a,change(b,state="observed_live")]),{},"rule",None,"no difference")])
 def test_K05_five(self):
  def day(i,t,v):return dict(scope=S,provider="fixture:p",conditions="fixture:cnd",metric="median_listing_price",unit="VC$",day=t,value=v,ref=ref(i),complete=True)
  a=[day(i+1,N-2*W+(i+1)*86400,100) for i in range(7)];b=[day(i+8,N-W+(i+1)*86400,120) for i in range(7)]
  p=dict(update_ref=ref(20),metric="median_listing_price",provider="fixture:p",conditions="fixture:cnd",unit="VC$",start=N-2*W,middle=N-W,end=N,stable_source=True,before=a,after=b,external_factors=[],factor_coverage="unknown")
  self.five("K05",[(p,{},"delta",[20,1],"comparable week"),(change(p,after=b[:-1]),{},"rule",None,"missing day"),(change(p,stable_source=False),{},"rule",None,"source changed"),(change(p,after=[change(b[0],day=b[1]["day"])]+b[1:]),{},"rule",None,"duplicate day"),(change(p,after=[change(b[0],unit="SA$")]+b[1:]),{},"rule",None,"mixed currency")])
  self.assertFalse(result("K05",p)["causation_verified"])
 def test_K06_five(self):
  p=dict(promise_ref=ref(1),promise_key="fixture:promise",original_deadline=N-100,correction=None,completion=None,last_checked_at=N-1)
  a=dict(previous_ref=ref(1),new_deadline=N+100,ref=ref(2),at=N-50);b=dict(promise_key="fixture:promise",at=N-10,ref=ref(3),state="fixture_completed")
  self.five("K06",[(p,{},"status_as_of","not_observed_as_of","no proof not failure"),(change(p,correction=a),{},"status_as_of","extended_announced","extension"),(change(p,completion=b),{},"status_as_of","fixture_completion_observed","completion"),(change(p,correction=change(a,previous_ref=ref(4))),{},"rule",None,"wrong promise"),(change(p,completion=change(b,promise_key="fixture:other")),{},"rule",None,"other completion")])
 def test_K07_five(self):
  def t(i):return dict(topic_ref=f"fixture:t{i}",question_key="fixture:q",mechanic="fixture:object",version="fixture:v",scope=S,ref=ref(i))
  a=[t(i) for i in range(1,4)];b=dict(question_key="fixture:q",mechanic="fixture:object",version="fixture:v",scope=S,answer_ref=ref(5),state="confirmed_fixture_answer",revision=1)
  p=dict(mechanic="fixture:object",version="fixture:v",topics=a,answers=[b])
  self.five("K07",[(p,{},"faq",[dict(question_key="fixture:q",unique_topics=3,answer_ref=ref(5),version="fixture:v")],"FAQ"),(change(p,topics=[a[0],a[0],a[1]]),{},"rule",None,"duplicate"),(change(p,answers=[change(b,version="fixture:old")]),{},"rule",None,"old version"),(change(p,answers=[b,change(b,state="withdrawn",revision=2,answer_ref=ref(6))]),{},"rule",None,"withdrawn"),(change(p,answers=[b,change(b,answer_ref=ref(6))]),{},"state","conflict","same revision")])
 def test_K09_five(self):
  a=dict(event_key="fixture:e1",scope=S,deadline=N+100,timezone_offset_min=240,ref=ref(1),revision=1,state="announced");b=change(a,event_key="fixture:e2",scope="pc:other",deadline=N+200,ref=ref(2))
  p=dict(window_start=N,window_end=N+1000,entries=[a,b])
  self.five("K09",[(p,{},"entries",[a,b],"ordered"),(change(p,entries=[a,change(b,deadline=N-1)]),{},"entries",[a],"expired removed"),(change(p,entries=[a,b,change(a,ref=ref(3),state="cancelled",revision=2)]),{},"entries",[b],"cancelled removed"),(change(p,entries=[a,change(b,timezone_offset_min=999)]),{},"rule",None,"bad timezone"),(change(p,entries=[a,b,change(a,ref=ref(3),deadline=N+300)]),{},"state","conflict","same revision")])
 def test_K10_five(self):
  p=dict(case_ref="fixture:object",last_stage="awaiting_result",last_observed_at=N-1000,last_ref=ref(1),check_refs=[ref(2)],minimum_wait_seconds=600,importance="high",resolved=False)
  self.five("K10",[(p,{},"queue","follow_up_only","due"),(change(p,last_observed_at=N-100),{},"rule",None,"not due"),(change(p,resolved=True),{},"rule",None,"resolved"),(change(p,check_refs=[]),{},"rule",None,"unavailable check"),(change(p,case_ref="fixture:other"),{},"rule",None,"other event")])
  self.assertFalse(result("K10",p)["news_created"])
 def test_K11_five(self):
  a=dict(group_key="fixture:g1",scope=S,eligibility_ref=ref(4),count=100,count_ref=ref(5));b=change(a,group_key="fixture:g2",count=200,eligibility_ref=ref(6),count_ref=ref(7))
  p=dict(official_ref=ref(1),conditions_ref=ref(2),discussion_snapshot_ref=ref(3),discussion_count=5,groups=[a,b],disjoint_group_proof_ref=ref(8))
  self.five("K11",[(p,{},"confirmed_count",300,"disjoint counts"),(change(p,disjoint_group_proof_ref=None),{},"confirmed_count",None,"possible overlap"),(change(p,groups=[a,change(b,count=None,count_ref=None)]),{},"confirmed_count",None,"unknown audience"),(change(p,discussion_count=100),{},"rule",None,"not overlooked"),(change(p,groups=[a,a]),{},"rule",None,"same group")])
 def test_K12_five(self):
  a=dict(event_key="fixture:e1",scope=S,revision=1,at=N-100,ref=ref(1),state="current",reason="official_change",corrects_ref=None);b=change(a,event_key="fixture:e2",at=N-10,ref=ref(2));c=change(a,revision=2,at=N-20,ref=ref(3),state="corrected",reason="important_correction",corrects_ref=ref(1))
  p=dict(period_start=N-1000,period_end=N,events=[a,b,c],max_items=3)
  self.five("K12",[(p,{},"items",[c,b],"correction first"),(change(p,events=[a,b,change(c,corrects_ref=ref(2))]),{},"items",[b],"unbound correction excluded"),(change(p,events=[a,b,change(c,state="withdrawn")]),{},"items",[b],"withdrawn"),(change(p,max_items=1),{},"items",[c],"bounded digest"),(change(p,events=[a,b,change(a,ref=ref(4))]),{},"state","conflict","same revision conflict")])
 def test_K13_five(self):
  def case(i,state):return dict(case_ref=f"fixture:case{i}",scope=S,rule_version="fixture:v",at=N-i,state=state,ref=ref(i))
  a=[case(1,"upheld"),case(2,"changed"),case(3,"pending"),case(4,"withdrawn"),case(5,"unknown")]
  p=dict(rule_version="fixture:v",case_type="appeal",period_start=N-100,period_end=N,cases=a,complete=False)
  self.five("K13",[(p,{},"changed_fraction",[1,2],"completed denominator"),(change(p,cases=a[2:]),{},"changed_fraction",None,"zero completed"),(change(p,cases=[a[0],a[0]]),{},"rule",None,"duplicate"),(change(p,cases=[change(a[0],rule_version="fixture:other")]),{},"rule",None,"other rule"),(change(p,cases=[change(a[0],scope="pc:other")]),{},"rule",None,"other scope")])
 def test_K14_five(self):
  def case(i,t,delay,kind="substantive"):return dict(case_ref=f"fixture:case{i}",scope=S,case_type="complaint",filed_at=t,response_at=t+delay if delay is not None else None,response_kind=kind,ref=ref(i))
  a=[case(i,N-1000-i,10*i) for i in range(1,4)]+[case(4,N-1100,None,"open")]
  b=[case(i,N-500-i,10*i) for i in range(5,8)]+[case(8,N-400,1,"autoack")]
  p=dict(case_type="complaint",start=N-2000,middle=N-1000,end=N,before=a,after=b,coverage_complete=True)
  self.five("K14",[(p,{},"after",dict(median_seconds=[60,1],p90_seconds=70,substantive_n=3,open_n=0,autoack_n=1,unknown_n=0),"response statistics"),(change(p,before=a[:2]+a[3:]),{},"rule",None,"insufficient substantive"),(change(p,after=b[:3]+[change(b[-1],case_type="appeal")]),{},"rule",None,"mixed case type"),(change(p,coverage_complete=False),{},"rule",None,"incomplete"),(change(p,after=b[:3]+[change(b[-1],response_at=N+1)]),{},"rule",None,"future response")])
if __name__=="__main__":unittest.main()
