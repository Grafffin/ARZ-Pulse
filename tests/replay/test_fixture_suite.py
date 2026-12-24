import copy,json,runpy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.fixture_suite import FAMILY_CODES,evaluate_suite
N=1798104600;REFS={"fixture:a","fixture:b","fixture:c","fixture:authority"}
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def packet(f,p,*,key=None,rev=1,now=N):return seal(dict(mode="synthetic",family=f,key=key or "fixture:"+f,revision=rev,as_of=now,payload=p))
def suite(rows):return evaluate_suite(rows,now=N,current_refs=REFS,mode="synthetic")
def fixture_packets():
 # Independent family envelopes use each existing fixture generator with
 # original historical observation time; no I/O beyond repo fixture code.
 a=runpy.run_path("tests/replay/test_complaint_policy_matrix.py")
 b=runpy.run_path("tests/replay/test_context_policy_matrix.py")
 c=runpy.run_path("tests/replay/test_auction_policy_matrix.py")
 d=runpy.run_path("tests/replay/test_market_policy_matrix.py")
 e=runpy.run_path("tests/replay/test_rule_document_matrix.py")
 f=runpy.run_path("tests/replay/test_official_policy_matrix.py")
 h=runpy.run_path("tests/replay/test_incident_policy_matrix.py")
 j=runpy.run_path("tests/replay/test_discussion_policy_matrix.py")
 t=runpy.run_path("tests/replay/test_fixture_dispatch.py")
 x,y,o=j["pair"]();ep=j["episode"](x,o);cx=j["context"](o,ep)
 j1,j2,jo,jp,old,new=j["correction_pair"]();sig=j["signals"]()
 r=[packet("typed",dict(rows=t["fixtures"]())),
    packet("complaint",dict(rows=[a["orig"]()],rule_events=[],rule_versions=[],current_tokens={},baseline=None)),
    packet("context",dict(snapshots=[b["snap_role"]()],anchor=b["fixture"](),event_at=b["E"],rosters=[],list_metadata=[],extra=[],overlap_rule=None),now=b["N"]),
    packet("documents",dict(rows=[e["rule"](1,"Срок 3 дня"),e["rule"](2,"Срок 7 дней",previous=e["rule"](1,"Срок 3 дня")["source_ref"])],example=None,decision_samples=[])),
    packet("auction",dict(rows=[c["opening"]()])),
    packet("market_trend",dict(rows=d["rows"](),key=d["KEY"])),
    packet("market_reissue",dict(rows=d["rows"](),control_rows=d["control_rows"](d["rows"]()),key=d["KEY"],control_key=d["CONTROL"],announcement=d["announcement"]())),
    packet("official",dict(rows=[f["teaser"]()],player_level=None)),
    packet("incident",dict(rows=[h["r"]("official_down",1),h["r"]("official_down",2,scope=h["S"][1])],collector_healthy=True,configured_scopes=h["S"])),
    packet("video_pointer",dict(source=x,target=y,observation=o),now=j["N"]),
    packet("video_episode",dict(source=x,target=y,observation=o,episode=ep,context=cx),now=j["N"]),
    packet("correction",dict(source=j1,target=j2,observation=jo,proof=jp,old_claim=old,new_claim=new),now=j["N"]),
    packet("discussion",dict(signals=sig,engagement=[],event_members=j["refs"](sig),basis_ref="evd:row0"),now=j["N"])]
 return r
class FixtureSuite(unittest.TestCase):
 def test_catalogue_complete(self):
  with open("research/master-rule-registry.json") as f:r=json.load(f)
  flat=[k for v in FAMILY_CODES.values() for k in v]
  self.assertEqual(len(flat),126);self.assertEqual(set(flat),{x["id"] for x in r["rules"]})
 def test_mixed_all_families(self):
  rows=fixture_packets();a=suite(rows);self.assertEqual(a,suite(list(reversed(rows))))
  self.assertEqual(len(a["results"]),13);self.assertEqual(a["main_stream_writes"],0);self.assertFalse(a["publication_ready"])
  matches={x["family"]:x["matched_rules"] for x in a["results"]}
  expected={"typed":"G03","complaint":"A01","context":"B01","documents":"E01","auction":"C01","market_trend":"D01","market_reissue":"D04","official":"F01","incident":"H02","video_pointer":"J01","video_episode":"J02","correction":"J03","discussion":"J04"}
  for f,k in expected.items():
   with self.subTest(family=f):self.assertIn(k,matches[f],a)
  self.assertNotIn("Old_Fictional",repr(a));self.assertNotIn("fictional-asset",repr(a))
 def test_latest_error_no_resurrection(self):
  p=fixture_packets()[4];q=copy.deepcopy(p);q["revision"]=2;q["payload"]={};seal(q)
  r=suite([p,q]);self.assertEqual(r["stale"],1);self.assertEqual(r["results"][0]["state"],"blocked");self.assertFalse(r["matched_rules"])
 def test_same_revision_conflict(self):
  p=fixture_packets()[4];q=copy.deepcopy(p);q["payload"]={};seal(q)
  r=suite([p,q]);self.assertEqual(r["results"][0]["state"],"conflict");self.assertEqual(r["matched_rules"],[])
 def test_incomplete_video_and_future(self):
  a=fixture_packets()[-4];b=copy.deepcopy(a);b["payload"]["source"]["signal"]["source_id"]="real_channel";seal(b)
  self.assertEqual(suite([b])["results"][0]["state"],"blocked")
  p=fixture_packets()[0];p["as_of"]=N+1;seal(p);self.assertEqual(suite([p])["results"][0]["state"],"blocked")
  p["family"]=[];self.assertEqual(suite([p])["invalid"],1)
  with self.assertRaises(ValueError):evaluate_suite([],now=N,current_refs=REFS,mode="live")
 def test_repeat_and_capacity(self):
  p=fixture_packets()[4];a=suite([p]*200);self.assertEqual(a,suite([p]))
  with self.assertRaises(ValueError):suite([p]*201)
if __name__=="__main__":unittest.main()
