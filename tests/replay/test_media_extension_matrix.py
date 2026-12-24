import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.media_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,101)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
class MediaMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_J05_five(self):
  r=dict(ref=ref(4),scope=S,channel="fixture:channel",recorded_at=N-20,published_at=N-10,episode_hash="a"*64,prior_hash="b"*64,freshness_ref=ref(5))
  p=dict(author_channel="fixture:channel",channel_ref=ref(1),old_game_ref=ref(2),last_prior_at=N-1000,return_plan_ref=ref(3),plan_at=N-100,new_recording=r,episode_relation="new_game_recording")
  self.five("J05",[(p,{},"return_state","fixture_new_recording_observed","new game episode"),(change(p,new_recording=None,episode_relation="unconfirmed"),{},"return_state","announced_plan","plan"),(change(p,new_recording=change(r,episode_hash=r["prior_hash"])),{},"rule",None,"old clip"),(change(p,new_recording=change(r,channel="fixture:other")),{},"rule",None,"different channel"),(change(p,new_recording=change(r,recorded_at=N-500)),{},"rule",None,"before plan")])
 def test_J06_five(self):
  p=dict(poll_ref=ref(1),channel_ref=ref(2),question="Какой режим?",snapshot_at=N-5,sample_kind="channel_respondents",total_votes=10,options=[dict(option_ref="fixture:one",votes=3),dict(option_ref="fixture:two",votes=7)],multiple_choice=False)
  self.five("J06",[(p,{},"sample","channel_respondents_only","scoped sample"),(change(p,total_votes=11),{},"rule",None,"denominator mismatch"),(change(p,total_votes=0),{},"rule",None,"zero denominator"),(change(p,sample_kind="all_players"),{},"rule",None,"unsupported population"),(change(p,multiple_choice=True,options=[dict(option_ref="fixture:one",votes=8),dict(option_ref="fixture:two",votes=9)]),{},"multiple_choice",True,"multiple answers")])
  self.assertFalse(result("J06",p)["all_players_inference"])
 def test_J07_five(self):
  a=dict(scope=S,episode="fixture:ep",build="fixture:version",content_hash="a"*64,published_at=N-2000,ref=ref(1));b=change(a,published_at=N-10,ref=ref(2))
  p=dict(old=a,reposted=b,match_ref=ref(3),freshness_claim_ref=ref(4))
  self.five("J07",[(p,{},"reuse","exact_episode_reuse","exact reuse"),(change(p,reposted=change(b,content_hash="b"*64)),{},"rule",None,"different content"),(change(p,reposted=change(b,build="fixture:other")),{},"rule",None,"different version"),(change(p,reposted=change(b,published_at=N-3000)),{},"rule",None,"wrong chronology"),(change(p,match_ref=ref(2)),{},"rule",None,"no distinct match source")])
 def test_J08_five(self):
  a=dict(position="supports_decision",statement_ref=ref(2),evidence_refs=[ref(3)],answer_state="not_observed",answer_ref=None,at=N-10);b=change(a,position="disputes_decision",statement_ref=ref(4),evidence_refs=[ref(5)],answer_state="answered",answer_ref=ref(6))
  p=dict(decision_ref=ref(1),decision_at=N-100,positions=[a,b],decision_state="issued")
  self.five("J08",[(p,{},"fact_dispute_resolved",False,"balanced reported positions"),(change(p,positions=[a]),{},"rule",None,"one side"),(change(p,positions=[a,change(b,at=N-1000)]),{},"rule",None,"pre decision"),(change(p,positions=[a,change(b,statement_ref=a["statement_ref"])]),{},"rule",None,"same source"),(change(p,positions=[a,change(b,answer_ref=None)]),{},"rule",None,"answer absent")])
 def test_J09_five(self):
  p=dict(tip_ref=ref(1),submitted_at=N-10,permission_state="explicit_fixture_permission",permission_ref=ref(2),original_ref=ref(3),origin_check_ref=ref(4),origin_state="independent_original_confirmed",official_claim=False)
  self.five("J09",[(p,{},"tip_state","fixture_origin_verified","permission and origin"),(change(p,permission_state="unknown",permission_ref=None),{},"tip_state","permission_required","permission unknown"),(change(p,permission_state="denied"),{},"tip_state","do_not_use","denied"),(change(p,origin_state="unknown",original_ref=None,origin_check_ref=None),{},"tip_state","origin_unverified","unverified origin"),(change(p,official_claim=True),{},"rule",None,"reader not authority")])
 def test_J10_five(self):
  a=dict(message_ref="fixture:m1",channel_ref="fixture:c1",scope=S,content_hash="a"*64,published_at=N-100,ref=ref(1))
  b=change(a,message_ref="fixture:m2",channel_ref="fixture:c2",published_at=N-50,ref=ref(2),parent_message_ref=a["message_ref"],new_fact_count=0)
  c=change(b,message_ref="fixture:m3",channel_ref="fixture:c3",published_at=N-10,ref=ref(3),parent_message_ref=b["message_ref"])
  p=dict(original=a,copies=[b,c],window_start=N-100,window_end=N,prior_copy_count=1)
  self.five("J10",[(p,{},"new_copies",1,"propagation"),(change(p,copies=[b,b,c]),{},"copy_count",2,"duplicate not additional"),(change(p,copies=[b,change(c,new_fact_count=1)]),{},"rule",None,"new information"),(change(p,copies=[b,change(c,parent_message_ref="fixture:missing")]),{},"rule",None,"unlinked"),(change(p,copies=[b,change(c,scope="pc:other")]),{},"rule",None,"cross-scope")])
  r=result("J10",p);self.assertFalse(r["new_story_created"]);self.assertFalse(r["independent_confirmation_added"])
if __name__=="__main__":unittest.main()
