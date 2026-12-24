"""P29 independently parametrized synthetic holdout; no real user data."""
import copy,runpy,unittest
from cases.context import identity_digest
from cases.context.index import LocalContextIndex
from cases.context.temporal import roles_at,assets_at
from cases.research.discovery import discover

f=runpy.run_path("tests/context/test_context.py");NOW=f["NOW"];fixture=f["fixture"];add=f["add"];role=f["role"];asset=f["asset"];SERVER=f["SERVER"];GAME=f["GAME"]

def spec(server,game,case):
    s=fixture();s["server_key"]=server;s["case_anchor"]=case;s["subject"]["game_id"]=game;s["subject"]["alias"]="Same_Alias"
    s["evidence"][0]["locator"]["digest"]=identity_digest(server,case,s["subject"])
    return s

class Holdout(unittest.TestCase):
    def test_scoped_matrix_positive_and_negative(self):
        cases=[("pc:fixture","fictional-id-a","case:one"),("pc:fixture","fictional-id-b","case:one"),
               ("pc:second","fictional-id-a","case:one"),("pc:fixture","fictional-id-a","case:two"),
               ("mobile:fixture","fictional-id-a","case:one")]
        sets=[]
        for i,(server,game,case) in enumerate(cases):
            s=spec(server,game,case)
            add(s,"assetx"+str(i),"asset_relation",asset(asset_id="unique"+str(i)),server_key=server,game_id=game,anchor=case,attested=True)
            sets.append(s)
        # Exact identity/authority source proof in this corpus is re-used
        # only within same case. Every positive and 20 wrong pairings checked.
        idx=LocalContextIndex(sets)
        for i,key in enumerate(cases):
            a=spec(*key)
            rows=idx.lookup(a,kind="asset_relation",from_utc=NOW,to_utc=NOW+1)["candidates"]
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["candidate"]["value"]["asset_game_id"],"unique"+str(i))
            for j in range(len(cases)):
                if j!=i:self.assertNotEqual(rows[0]["candidate"]["value"]["asset_game_id"],"unique"+str(j))
        # Permutation and old aliases do not change output.
        self.assertEqual(discover(idx,spec(*cases[0]),from_utc=NOW,to_utc=NOW+1),
                         discover(LocalContextIndex(list(reversed(sets))),spec(*cases[0]),from_utc=NOW,to_utc=NOW+1))
    def test_temporal_and_conflict_holdout(self):
        a=fixture();s=fixture()
        add(s,"role2","role",role(),occurred=NOW-100,since=NOW-100,until=NOW+1,attested=True)
        other=fixture();add(other,"role3","role",role("left"),occurred=NOW-50,attested=False)
        idx=LocalContextIndex([s,other])
        early=roles_at(idx,a,event_at=NOW-90,as_of=NOW)["roles"][0]
        self.assertEqual(early["at_event"]["state"],"verified_at_date_fixture")
        self.assertEqual(early["at_as_of"]["state"],"conflict_or_unverified")
        self.assertEqual(roles_at(idx,a,event_at=NOW-101,as_of=NOW)["roles"][0]["at_event"]["state"],"unknown")
    def test_identity_conflict_withdrawal(self):
        s=fixture();add(s,"a001","asset_relation",asset(),attested=True)
        t=copy.deepcopy(s);t["evidence"][0]["state"]="withdrawn"
        self.assertEqual(assets_at(LocalContextIndex([s,t]),fixture(),event_at=NOW,as_of=NOW)["assets"],[])

if __name__=="__main__":unittest.main()
