import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.community_extensions import evaluate
N=1798104600;S="pc:fixture";R={f"fixture:r{i}" for i in range(1,101)};AUTH="fixture:authority"
def ref(i):return f"fixture:r{i}"
def result(rule,p,**kw):
 d=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=1,source_refs=sorted(R),authority_ref=AUTH,payload=p);d.update(kw);d["digest"]=digest({k:v for k,v in d.items() if k!="digest"})
 return evaluate(d,now=N,current_refs=R|{AUTH})
def change(p,**kw):q=copy.deepcopy(p);q.update(kw);return q
class CommunityMatrix(unittest.TestCase):
 def five(self,rule,cases):
  for p,kw,field,value,label in cases:
   with self.subTest(rule=rule,label=label):
    r=result(rule,p,**kw);self.assertEqual(r.get(field),value);self.assertFalse(r["publication_ready"])
 def test_I02_five(self):
  a=dict(stage_ref="fixture:s1",planned_at=N-100,state="observed_finished",observed_at=N-80,evidence_ref=ref(4));b=change(a,stage_ref="fixture:s2",planned_at=N-50,state="planned",observed_at=None,evidence_ref=None)
  p=dict(organizer_role="event_organizer",organizer_ref=ref(1),rules_ref=ref(2),schedule_ref=ref(3),stages=[a,b],start_ref=ref(5),actual_start=N-90,final_ref=None)
  self.five("I02",[(p,{},"event_state","fixture_started","observed start"),(change(p,stages=[change(a,state="planned",observed_at=None,evidence_ref=None),b],actual_start=None,start_ref=None),{},"event_state","announced_only","plan"),(change(p,final_ref=ref(6)),{},"rule",None,"premature final"),(change(p,stages=[a,change(b,state="observed_finished",observed_at=N-20,evidence_ref=ref(7))],final_ref=ref(6)),{},"event_state","fixture_finished","finished stages"),(change(p,start_ref=ref(3)),{},"rule",None,"announcement not actual start")])
 def test_I03_five(self):
  m=dict(match_ref="fixture:match",teams=["fixture:t1","fixture:t2"],score=[3,1],result_kind="played",result_ref=ref(3),final=True)
  a=dict(match_ref=m["match_ref"],prior_result_ref=ref(3),teams=m["teams"],state="reversed",decision_ref=ref(4),revised_score=[0,3],revised_kind="technical")
  p=dict(tournament_ref="fixture:object",bracket_ref=ref(1),rules_ref=ref(2),match=m,appeal=None)
  self.five("I03",[(p,{},"current",dict(score=[3,1],kind="played",ref=ref(3)),"final"),(change(p,appeal=a),{},"current",dict(score=[0,3],kind="technical",ref=ref(4)),"technical reversal"),(change(p,appeal=change(a,teams=["fixture:t2","fixture:t3"])),{},"rule",None,"wrong teams"),(change(p,match=change(m,final=False)),{},"rule",None,"not final"),(change(p,appeal=change(a,state="upheld")),{},"state","conflict","uphold contradicts scores")])
 def test_I04_five(self):
  a=dict(scope=S,season="fixture:season",faction_key="fixture:object",at=N-20,value=10,ref=ref(1),complete=True);b=change(a,at=N-5,value=12,ref=ref(2))
  p=dict(metric="territory_count",key="fixture:object",before=a,after=b,reset_at=N-50,reset_ref=ref(3))
  self.five("I04",[(p,{},"delta",2,"two snapshots"),(change(p,after=change(b,season="fixture:other")),{},"rule",None,"new season"),(change(p,after=change(b,scope="pc:other")),{},"rule",None,"other scope"),(change(p,reset_at=N-10),{},"rule",None,"cross reset"),(change(p,after=change(b,complete=False)),{},"rule",None,"partial")])
 def test_I05_five(self):
  p=dict(transition="merge",previous_org="fixture:object",current_org="fixture:new",previous_ref=ref(1),announcement_ref=ref(2),effective_at=N-100,observed_ref=ref(3))
  self.five("I05",[(p,{},"state_detail","fixture_transition_observed","exact merger"),(change(p,observed_ref=None,effective_at=N+100),{},"state_detail","announced_only","future"),(change(p,current_org=p["previous_org"]),{},"rule",None,"same entity"),(change(p,previous_org="fixture:similar"),{},"rule",None,"unrelated organization"),(change(p,observed_ref=ref(2)),{},"rule",None,"announcement not result")])
 def test_I06_five(self):
  p=dict(setting="in_game_rp",document_ref=ref(1),event_ref="fixture:object",roles=["rp_judge","rp_claimant"],outcome="rp_settlement",moderation_claim=False)
  self.five("I06",[(p,{},"label","in_game_rp","RP story"),(change(p,setting="moderation"),{},"rule",None,"not RP"),(change(p,moderation_claim=True),{},"rule",None,"mixed sanction"),(change(p,roles=["rp_judge","real_person"]),{},"rule",None,"invalid role"),(change(p,document_ref="fixture:unknown"),{},"rule",None,"source absent")])
 def test_I07_five(self):
  p=dict(kind="election",conditions_ref=ref(1),application_ref=ref(2),deadline=N+100,round=1,previous_round_ref=None,announcement_ref=ref(3),result_ref=None,result_state="pending")
  self.five("I07",[(p,{},"state_detail","open","open"),(change(p,deadline=N-1),{},"state_detail","closed_waiting","closed no result"),(change(p,deadline=N-1,result_ref=ref(4),result_state="final"),{},"state_detail","final","result"),(change(p,round=2),{},"rule",None,"repeat unlinked"),(change(p,result_ref=ref(4),result_state="final"),{},"rule",None,"premature final")])
 def test_I08_five(self):
  p=dict(event_ref="fixture:object",event_kind="game_meet",organizer_role="player_group",occurred_at=N-10,event_proof_ref=ref(1),permission_ref=ref(2),permission_state="explicit_fixture_permission",materials=[ref(3)],scale=dict(metric="observed_participants",count=12,ref=ref(4)))
  self.five("I08",[(p,{},"personal_identity_inferred",False,"game-only"),(change(p,permission_state="unknown"),{},"rule",None,"permission missing"),(change(p,occurred_at=N+1),{},"rule",None,"future"),(change(p,scale=change(p["scale"],metric="guessed_audience")),{},"rule",None,"guessed scale"),(change(p,event_proof_ref="fixture:unknown"),{},"rule",None,"unverified")])
if __name__=="__main__":unittest.main()
