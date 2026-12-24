import copy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.fixture_dispatch import evaluate_batch,ROUTES
N=1798104600;S="pc:fixture";R={"fixture:a","fixture:b","fixture:c","fixture:authority"}
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def row(rule,p,rev=1,**kw):
 x=dict(mode="synthetic",rule=rule,scope=S,object_ref="fixture:object",revision=rev,source_refs=["fixture:a","fixture:b"],authority_ref="fixture:authority",payload=p);x.update(kw);return seal(x)
def fixtures():
 return [row("C10",dict(currency="AZ",amount=10,conditions_ref="fixture:a",unit_label="AZ",conversion=None)),row("D10",dict(old=10,new=20,old_ref="fixture:a",new_ref="fixture:b",conditions_key="fixture:cnd",currency="VC$",kind="reward")),row("F13",dict(end=N+100,timezone_offset_min=240,eligibility_confirmed=True,latest_revision=1,source_complete=True)),row("G03",dict(old_version="fixture:old",new_version="fixture:new",old_property="fixture:p1",new_property="fixture:p2",activation_ref="fixture:a",restriction_ref="fixture:b",old_ref="fixture:a",new_ref="fixture:b",practical_scenario="fixture:a")),row("H08",dict(build="fixture:v1",platform="pc",symptom_code="crash",support_ref=None,reports=[dict(build="fixture:v1",scope=S,symptom_code="crash",origin="fixture:o1",ref="fixture:a",at=N-10,reproduced=True),dict(build="fixture:v1",scope=S,symptom_code="crash",origin="fixture:o2",ref="fixture:b",at=N-9,reproduced=True)]))]
def run(rows,refs=R,mode="synthetic"):return evaluate_batch(rows,now=N,current_refs=refs,mode=mode)
class Dispatch(unittest.TestCase):
 def test_catalogue(self):
  self.assertEqual(len(ROUTES),70)
 def test_mixed_genres_order_invariant(self):
  r=fixtures();a=run(r);self.assertEqual(a,run(list(reversed(r))));self.assertEqual(len(a["results"]),5)
  self.assertTrue(all(x["decision"]["state"]=="research" for x in a["results"]));self.assertEqual(a["main_stream_writes"],0)
 def test_stale_evidence_no_fallback(self):
  a=fixtures()[0];b=copy.deepcopy(a);b["revision"]=2;b["source_refs"].append("fixture:missing");seal(b)
  r=run([a,b]);self.assertEqual(r["stale_rows"],1);self.assertEqual(r["results"][0]["decision"]["state"],"blocked")
 def test_conflict_current_revision(self):
  a=fixtures()[0];b=copy.deepcopy(a);b["payload"]["amount"]=20;seal(b);r=run([a,b]);self.assertEqual(r["results"][0]["decision"]["state"],"conflict")
 def test_exact_duplicate_and_scoped_separation(self):
  a=fixtures()[0];b=copy.deepcopy(a);b["scope"]="pc:other";seal(b);r=run([a,a,b]);self.assertEqual(len(r["results"]),2)
 def test_three_more_genres(self):
  rows=[row('I06',dict(setting='in_game_rp',document_ref='fixture:a',event_ref='fixture:object',roles=['rp_judge','rp_claimant'],outcome='rp_settlement',moderation_claim=False)),row('J06',dict(poll_ref='fixture:a',channel_ref='fixture:b',question='Fixture poll?',snapshot_at=N-1,sample_kind='channel_respondents',total_votes=10,options=[dict(option_ref='fixture:opt1',votes=4),dict(option_ref='fixture:opt2',votes=6)],multiple_choice=False)),row('K10',dict(case_ref='fixture:object',last_stage='awaiting_result',last_observed_at=N-1000,last_ref='fixture:a',check_refs=['fixture:b'],minimum_wait_seconds=600,importance='high',resolved=False))]
  r=run(rows);self.assertEqual({x['decision']['rule'] for x in r['results']},{'I06','J06','K10'});self.assertEqual(r,run(list(reversed(rows))))
 def test_invalid_and_unsupported(self):
  a=fixtures()[0];b=copy.deepcopy(a);b["rule"]="K99";seal(b);c=copy.deepcopy(a);c["mode"]="live"
  r=run([b,c]);self.assertEqual((r["unsupported_rows"],r["invalid_rows"]),(1,1))
  with self.assertRaises(ValueError):run([a],mode="live")
  with self.assertRaises(ValueError):run([a],refs={"https://example.invalid"})
if __name__=="__main__":unittest.main()
