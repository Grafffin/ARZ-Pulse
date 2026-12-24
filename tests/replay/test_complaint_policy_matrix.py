import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.complaint_evidence import complaint_policy
N=1798104600;S="pc:fixture";CASE="fixture:case";MEASURE="fixture:measure";SUB="fixture:subject"
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def r(rev,kind,payload,*,at=None,role=None,authority=None,scope=S,case=CASE,measure=MEASURE,subject=SUB,actor=None):
 role=role or ("applicant" if kind=="allegation" else "listing" if kind=="listing" else "participant" if kind in ("incident","related_case") else "decision_author")
 return seal(dict(mode="synthetic",scope=scope,case_ref=case,measure_ref=measure,revision=rev,subject_ref=subject,actor_ref=actor or ("fixture:applicant" if role=="applicant" else "fixture:author"),role=role,kind=kind,at=at if at is not None else N-100+rev,
                  source_ref=f"{case}:{measure}:{rev}",authority_ref=("fixture:role" if role=="decision_author" else None) if authority is None else authority,payload=payload))
def orig(**kw):
 p=dict(sanction_kind="ban",duration=30,unit="days",reason="Игровая причина A",rule_id="2.3",rule_version="fixture:rule1",occurred_at=N-200,item_refs=["fixture:item1","fixture:item2"])
 payload=kw.pop("payload",{});p.update(payload);return r(1,"allegation",p,**kw)
def decision(rev=2,outcome="rejected",scope_type="complaint",previous=None,reason=None,**kw):return r(rev,"decision",dict(outcome=outcome,scope=scope_type,reason=reason,previous_ref=previous),**kw)
def listing(rev=2,**kw):
 p=dict(status="closed",original_id=None,reply_id=None,availability="not_observed",prefix_outcome="unknown");p.update(kw);return r(rev,"listing",p)
def run(rows,**kw):return complaint_policy(rows,now=N,**kw)
def event(rows,code,**kw):
 return next((e for c in run(rows,**kw)["cards"] for e in c["events"] if e["rule"]==code),None)
