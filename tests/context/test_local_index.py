import copy,runpy,unittest
from cases.context import identity_digest
from cases.context.index import LocalContextIndex,binding
from cases.research.discovery import discover

f=runpy.run_path("tests/context/test_context.py")
NOW=f["NOW"];fixture=f["fixture"];add=f["add"];role=f["role"];asset=f["asset"];ev=f["ev"]
SERVER=f["SERVER"];ANCHOR=f["ANCHOR"];GAME=f["GAME"]

def scope(s,server=SERVER,game=GAME,subject="sub:affected",anchor=ANCHOR):
    s["server_key"]=server;s["case_anchor"]=anchor
    s["subject"].update(game_id=game,ref=subject,alias="Identical_Nick")
    s["evidence"][0]["locator"]["digest"]=identity_digest(server,anchor,s["subject"])
    return s

class LocalIndexTests(unittest.TestCase):
    def lookup(self,index,s,kind="role",start=NOW,end=NOW+1,limit=20):
        return index.lookup(s,kind=kind,from_utc=start,to_utc=end,limit=limit)
    def test_exact_same_case(self):
        anchor=fixture();s=fixture();add(s,"role1","role",role(),attested=True)
        result=self.lookup(LocalContextIndex([s]),anchor)
        self.assertEqual(len(result["candidates"]),1)
        self.assertEqual(result["candidates"][0]["state"],"candidate_only")
    def test_t13_same_nick_other_server_or_id(self):
        a=scope(fixture());s=scope(fixture(),server="pc:other")
        add(s,"role1","role",role(),server_key="pc:other")
        q=scope(fixture(),game="different-game")
        add(q,"role2","role",role(),game_id="different-game")
        self.assertEqual(self.lookup(LocalContextIndex([s,q]),a)["candidates"],[])
    def test_t14_alias_reuse_does_not_join(self):
        a=scope(fixture());s=scope(fixture(),game="different-game")
        add(s,"alias1","alias_change",dict(from_alias="Old_Nick",to_alias="Identical_Nick",game_id="different-game"),game_id="different-game")
        self.assertEqual(self.lookup(LocalContextIndex([s]),a,"alias_change")["candidates"],[])
    def test_t15_actor_roles_separate(self):
        anchor=scope(fixture());other=scope(fixture(),subject="sub:applicant")
        self.assertNotEqual(binding(anchor)[0]["key"],binding(other)[0]["key"])
        s=fixture();add(s,"role1","role",role())
        self.assertEqual(self.lookup(LocalContextIndex([s]),other)["candidates"],[])
    def test_t16_period_not_backdated(self):
        s=fixture();add(s,"role1","role",role(),since=NOW,until=NOW+100)
        self.assertEqual(self.lookup(LocalContextIndex([s]),fixture(),start=NOW-100,end=NOW)["candidates"],[])
        self.assertEqual(len(self.lookup(LocalContextIndex([s]),fixture(),start=NOW,end=NOW+1)["candidates"]),1)
    def test_no_alias_lookup(self):
        s=fixture();add(s,"asset1","asset_relation",asset())
        weak=fixture(resolved=False);weak["subject"]["alias"]="Identical_Nick"
        self.assertEqual(self.lookup(LocalContextIndex([s]),weak,"asset_relation")["status"],"identity_unresolved")
    def test_case_anchor_separate(self):
        s=fixture();add(s,"role1","role",role())
        other=scope(fixture(),anchor="fixture:other")
        self.assertEqual(self.lookup(LocalContextIndex([s]),other)["candidates"],[])
    def test_discovery_asset_not_mentioned(self):
        s=fixture();add(s,"asset1","asset_relation",asset())
        a=fixture();self.assertEqual(a["observations"],[])
        d=discover(LocalContextIndex([s]),a,from_utc=NOW,to_utc=NOW+1)
        self.assertEqual(len(d["categories"]["asset_relation"]["pointers"]),1)
        self.assertEqual(d["verified_facts"],[])
    def test_limit_and_unknown_kind(self):
        s=fixture()
        for i in range(6):add(s,"a"+str(i).zfill(3),"asset_relation",asset(asset_id="asset-"+str(i)))
        d=discover(LocalContextIndex([s]),fixture(),from_utc=NOW,to_utc=NOW+1)
        self.assertTrue(d["categories"]["asset_relation"]["truncated"])
        self.assertEqual(len(d["categories"]["asset_relation"]["pointers"]),5)
        with self.assertRaises(ValueError):self.lookup(LocalContextIndex([s]),fixture(),"profile")
    def test_competing_revisions_and_tombstone(self):
        s=fixture();add(s,"role1","role",role())
        t=copy.deepcopy(s);t["evidence"][-1]["revision_token"]="e"*64
        self.assertEqual(self.lookup(LocalContextIndex([s,t]),fixture())["candidates"],[])
        t=copy.deepcopy(s);t["evidence"][-1]["state"]="withdrawn"
        self.assertEqual(self.lookup(LocalContextIndex([s,t]),fixture())["candidates"],[])
    def test_input_live_rejected(self):
        s=fixture();s["mode"]="live"
        with self.assertRaises(ValueError):LocalContextIndex([s])

if __name__=="__main__":unittest.main()