def has(rows,code,**kw):return event(rows,code,**kw) is not None
class ComplaintMatrix(unittest.TestCase):
 def five(self,code,scenarios):
  for rows,expected,name in scenarios:
   with self.subTest(rule=code,name=name):self.assertEqual(has(rows,code),expected)
 def test_A01_five(self):
  self.five("A01",[([orig()],True,"ban statement"),([orig(payload={"duration":None,"unit":None})],True,"unknown duration attributed"),([orig(payload={"sanction_kind":"mute"})],False,"not ban"),([orig(role="decision_author")],False,"not applicant"),([orig(at=N+1)],False,"future")])
  self.assertEqual(event([orig()],"A01")["state"],"attributed_allegation")
 def test_A02_five(self):
  a=orig();e=dict(rule_id="2.3",world="pc:world",server_key=S,occurred_at=N-200,time_precision="second",case_ref=CASE,subject_ref=SUB,kind="ban",duration_value=30,duration_unit="days",repeat_offense=None)
  v=dict(rule_id="2.3",version="fixture:rule1",world="pc:world",server_key=S,effective_from=N-86400,effective_to=None,doc_key="fixture:rules1",source_token="a"*64,evidence_ref="evd:rule1",kind="ban",unit="days",minimum=3,maximum=7,exception=None)
  def result(e_=e,v_=v,tokens=None):
   return event([a],"A02",rule_events={(S,CASE,MEASURE):e_},rule_versions=[v_],current_tokens={"fixture:rules1":"a"*64} if tokens is None else tokens)
  for e_,v_,tokens,state,name in [(e,v,None,"apparent_discrepancy","ordinary range"),(e,dict(v,exception=dict(type="repeat_offense",minimum=7,maximum=30,unit="days")),None,"unclear","repeat unknown"),(e,dict(v,maximum=31),None,None,"within"),(dict(e,server_key="pc:other"),v,None,None,"other server"),(e,v,{},"unclear","stale rule")]:
   with self.subTest(name=name):
    x=result(e_,v_,tokens);self.assertEqual(x["state"] if x else None,state);self.assertFalse(x and x["violation_verified"])
 def test_A03_five(self):
  self.five("A03",[([orig(),decision(reason="Игровая причина B")],True,"different reason"),([orig(),decision(reason="Игровая причина A")],False,"same"),([orig(),decision(reason=None)],False,"unknown"),([orig(),decision(reason="B",authority="")],False,"authority missing"),([orig(payload={"reason":None}),decision(reason="B")],False,"claim reason absent")])
 def test_A04_five(self):
  a=orig();b=decision();c=decision(3,"accepted",previous=b["source_ref"])
  self.five("A04",[([a,b,c],True,"direct correction"),([a,b,decision(3,"accepted")],False,"unlinked"),([a,b,decision(3,"accepted",previous="fixture:other")],False,"wrong link"),([a,b,decision(3,"accepted",previous=b["source_ref"],authority="")],False,"authority"),([a,b,decision(3,"accepted",scope_type="sanction",previous=b["source_ref"])],False,"different scope")])
  self.assertEqual(run([a,b,c])["cards"][0]["superseded_refs"],[b["source_ref"]])
 def test_A05_five(self):
  a=orig();err=r(2,"error_ack",dict(reason="Ошибка"))
  fix=r(3,"revoked",dict(reason="Исправлено",original_ref=a["source_ref"]))
  self.five("A05",[([a,err],True,"ack only"),([a,err,fix],True,"separate removal"),([a,fix],False,"no acknowledgement"),([a,r(2,"error_ack",dict(reason="Ошибка"),authority="")],False,"no authority"),([a,r(2,"error_ack",dict(reason="Ошибка"),role="applicant")],False,"applicant")])
  self.assertFalse(event([a,err],"A05")["revocation_statement"]);self.assertTrue(event([a,err,fix],"A05")["revocation_statement"]);self.assertFalse(event([a,err,fix],"A05")["execution_verified"])
 def test_A06_five(self):
  a=orig()
  def revoke(ref=a["source_ref"],**kw):return r(2,"revoked",dict(reason="Уточнение",original_ref=ref),**kw)
  self.five("A06",[([a,revoke()],True,"linked revoke"),([a,revoke("fixture:other")],False,"other measure"),([a,revoke(authority="")],False,"unverified"),([revoke()],False,"original missing"),([a,decision(outcome="accepted")],False,"complaint accepted not lifted")])
  self.assertFalse(event([a,revoke()],"A06")["execution_verified"])
 def test_A07_five(self):
  a=orig()
  def change(**kw):
   p=dict(before=30,after=7,before_unit="days",after_unit="days",original_ref=a["source_ref"],effective_from=N-200);p.update(kw);return r(2,"duration_changed",p)
  self.five("A07",[([a,change()],True,"30 to 7"),([a,change(after=720,after_unit="hours")],False,"same duration"),([a,change(before=29)],False,"wrong original"),([a,change(original_ref="fixture:other")],False,"other measure"),([a,change(after=168,after_unit="hours")],True,"unit converted")])
  self.assertEqual(event([a,change()],"A07")["new_end"],N-200+7*86400);self.assertFalse(event([a,change()],"A07")["revoked"])
 def test_A08_five(self):
  a=orig()
  good=[dict(item_ref="fixture:item1",outcome="accepted"),dict(item_ref="fixture:item2",outcome="rejected")]
  def items(v=good,**kw):return r(2,"item_decisions",dict(items=v),**kw)
  self.five("A08",[([a,items()],True,"separate decisions"),([a,items(good[:1])],False,"single"),([a,items([good[0],dict(good[1],item_ref="fixture:other")])],False,"unbound item"),([a,items([good[0],dict(good[1],item_ref="fixture:item1")])],False,"duplicate item"),([a,items(authority="")],False,"authority")])
  self.assertIsNone(event([a,items()],"A08")["overall_outcome"])
 def test_A09_five(self):
  a=orig();b=decision();c=decision(3,"accepted")
  self.five("A09",[([a,b,c],True,"opposing decisions"),([a,b,decision(3,"accepted",previous=b["source_ref"])],False,"direct replacement"),([a,b,listing(3,reply_id=b["source_ref"],prefix_outcome="accepted",availability="observed")],True,"prefix mismatch"),([a,b,listing(3,reply_id="fixture:other",prefix_outcome="accepted",availability="observed")],False,"wrong post"),([a,b,decision(3,"upheld",scope_type="sanction")],False,"different scope")])
  self.assertIsNone(run([a,b,c])["cards"][0]["current_outcome"])
 def test_A10_five(self):
  a=orig()
  def pend(deadline=None,**kw):return r(2,"review_pending",dict(deadline=deadline),**kw)
  self.five("A10",[([a,pend(N+10)],True,"waiting"),([a,pend(N-1)],True,"deadline observed no answer"),([a,pend()],True,"unknown deadline"),([a,pend(),decision(3)],False,"later decision"),([a,pend(role="applicant")],False,"request not promise")])
  self.assertEqual(event([a,pend(N-1)],"A10")["state"],"deadline_passed_observed_no_decision")
 def test_A11_five(self):
  a=orig();b=orig(case="fixture:othercase",measure="fixture:measure2",subject="fixture:subject2")
  def link(**kw):
   p=dict(target_case="fixture:othercase",target_measure="fixture:measure2",target_subject="fixture:subject2",target_scope=S,relation="counterclaim");p.update(kw);return r(2,"related_case",p)
  self.five("A11",[([a,b,link()],True,"explicit distinct counterclaim"),([a,link()],False,"target absent"),([a,b,link(target_subject=SUB)],False,"wrong party"),([a,b,link(target_scope="pc:other")],False,"wrong scope"),([a,b,link(target_measure="fixture:bad")],False,"wrong measure")])
  self.assertFalse(event([a,b,link()],"A11")["merge_allowed"])
 def test_A12_five(self):
  a=orig();b=decision()
  self.five("A12",[([a,listing()],True,"closed no post"),([a,listing(availability="access_denied",reply_id="fixture:reply")],True,"access denied"),([a,listing(status="open")],False,"open"),([a,b,listing(3,reply_id=b["source_ref"],availability="observed")],False,"actual response"),([a,b,listing(3,reply_id="fixture:other",availability="observed")],True,"wrong selected post")])
  self.assertIsNone(event([a,listing()],"A12")["overall_outcome"])
 def test_A13_five(self):
  a=orig();b=orig(case="fixture:case2",subject="fixture:subject2");i=r(2,"incident",dict(incident_ref="fixture:incident"));j=r(2,"incident",dict(incident_ref="fixture:incident"),case="fixture:case2",subject="fixture:subject2")
  for rows,expected,name in [([a,b,i,j],True,"two subjects"),([a,i,i],False,"duplicate"),([a,b,i,r(2,"incident",dict(incident_ref="fixture:other"),case="fixture:case2",subject="fixture:subject2")],False,"other incident"),([a,i,b,r(2,"incident",dict(incident_ref="fixture:incident"),case="fixture:case2",subject=SUB)],False,"same subject"),([a,i,b,r(2,"incident",dict(incident_ref="fixture:incident"),case="fixture:case2",subject="fixture:subject2",scope="pc:other")],False,"different server")]:
   with self.subTest(name=name):self.assertEqual(bool(run(rows)["incident_summaries"]),expected)
  self.assertEqual(run([a,b,i,j])["incident_summaries"][0]["unresolved_cases"],2)
 def test_A14_five(self):
  a=[orig(case=f"fixture:case{i}",subject=f"fixture:subject{i}") for i in range(3)]
  base=seal(dict(mode="synthetic",scope=S,rule_id="2.3",rule_version="fixture:rule1",window_seconds=600,counts=[1]*20))
  for rows,b,expected,name in [(a,base,True,"surge"),(a[:2],base,False,"too few"),(a,seal(dict(base,counts=[1]*19)),False,"baseline insufficient"),(a,seal(dict(base,rule_version="fixture:other")),False,"different version"),(a,seal(dict(base,scope="pc:other")),False,"different server")]:
   with self.subTest(name=name):self.assertEqual(bool(run(rows,baseline=b)["surges"]),expected)
  self.assertFalse(run(a,baseline=base)["surges"][0]["mass_sanction_verified"])
 def test_A15_five(self):
  a=orig()
  def staff(subject="fixture:staff",**kw):return r(2,"staff_action",dict(staff_subject=subject,measure="Игровое взыскание",reason="Уточнение"),**kw)
  self.five("A15",[([a,staff()],True,"separate staff"),([a,staff(SUB)],False,"same subject"),([a,staff(authority="")],False,"authority"),([a,staff(role="applicant")],False,"wrong role"),([a,staff("unknown")],False,"no ID")])
  self.assertFalse(event([a,staff()],"A15")["sanction_outcome_inferred"])
 def test_A16_five(self):
  a=orig();b=r(2,"compensation_announced",dict(amount=100,currency="SA$",recipient=SUB))
  def receipt(**kw):
   p=dict(amount=100,currency="SA$",recipient=SUB,announcement_ref=b["source_ref"]);p.update(kw);return r(3,"compensation_received",p)
  scenarios=[([a,b],None,"promised only"),([a,b,receipt()],100,"bound receipt statement"),([a,b,receipt(currency="VC$")],None,"wrong currency"),([a,b,receipt(recipient="fixture:other")],None,"wrong recipient"),([a,b,receipt(announcement_ref="fixture:bad")],None,"wrong announcement")]
  for rows,amount,name in scenarios:
   with self.subTest(name=name):
    x=event(rows,"A16");self.assertIsNotNone(x);self.assertEqual(x["amount"],amount);self.assertFalse(x["execution_verified"])
if __name__=="__main__":unittest.main()
